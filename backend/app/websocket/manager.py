"""
NeuraChat WebSocket Manager
Real-time bidirectional communication with connection pooling,
room management, and pub/sub broadcasting.
"""

import asyncio
import json
import logging
import uuid
from typing import Dict, Optional, Set

from fastapi import WebSocket, WebSocketDisconnect
from starlette.websockets import WebSocketState

from app.core.redis import pubsub, cache
from app.schemas.schemas import WSMessage, WSMessageType

logger = logging.getLogger(__name__)


class ConnectionManager:
    """
    Manages WebSocket connections with:
    - Per-user connection tracking
    - Conversation room subscriptions
    - Redis pub/sub for multi-worker broadcasting
    - Heartbeat and keepalive
    """

    def __init__(self):
        # user_id -> set of WebSocket connections (multiple tabs)
        self._user_connections: Dict[str, Set[WebSocket]] = {}
        # conversation_id -> set of user_ids subscribed
        self._conversation_rooms: Dict[str, Set[str]] = {}
        # websocket -> user_id mapping
        self._ws_to_user: Dict[WebSocket, str] = {}

    async def connect(self, websocket: WebSocket, user_id: str) -> None:
        """Accept a new WebSocket connection and register it."""
        await websocket.accept()

        if user_id not in self._user_connections:
            self._user_connections[user_id] = set()

        self._user_connections[user_id].add(websocket)
        self._ws_to_user[websocket] = user_id

        # Track online status in Redis
        await cache.set(f"online:{user_id}", True, ttl=300)

        # Send connected confirmation
        await self._send_to_socket(
            websocket,
            WSMessage(
                type=WSMessageType.CONNECTED,
                data={
                    "user_id": user_id,
                    "connection_id": str(uuid.uuid4()),
                    "message": "Connected to NeuraChat",
                },
            ),
        )
        logger.info(f"WebSocket connected: user={user_id}")

    async def disconnect(self, websocket: WebSocket) -> None:
        """Remove a WebSocket connection and clean up."""
        user_id = self._ws_to_user.pop(websocket, None)
        if not user_id:
            return

        # Remove from user connections
        if user_id in self._user_connections:
            self._user_connections[user_id].discard(websocket)
            if not self._user_connections[user_id]:
                del self._user_connections[user_id]
                await cache.delete(f"online:{user_id}")

        # Remove from conversation rooms
        for conv_id, users in list(self._conversation_rooms.items()):
            users.discard(user_id)
            if not users:
                del self._conversation_rooms[conv_id]

        logger.info(f"WebSocket disconnected: user={user_id}")

    async def join_conversation(self, user_id: str, conversation_id: str) -> None:
        """Subscribe a user to a conversation room."""
        if conversation_id not in self._conversation_rooms:
            self._conversation_rooms[conversation_id] = set()
        self._conversation_rooms[conversation_id].add(user_id)

    async def leave_conversation(self, user_id: str, conversation_id: str) -> None:
        """Unsubscribe a user from a conversation room."""
        if conversation_id in self._conversation_rooms:
            self._conversation_rooms[conversation_id].discard(user_id)

    async def send_to_user(self, user_id: str, message: WSMessage) -> None:
        """Send a message to all connections for a user."""
        connections = self._user_connections.get(user_id, set())
        if not connections:
            # User might be on another worker — publish via Redis
            await pubsub.publish(f"ws:user:{user_id}", message.model_dump(mode="json"))
            return

        dead_sockets = set()
        for ws in list(connections):
            success = await self._send_to_socket(ws, message)
            if not success:
                dead_sockets.add(ws)

        for ws in dead_sockets:
            await self.disconnect(ws)

    async def broadcast_to_conversation(
        self,
        conversation_id: str,
        message: WSMessage,
        exclude_user: Optional[str] = None,
    ) -> None:
        """Broadcast a message to all users in a conversation room."""
        user_ids = self._conversation_rooms.get(conversation_id, set())
        tasks = [
            self.send_to_user(uid, message)
            for uid in user_ids
            if uid != exclude_user
        ]
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def send_stream_chunk(
        self,
        user_id: str,
        conversation_id: str,
        chunk_type: str,
        content: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> None:
        """Send a streaming chunk to a user."""
        await self.send_to_user(
            user_id,
            WSMessage(
                type=WSMessageType.STREAM_CHUNK,
                conversation_id=conversation_id,
                data={
                    "chunk_type": chunk_type,
                    "content": content,
                    "metadata": metadata,
                },
            ),
        )

    async def _send_to_socket(self, ws: WebSocket, message: WSMessage) -> bool:
        """Safely send a message to a WebSocket. Returns False if the socket is dead."""
        try:
            if ws.client_state == WebSocketState.CONNECTED:
                await ws.send_json(message.model_dump(mode="json"))
                return True
            return False
        except (WebSocketDisconnect, RuntimeError, Exception) as e:
            logger.debug(f"Failed to send to WebSocket: {e}")
            return False

    def get_active_users_count(self) -> int:
        """Return the number of currently connected users."""
        return len(self._user_connections)

    def get_conversation_subscribers(self, conversation_id: str) -> int:
        """Return the number of users in a conversation room."""
        return len(self._conversation_rooms.get(conversation_id, set()))

    def is_user_online(self, user_id: str) -> bool:
        """Check if a user has any active connections on this worker."""
        return bool(self._user_connections.get(user_id))


# Singleton
websocket_manager = ConnectionManager()
