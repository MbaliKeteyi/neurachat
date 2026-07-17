"""
NeuraChat WebSocket Endpoint
Real-time bidirectional chat over WebSocket with auth, heartbeat,
and conversation room management.
"""

import json
import logging
import asyncio
from typing import Optional

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query, status
from fastapi.responses import JSONResponse

from app.core.security import decode_token
from app.websocket.manager import websocket_manager
from app.schemas.schemas import WSMessage, WSMessageType

router = APIRouter()
logger = logging.getLogger(__name__)

HEARTBEAT_INTERVAL = 30  # seconds


@router.websocket("/chat")
async def websocket_chat(
    websocket: WebSocket,
    token: str = Query(..., description="JWT access token for authentication"),
    conversation_id: Optional[str] = Query(None),
):
    """
    WebSocket endpoint for real-time chat streaming.

    **Authentication:** Pass JWT access token as `?token=<jwt>` query parameter.

    **Message format:**
    ```json
    {
      "type": "chat",
      "conversation_id": "uuid",
      "data": {
        "content": "Hello!",
        "use_memory": true,
        "use_rag": true,
        "use_tools": true
      }
    }
    ```

    **Received events:**
    - `connected` — connection established
    - `stream_chunk` — incremental response text
    - `tool_call` — agent is calling a tool
    - `tool_result` — tool execution output
    - `stream_end` — response complete
    - `error` — error occurred
    - `pong` — heartbeat response
    """
    # Authenticate via token query param
    try:
        payload = decode_token(token)
        user_id = payload.get("sub")
        if not user_id:
            await websocket.close(code=4001, reason="Invalid token")
            return
    except Exception:
        await websocket.close(code=4001, reason="Unauthorized")
        return

    # Connect
    await websocket_manager.connect(websocket, user_id)

    if conversation_id:
        await websocket_manager.join_conversation(user_id, conversation_id)

    # Start heartbeat task
    heartbeat_task = asyncio.create_task(_heartbeat(websocket, user_id))

    try:
        while True:
            # Receive message from client
            raw = await websocket.receive_text()

            try:
                msg_data = json.loads(raw)
                ws_msg = WSMessage(**msg_data)
            except (json.JSONDecodeError, ValueError) as e:
                await websocket_manager.send_to_user(
                    user_id,
                    WSMessage(
                        type=WSMessageType.ERROR,
                        data={"error": f"Invalid message format: {str(e)}"},
                    ),
                )
                continue

            # Handle message types
            if ws_msg.type == WSMessageType.PING:
                await websocket_manager.send_to_user(
                    user_id,
                    WSMessage(type=WSMessageType.PONG, data={"ts": msg_data.get("ts")}),
                )

            elif ws_msg.type == WSMessageType.CHAT:
                # Process chat message
                conv_id = ws_msg.conversation_id or conversation_id
                if not conv_id:
                    await websocket_manager.send_to_user(
                        user_id,
                        WSMessage(
                            type=WSMessageType.ERROR,
                            data={"error": "conversation_id is required for chat messages"},
                        ),
                    )
                    continue

                # Handle in background so we can keep receiving
                asyncio.create_task(
                    _handle_chat_message(user_id, conv_id, ws_msg.data or {})
                )

    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected: user={user_id}")
    except Exception as e:
        logger.error(f"WebSocket error for user {user_id}: {e}")
    finally:
        heartbeat_task.cancel()
        if conversation_id:
            await websocket_manager.leave_conversation(user_id, conversation_id)
        await websocket_manager.disconnect(websocket)


async def _heartbeat(websocket: WebSocket, user_id: str):
    """Send periodic pings to keep the connection alive."""
    try:
        while True:
            await asyncio.sleep(HEARTBEAT_INTERVAL)
            await websocket_manager.send_to_user(
                user_id,
                WSMessage(type=WSMessageType.PING, data={"server": "neurachat"}),
            )
    except asyncio.CancelledError:
        pass


async def _handle_chat_message(user_id: str, conversation_id: str, data: dict):
    """
    Process a chat message received via WebSocket and stream the response back.
    Mirrors the HTTP POST /messages endpoint but over WebSocket.
    """
    from app.db.session import AsyncSessionLocal
    from app.services.ai.llm import llm_service
    from app.services.memory.memory_service import memory_service
    from app.services.rag.rag_service import rag_service
    from app.services.agent.agent_service import agent_service
    from app.schemas.schemas import ChatMessageRequest

    content = data.get("content", "")
    if not content:
        return

    # Notify stream start
    await websocket_manager.send_to_user(
        user_id,
        WSMessage(
            type=WSMessageType.STREAM_START,
            conversation_id=conversation_id,
            data={"message": "Generating response..."},
        ),
    )

    async with AsyncSessionLocal() as db:
        try:
            from sqlalchemy import select
            from app.db.models.models import Conversation
            import uuid

            stmt = select(Conversation).where(
                Conversation.id == uuid.UUID(conversation_id),
                Conversation.user_id == uuid.UUID(user_id),
            )
            result = await db.execute(stmt)
            conv = result.scalar_one_or_none()
            if not conv:
                await websocket_manager.send_to_user(
                    user_id,
                    WSMessage(
                        type=WSMessageType.ERROR,
                        conversation_id=conversation_id,
                        data={"error": "Conversation not found"},
                    ),
                )
                return

            # Build context
            context = await memory_service.build_context_for_query(
                db=db, user_id=user_id, conversation_id=conversation_id, query=content
            )
            rag_context, _ = await rag_service.build_rag_context(user_id=user_id, query=content)

            system_prompt = llm_service.build_system_prompt(
                base_prompt=conv.system_prompt,
                memories=context["relevant_memories"],
                rag_context=rag_context,
            )

            messages = [{"role": "system", "content": system_prompt}]
            messages.extend(context["recent_messages"])
            messages.append({"role": "user", "content": content})

            # Stream from LLM
            async for chunk in llm_service.stream_complete(messages=messages):
                if chunk.type == "text":
                    await websocket_manager.send_to_user(
                        user_id,
                        WSMessage(
                            type=WSMessageType.STREAM_CHUNK,
                            conversation_id=conversation_id,
                            data={"content": chunk.content, "chunk_type": "text"},
                        ),
                    )
                elif chunk.type == "done":
                    await websocket_manager.send_to_user(
                        user_id,
                        WSMessage(
                            type=WSMessageType.STREAM_END,
                            conversation_id=conversation_id,
                            data=chunk.metadata,
                        ),
                    )

        except Exception as e:
            logger.error(f"WebSocket chat handler error: {e}", exc_info=True)
            await websocket_manager.send_to_user(
                user_id,
                WSMessage(
                    type=WSMessageType.ERROR,
                    conversation_id=conversation_id,
                    data={"error": str(e)},
                ),
            )
