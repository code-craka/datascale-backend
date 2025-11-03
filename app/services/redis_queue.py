"""
Redis Queue Manager for Task Routing

Manages task queue operations using Redis sorted sets with priority-based ranking.
"""

import json
import logging
from typing import Optional, List, Dict, Any
from datetime import datetime
from redis import asyncio as aioredis
from uuid import UUID

from app.config import settings

logger = logging.getLogger(__name__)


class RedisQueueManager:
    """
    Manages task queue operations using Redis sorted sets.
    Tasks are stored with their calculated priority as the score.
    """

    def __init__(self):
        self._redis_client: Optional[aioredis.Redis] = None
        self.task_queue_key = "task_queue"
        self.annotator_workload_prefix = "annotator:workload:"

    async def get_client(self) -> aioredis.Redis:
        """Get or create Redis client connection."""
        if self._redis_client is None:
            self._redis_client = await aioredis.from_url(
                settings.REDIS_URL,
                encoding="utf-8",
                decode_responses=True
            )
        return self._redis_client

    async def close(self):
        """Close Redis connection."""
        if self._redis_client:
            await self._redis_client.close()
            self._redis_client = None

    async def enqueue_task(
        self,
        task_id: UUID,
        priority: int,
        metadata: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        Add task to the priority queue.

        Args:
            task_id: UUID of the task
            priority: Calculated priority score (higher = more urgent)
            metadata: Optional task metadata for faster retrieval

        Returns:
            bool: True if successfully enqueued
        """
        try:
            client = await self.get_client()
            task_key = str(task_id)

            # Store task with priority as score (higher score = higher priority)
            # Redis sorted sets order by score ascending, so we negate for descending
            await client.zadd(
                self.task_queue_key,
                {task_key: -priority}  # Negative for descending order
            )

            # Store metadata if provided
            if metadata:
                metadata_key = f"task_meta:{task_key}"
                await client.setex(
                    metadata_key,
                    3600 * 24,  # 24 hour TTL
                    json.dumps(metadata, default=str)
                )

            logger.info(f"Enqueued task {task_id} with priority {priority}")
            return True

        except Exception as e:
            logger.error(f"Failed to enqueue task {task_id}: {str(e)}")
            return False

    async def dequeue_task(self) -> Optional[str]:
        """
        Get the highest priority task from queue.

        Returns:
            Optional[str]: Task ID (UUID string) or None if queue is empty
        """
        try:
            client = await self.get_client()

            # Get task with highest priority (lowest score due to negation)
            # ZRANGE returns tasks in ascending order of score
            tasks = await client.zrange(self.task_queue_key, 0, 0)

            if not tasks:
                return None

            task_id = tasks[0]

            # Remove from queue
            await client.zrem(self.task_queue_key, task_id)

            logger.info(f"Dequeued task {task_id}")
            return task_id

        except Exception as e:
            logger.error(f"Failed to dequeue task: {str(e)}")
            return None

    async def get_next_tasks(self, limit: int = 10) -> List[str]:
        """
        Get multiple high-priority tasks without removing them.

        Args:
            limit: Maximum number of tasks to retrieve

        Returns:
            List of task IDs ordered by priority (highest first)
        """
        try:
            client = await self.get_client()

            # Get top N tasks (lowest scores = highest priorities)
            tasks = await client.zrange(self.task_queue_key, 0, limit - 1)

            return list(tasks)

        except Exception as e:
            logger.error(f"Failed to get next tasks: {str(e)}")
            return []

    async def remove_task(self, task_id: UUID) -> bool:
        """
        Remove specific task from queue.

        Args:
            task_id: UUID of task to remove

        Returns:
            bool: True if task was removed
        """
        try:
            client = await self.get_client()
            task_key = str(task_id)

            removed = await client.zrem(self.task_queue_key, task_key)

            # Also remove metadata
            metadata_key = f"task_meta:{task_key}"
            await client.delete(metadata_key)

            logger.info(f"Removed task {task_id} from queue")
            return bool(removed)

        except Exception as e:
            logger.error(f"Failed to remove task {task_id}: {str(e)}")
            return False

    async def get_queue_length(self) -> int:
        """Get total number of tasks in queue."""
        try:
            client = await self.get_client()
            count = await client.zcard(self.task_queue_key)
            return count

        except Exception as e:
            logger.error(f"Failed to get queue length: {str(e)}")
            return 0

    async def get_task_position(self, task_id: UUID) -> Optional[int]:
        """
        Get position of task in queue (0 = highest priority).

        Args:
            task_id: UUID of task

        Returns:
            Optional[int]: Queue position or None if not found
        """
        try:
            client = await self.get_client()
            task_key = str(task_id)

            # ZRANK returns position in ascending order (0 = lowest score)
            rank = await client.zrank(self.task_queue_key, task_key)

            return rank

        except Exception as e:
            logger.error(f"Failed to get task position for {task_id}: {str(e)}")
            return None

    # Annotator workload tracking

    async def increment_annotator_workload(self, user_id: UUID) -> int:
        """
        Increment current workload for an annotator.

        Args:
            user_id: UUID of annotator

        Returns:
            int: New workload count
        """
        try:
            client = await self.get_client()
            key = f"{self.annotator_workload_prefix}{user_id}"

            new_count = await client.incr(key)

            # Set TTL of 24 hours to auto-cleanup
            await client.expire(key, 3600 * 24)

            return new_count

        except Exception as e:
            logger.error(f"Failed to increment workload for {user_id}: {str(e)}")
            return 0

    async def decrement_annotator_workload(self, user_id: UUID) -> int:
        """
        Decrement current workload for an annotator.

        Args:
            user_id: UUID of annotator

        Returns:
            int: New workload count
        """
        try:
            client = await self.get_client()
            key = f"{self.annotator_workload_prefix}{user_id}"

            new_count = await client.decr(key)

            # Don't allow negative counts
            if new_count < 0:
                await client.set(key, 0)
                new_count = 0

            return new_count

        except Exception as e:
            logger.error(f"Failed to decrement workload for {user_id}: {str(e)}")
            return 0

    async def get_annotator_workload(self, user_id: UUID) -> int:
        """
        Get current workload count for an annotator.

        Args:
            user_id: UUID of annotator

        Returns:
            int: Current workload count
        """
        try:
            client = await self.get_client()
            key = f"{self.annotator_workload_prefix}{user_id}"

            count = await client.get(key)

            return int(count) if count else 0

        except Exception as e:
            logger.error(f"Failed to get workload for {user_id}: {str(e)}")
            return 0

    async def clear_queue(self) -> bool:
        """Clear entire task queue (use with caution)."""
        try:
            client = await self.get_client()
            await client.delete(self.task_queue_key)
            logger.warning("Task queue cleared")
            return True

        except Exception as e:
            logger.error(f"Failed to clear queue: {str(e)}")
            return False


# Singleton instance
redis_queue_manager = RedisQueueManager()
