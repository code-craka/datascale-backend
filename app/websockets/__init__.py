"""
WebSocket support for real-time notifications.
"""

from app.websockets.manager import socket_manager, notify_task_assigned

__all__ = ["socket_manager", "notify_task_assigned"]
