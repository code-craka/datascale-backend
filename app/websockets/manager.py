"""
WebSocket Manager for Real-time Notifications

Handles WebSocket connections, authentication, and event broadcasting
for task assignments, quality checks, and project updates.
"""

import logging
from typing import Dict, Any, Optional
from uuid import UUID
import socketio
from redis import asyncio as aioredis

from app.config import settings

logger = logging.getLogger(__name__)


class WebSocketManager:
    """
    Manages WebSocket connections and notifications using Socket.IO.
    Uses Redis pub/sub for multi-process support.
    """

    def __init__(self):
        # Create async Socket.IO server
        self.sio = socketio.AsyncServer(
            async_mode='asgi',
            cors_allowed_origins='*',  # Configure based on settings.CORS_ORIGINS in production
            logger=True,
            engineio_logger=True
        )

        # Create ASGI app
        self.socket_app = socketio.ASGIApp(
            self.sio,
            socketio_path='/socket.io'
        )

        # Redis manager for pub/sub (multi-process support)
        self.sio.manager = socketio.AsyncRedisManager(
            settings.REDIS_URL
        )

        # Register event handlers
        self._register_handlers()

    def _register_handlers(self):
        """Register Socket.IO event handlers."""

        @self.sio.event
        async def connect(sid: str, environ: dict, auth: Optional[dict]):
            """
            Handle client connection.
            Clients must provide authentication in auth dict.
            """
            logger.info(f"Client connecting: {sid}")

            # Extract auth token from auth dict
            if not auth or 'token' not in auth:
                logger.warning(f"Connection rejected for {sid}: No auth token")
                return False

            token = auth.get('token')

            # TODO: Validate JWT token and extract user_id
            # For now, we'll extract user_id from auth dict directly
            user_id = auth.get('user_id')
            tenant_id = auth.get('tenant_id')

            if not user_id:
                logger.warning(f"Connection rejected for {sid}: No user_id")
                return False

            # Save user data in session
            async with self.sio.session(sid) as session:
                session['user_id'] = str(user_id)
                session['tenant_id'] = str(tenant_id) if tenant_id else None

            # Join user-specific room
            await self.sio.enter_room(sid, f"user:{user_id}")

            # Join tenant-specific room if applicable
            if tenant_id:
                await self.sio.enter_room(sid, f"tenant:{tenant_id}")

            logger.info(
                f"Client {sid} connected as user {user_id} "
                f"(tenant: {tenant_id})"
            )

            # Send connection confirmation
            await self.sio.emit(
                'connected',
                {'message': 'Connected successfully', 'user_id': str(user_id)},
                room=sid
            )

            return True

        @self.sio.event
        async def disconnect(sid: str):
            """Handle client disconnection."""
            async with self.sio.session(sid) as session:
                user_id = session.get('user_id')
                logger.info(f"Client {sid} disconnected (user: {user_id})")

        @self.sio.event
        async def subscribe(sid: str, data: dict):
            """
            Allow clients to subscribe to specific event channels.

            Example data:
            {
                "channel": "task_updates",
                "filters": {"project_id": "uuid"}
            }
            """
            channel = data.get('channel')

            if not channel:
                await self.sio.emit(
                    'error',
                    {'message': 'Channel name required'},
                    room=sid
                )
                return

            # Join the channel room
            await self.sio.enter_room(sid, f"channel:{channel}")

            logger.info(f"Client {sid} subscribed to channel: {channel}")

            await self.sio.emit(
                'subscribed',
                {'channel': channel, 'message': f'Subscribed to {channel}'},
                room=sid
            )

        @self.sio.event
        async def unsubscribe(sid: str, data: dict):
            """Unsubscribe from event channel."""
            channel = data.get('channel')

            if not channel:
                return

            await self.sio.leave_room(sid, f"channel:{channel}")

            logger.info(f"Client {sid} unsubscribed from channel: {channel}")

            await self.sio.emit(
                'unsubscribed',
                {'channel': channel},
                room=sid
            )

    async def notify_task_assigned(
        self,
        user_id: UUID,
        task_id: UUID,
        task_data: Optional[Dict[str, Any]] = None
    ):
        """
        Notify annotator of new task assignment.

        Args:
            user_id: Annotator user ID
            task_id: Assigned task ID
            task_data: Optional task details
        """
        notification = {
            'type': 'task_assigned',
            'task_id': str(task_id),
            'user_id': str(user_id),
            'timestamp': None,  # Will be set by client
            'data': task_data or {}
        }

        # Send to user's room
        room = f"user:{user_id}"
        await self.sio.emit('task_assigned', notification, room=room)

        logger.info(f"Sent task_assigned notification to user {user_id}")

    async def notify_quality_check_complete(
        self,
        annotation_id: UUID,
        user_id: UUID,
        result: Dict[str, Any]
    ):
        """
        Notify annotator of quality check completion.

        Args:
            annotation_id: Annotation ID that was checked
            user_id: Annotator user ID
            result: QA check results
        """
        notification = {
            'type': 'quality_check_complete',
            'annotation_id': str(annotation_id),
            'user_id': str(user_id),
            'result': result
        }

        room = f"user:{user_id}"
        await self.sio.emit('quality_check_complete', notification, room=room)

        logger.info(
            f"Sent quality_check_complete notification to user {user_id}"
        )

    async def notify_project_update(
        self,
        tenant_id: UUID,
        project_id: UUID,
        update_type: str,
        data: Dict[str, Any]
    ):
        """
        Notify all tenant users of project update.

        Args:
            tenant_id: Tenant ID
            project_id: Project ID
            update_type: Type of update (e.g., 'status_change', 'task_completed')
            data: Update details
        """
        notification = {
            'type': 'project_update',
            'project_id': str(project_id),
            'update_type': update_type,
            'data': data
        }

        room = f"tenant:{tenant_id}"
        await self.sio.emit('project_update', notification, room=room)

        logger.info(
            f"Sent project_update notification to tenant {tenant_id}"
        )

    async def broadcast_system_message(self, message: str, level: str = "info"):
        """
        Broadcast system message to all connected clients.

        Args:
            message: Message text
            level: Message level (info, warning, error)
        """
        notification = {
            'type': 'system_message',
            'level': level,
            'message': message
        }

        await self.sio.emit('system_message', notification)

        logger.info(f"Broadcast system message: {message}")


# Singleton instance
socket_manager = WebSocketManager()


# Helper functions for easy import

async def notify_task_assigned(user_id: UUID, task_id: UUID, task_data: Optional[Dict[str, Any]] = None):
    """Helper function to notify task assignment."""
    await socket_manager.notify_task_assigned(user_id, task_id, task_data)


async def notify_quality_check_complete(annotation_id: UUID, user_id: UUID, result: Dict[str, Any]):
    """Helper function to notify quality check completion."""
    await socket_manager.notify_quality_check_complete(annotation_id, user_id, result)


async def notify_project_update(tenant_id: UUID, project_id: UUID, update_type: str, data: Dict[str, Any]):
    """Helper function to notify project updates."""
    await socket_manager.notify_project_update(tenant_id, project_id, update_type, data)
