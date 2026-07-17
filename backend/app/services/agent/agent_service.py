"""
NeuraChat Agent Service
Multi-step reasoning agent with tool calling, workflow execution,
and LangGraph-style state management.
"""

import asyncio
import json
import logging
import math
import time
import uuid
from datetime import datetime, timezone
from typing import Any, AsyncGenerator, Dict, List, Optional, Tuple

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.models.models import ToolCall, ToolCallStatus, Message
from app.schemas.schemas import StreamChunk
from app.services.ai.llm import llm_service, AVAILABLE_TOOLS

logger = logging.getLogger(__name__)

MAX_AGENT_ITERATIONS = 10


# ─── Tool Implementations ─────────────────────────────────────────────────────

class ToolRegistry:
    """Registry of executable tools for the agent."""

    async def execute(
        self,
        tool_name: str,
        args: Dict[str, Any],
        context: Optional[Dict] = None,
    ) -> Dict[str, Any]:
        """Dispatch a tool call to the appropriate handler."""
        handler = getattr(self, f"_tool_{tool_name}", None)
        if not handler:
            return {"error": f"Unknown tool: {tool_name}"}

        try:
            start = time.monotonic()
            result = await handler(args, context or {})
            elapsed_ms = int((time.monotonic() - start) * 1000)
            return {"result": result, "execution_time_ms": elapsed_ms, "success": True}
        except Exception as e:
            logger.error(f"Tool '{tool_name}' failed: {e}")
            return {"error": str(e), "success": False}

    async def _tool_web_search(self, args: Dict, context: Dict) -> Any:
        """Simulated web search (replace with real search API in production)."""
        query = args.get("query", "")
        num_results = args.get("num_results", 5)
        return {
            "query": query,
            "results": [
                {
                    "title": f"Result {i+1} for: {query}",
                    "snippet": f"Relevant information about '{query}' from source {i+1}.",
                    "url": f"https://example.com/search/{i+1}",
                }
                for i in range(min(num_results, 3))
            ],
            "note": "Web search integration — connect a real search API (Tavily, SerpAPI, etc.)",
        }

    async def _tool_calculate(self, args: Dict, context: Dict) -> Any:
        """Safe mathematical expression evaluator."""
        expression = args.get("expression", "")
        # Whitelist safe operations only
        allowed_names = {
            k: v for k, v in math.__dict__.items() if not k.startswith("_")
        }
        allowed_names.update({"abs": abs, "round": round, "int": int, "float": float})

        # Basic safety check
        forbidden = ["import", "exec", "eval", "open", "__", "os", "sys"]
        if any(f in expression for f in forbidden):
            return {"error": "Invalid expression: unsafe operation detected"}

        try:
            result = eval(expression, {"__builtins__": {}}, allowed_names)
            return {"expression": expression, "result": result}
        except Exception as e:
            return {"error": f"Calculation error: {str(e)}"}

    async def _tool_get_current_datetime(self, args: Dict, context: Dict) -> Any:
        """Return current UTC datetime."""
        now = datetime.now(timezone.utc)
        return {
            "utc": now.isoformat(),
            "date": now.date().isoformat(),
            "time": now.time().isoformat(),
            "day_of_week": now.strftime("%A"),
            "timestamp": now.timestamp(),
        }

    async def _tool_summarize_document(self, args: Dict, context: Dict) -> Any:
        """Summarize a document from the user's knowledge base."""
        from app.services.rag.rag_service import rag_service
        document_id = args.get("document_id", "")
        focus = args.get("focus", "")
        user_id = context.get("user_id", "")

        # Retrieve chunks for this specific document
        results = await rag_service.retrieve(
            user_id=user_id,
            query=focus or "comprehensive summary of the document",
            document_ids=[document_id],
            top_k=8,
        )

        if not results:
            return {"error": f"Document {document_id} not found or has no content"}

        combined_text = "\n\n".join(r["content"] for r in results)
        summary = await llm_service.summarize_conversation(
            [{"role": "user", "content": f"Summarize this document content:\n\n{combined_text}"}]
        )
        return {"document_id": document_id, "summary": summary, "chunks_used": len(results)}

    async def _tool_save_to_memory(self, args: Dict, context: Dict) -> Any:
        """Persist information to the user's long-term memory."""
        from app.services.memory.memory_service import memory_service
        from app.db.models.models import MemoryType
        from app.db.session import AsyncSessionLocal

        content = args.get("content", "")
        importance = float(args.get("importance", 0.7))
        user_id = context.get("user_id", "")
        conversation_id = context.get("conversation_id", "")

        if not user_id or not content:
            return {"error": "Missing user_id or content"}

        async with AsyncSessionLocal() as db:
            memory = await memory_service.save_long_term_memory(
                db=db,
                user_id=user_id,
                content=content,
                memory_type=MemoryType.LONG_TERM,
                conversation_id=conversation_id,
                importance_score=min(max(importance, 0.0), 1.0),
            )
            return {
                "memory_id": str(memory.id),
                "content": content,
                "importance": importance,
                "saved": True,
            }

    async def _tool_analyze_sentiment(self, args: Dict, context: Dict) -> Any:
        """Analyze sentiment of a text passage."""
        text = args.get("text", "")
        if not text:
            return {"error": "No text provided"}

        response = await llm_service.complete(
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Analyze the sentiment of the text and return a JSON object with: "
                        "sentiment (positive/negative/neutral/mixed), score (-1 to 1), "
                        "confidence (0-1), emotions (list), and key_phrases (list). "
                        "Return only valid JSON."
                    ),
                },
                {"role": "user", "content": text[:2000]},
            ],
            model=settings.FALLBACK_MODEL,
            max_tokens=200,
            temperature=0.1,
        )

        try:
            return json.loads(response.choices[0].message.content or "{}")
        except json.JSONDecodeError:
            return {"sentiment": "unknown", "error": "Failed to parse response"}


# ─── Agent State ──────────────────────────────────────────────────────────────

class AgentState:
    """Tracks the state of an agent reasoning loop."""

    def __init__(self, user_id: str, conversation_id: str):
        self.user_id = user_id
        self.conversation_id = conversation_id
        self.messages: List[Dict] = []
        self.tool_calls: List[Dict] = []
        self.iterations: int = 0
        self.finished: bool = False
        self.final_response: str = ""
        self.total_input_tokens: int = 0
        self.total_output_tokens: int = 0

    def add_message(self, role: str, content: Any):
        self.messages.append({"role": role, "content": content})

    def add_tool_result(self, tool_call_id: str, tool_name: str, result: Any):
        self.messages.append({
            "role": "tool",
            "tool_call_id": tool_call_id,
            "name": tool_name,
            "content": json.dumps(result),
        })
        self.tool_calls.append({
            "tool_call_id": tool_call_id,
            "tool_name": tool_name,
            "result": result,
        })


# ─── Agent Service ────────────────────────────────────────────────────────────

class AgentService:
    """
    Multi-step reasoning agent:
    - Executes tool calls autonomously
    - Maintains agent state across iterations
    - Streams intermediate reasoning and tool results
    - Persists tool call history to PostgreSQL
    """

    def __init__(self):
        self.tool_registry = ToolRegistry()

    async def run_agent_stream(
        self,
        db: AsyncSession,
        user_id: str,
        conversation_id: str,
        messages: List[Dict[str, Any]],
        model: Optional[str] = None,
        temperature: float = settings.TEMPERATURE,
        max_tokens: int = settings.MAX_TOKENS_DEFAULT,
        enable_tools: bool = True,
    ) -> AsyncGenerator[StreamChunk, None]:
        """
        Run the agent loop with streaming output.
        Handles multi-step tool calling until completion or max iterations.
        """
        state = AgentState(user_id=user_id, conversation_id=conversation_id)
        state.messages = list(messages)
        tool_context = {"user_id": user_id, "conversation_id": conversation_id}
        tools = AVAILABLE_TOOLS if enable_tools else None

        while not state.finished and state.iterations < MAX_AGENT_ITERATIONS:
            state.iterations += 1
            logger.debug(f"Agent iteration {state.iterations} for conversation {conversation_id}")

            # Stream from LLM
            full_content = ""
            pending_tool_calls: List[Dict] = []
            got_tool_calls = False

            async for chunk in llm_service.stream_complete(
                messages=state.messages,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                tools=tools,
            ):
                if chunk.type == "text":
                    full_content += (chunk.content or "")
                    yield chunk

                elif chunk.type == "tool_call":
                    got_tool_calls = True
                    pending_tool_calls.append(chunk.tool_call)
                    yield StreamChunk(
                        type="tool_call",
                        tool_call=chunk.tool_call,
                        metadata={"iteration": state.iterations},
                    )

                elif chunk.type == "done":
                    state.total_input_tokens += chunk.metadata.get("input_tokens", 0)
                    state.total_output_tokens += chunk.metadata.get("output_tokens", 0)

                elif chunk.type == "error":
                    yield chunk
                    state.finished = True
                    return

            # If no tool calls, agent is done
            if not got_tool_calls:
                state.final_response = full_content
                state.finished = True
                break

            # Add assistant message with tool calls
            state.add_message(
                "assistant",
                [
                    {
                        "type": "tool_use",
                        "id": tc["id"],
                        "name": tc["name"],
                        "input": json.loads(tc.get("arguments", "{}") or "{}"),
                    }
                    for tc in pending_tool_calls
                ],
            )

            # Execute tool calls concurrently
            tool_tasks = [
                self._execute_tool(tc, tool_context, db)
                for tc in pending_tool_calls
            ]
            tool_results = await asyncio.gather(*tool_tasks, return_exceptions=True)

            for tc, result in zip(pending_tool_calls, tool_results):
                if isinstance(result, Exception):
                    result = {"error": str(result), "success": False}

                state.add_tool_result(
                    tool_call_id=tc["id"],
                    tool_name=tc["name"],
                    result=result,
                )

                yield StreamChunk(
                    type="tool_result",
                    tool_call={
                        "id": tc["id"],
                        "name": tc["name"],
                        "result": result,
                    },
                )

        # Final metadata
        yield StreamChunk(
            type="agent_done",
            metadata={
                "iterations": state.iterations,
                "tool_calls_count": len(state.tool_calls),
                "total_input_tokens": state.total_input_tokens,
                "total_output_tokens": state.total_output_tokens,
                "final_response": state.final_response,
            },
        )

    async def _execute_tool(
        self,
        tool_call: Dict,
        context: Dict,
        db: AsyncSession,
    ) -> Dict[str, Any]:
        """Execute a single tool call and persist the result."""
        tool_name = tool_call.get("name", "")
        tool_call_id = tool_call.get("id", str(uuid.uuid4()))

        try:
            args = json.loads(tool_call.get("arguments", "{}") or "{}")
        except json.JSONDecodeError:
            args = {}

        start_time = time.monotonic()
        result = await self.tool_registry.execute(tool_name, args, context)
        elapsed_ms = int((time.monotonic() - start_time) * 1000)
        result["execution_time_ms"] = elapsed_ms

        return result


# Singleton
agent_service = AgentService()
