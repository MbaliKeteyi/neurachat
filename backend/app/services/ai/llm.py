"""
NeuraChat AI Service
Core LLM integration with streaming, tool calling, and context management.
Supports OpenAI-compatible APIs.
"""

import asyncio
import json
import logging
import time
from typing import Any, AsyncGenerator, Dict, List, Optional

from openai import AsyncOpenAI
from openai.types.chat import ChatCompletion, ChatCompletionChunk
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.core.config import settings
from app.schemas.schemas import StreamChunk

logger = logging.getLogger(__name__)

# Tool definitions available to the agent
AVAILABLE_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Search the web for current information on a topic.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "The search query"},
                    "num_results": {"type": "integer", "default": 5},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculate",
            "description": "Perform mathematical calculations safely.",
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {"type": "string", "description": "Math expression to evaluate"},
                },
                "required": ["expression"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_current_datetime",
            "description": "Get the current date and time.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "summarize_document",
            "description": "Summarize a document from the user's knowledge base.",
            "parameters": {
                "type": "object",
                "properties": {
                    "document_id": {"type": "string", "description": "The document ID to summarize"},
                    "focus": {"type": "string", "description": "Optional focus area for summarization"},
                },
                "required": ["document_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "save_to_memory",
            "description": "Save an important piece of information to long-term memory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "content": {"type": "string", "description": "Information to remember"},
                    "importance": {
                        "type": "number",
                        "description": "Importance score 0-1",
                        "minimum": 0,
                        "maximum": 1,
                    },
                },
                "required": ["content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "analyze_sentiment",
            "description": "Analyze the sentiment and tone of a text passage.",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "Text to analyze"},
                },
                "required": ["text"],
            },
        },
    },
]


class LLMService:
    """
    Core LLM service supporting:
    - Streaming and non-streaming completions
    - Tool calling with multi-step reasoning
    - Token tracking
    - Automatic retries with exponential backoff
    """

    def __init__(self):
        self.client = AsyncOpenAI(
            api_key=settings.OPENAI_API_KEY,
            base_url=settings.OPENAI_BASE_URL,
            timeout=120.0,
            max_retries=0,  # We handle retries with tenacity
        )
        self.default_model = settings.DEFAULT_MODEL
        self.fallback_model = settings.FALLBACK_MODEL

    def build_system_prompt(
        self,
        base_prompt: Optional[str] = None,
        memories: Optional[List[str]] = None,
        rag_context: Optional[List[str]] = None,
    ) -> str:
        """Build a rich system prompt incorporating memories and RAG context."""
        sections = []

        base = base_prompt or (
            "You are NeuraChat, a highly capable AI assistant with long-term memory, "
            "access to user documents, and a suite of tools. You are helpful, accurate, "
            "and concise. You proactively use your memory and tools when they are relevant."
        )
        sections.append(base)

        if memories:
            memory_text = "\n".join(f"- {m}" for m in memories)
            sections.append(
                f"\n## Relevant Memories\nThe following information from past conversations "
                f"may be relevant:\n{memory_text}"
            )

        if rag_context:
            rag_text = "\n\n---\n\n".join(rag_context)
            sections.append(
                f"\n## Retrieved Knowledge\nThe following documents are relevant to this query:\n\n"
                f"{rag_text}"
            )

        sections.append(
            "\n## Instructions\n"
            "- Use retrieved memories and knowledge when answering\n"
            "- Call tools when they would genuinely help\n"
            "- Be transparent about what you know vs. what you're retrieving\n"
            "- Format responses clearly with markdown when appropriate"
        )

        return "\n".join(sections)

    @retry(
        retry=retry_if_exception_type(Exception),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True,
    )
    async def complete(
        self,
        messages: List[Dict[str, Any]],
        model: Optional[str] = None,
        temperature: float = settings.TEMPERATURE,
        max_tokens: int = settings.MAX_TOKENS_DEFAULT,
        tools: Optional[List[Dict]] = None,
        tool_choice: str = "auto",
    ) -> ChatCompletion:
        """Non-streaming completion with retry logic."""
        try:
            kwargs = {
                "model": model or self.default_model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            if tools:
                kwargs["tools"] = tools
                kwargs["tool_choice"] = tool_choice

            return await self.client.chat.completions.create(**kwargs)
        except Exception as e:
            logger.error(f"LLM completion error with model {model}: {e}")
            # Fallback to cheaper model on error
            if model != self.fallback_model:
                logger.info(f"Falling back to {self.fallback_model}")
                kwargs["model"] = self.fallback_model
                return await self.client.chat.completions.create(**kwargs)
            raise

    async def stream_complete(
        self,
        messages: List[Dict[str, Any]],
        model: Optional[str] = None,
        temperature: float = settings.TEMPERATURE,
        max_tokens: int = settings.MAX_TOKENS_DEFAULT,
        tools: Optional[List[Dict]] = None,
    ) -> AsyncGenerator[StreamChunk, None]:
        """
        Streaming completion yielding StreamChunk objects.
        Handles tool calls mid-stream and multi-turn agent loops.
        """
        start_time = time.monotonic()
        full_content = ""
        tool_calls_buffer: Dict[int, Dict] = {}
        input_tokens = 0
        output_tokens = 0

        try:
            kwargs = {
                "model": model or self.default_model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "stream": True,
                "stream_options": {"include_usage": True},
            }
            if tools:
                kwargs["tools"] = tools
                kwargs["tool_choice"] = "auto"

            yield StreamChunk(type="stream_start", metadata={"model": kwargs["model"]})

            async with self.client.chat.completions.stream(**kwargs) as stream:
                async for chunk in stream:
                    if not chunk.choices:
                        # Usage chunk at the end
                        if hasattr(chunk, "usage") and chunk.usage:
                            input_tokens = chunk.usage.prompt_tokens
                            output_tokens = chunk.usage.completion_tokens
                        continue

                    choice = chunk.choices[0]
                    delta = choice.delta

                    # Text content
                    if delta.content:
                        full_content += delta.content
                        yield StreamChunk(type="text", content=delta.content)

                    # Tool call streaming
                    if delta.tool_calls:
                        for tc in delta.tool_calls:
                            idx = tc.index
                            if idx not in tool_calls_buffer:
                                tool_calls_buffer[idx] = {
                                    "id": tc.id or "",
                                    "name": tc.function.name or "" if tc.function else "",
                                    "arguments": "",
                                }
                            if tc.id:
                                tool_calls_buffer[idx]["id"] = tc.id
                            if tc.function:
                                if tc.function.name:
                                    tool_calls_buffer[idx]["name"] = tc.function.name
                                if tc.function.arguments:
                                    tool_calls_buffer[idx]["arguments"] += tc.function.arguments

                    # Stop reason
                    if choice.finish_reason == "tool_calls" and tool_calls_buffer:
                        for tc_data in tool_calls_buffer.values():
                            yield StreamChunk(
                                type="tool_call",
                                tool_call={
                                    "id": tc_data["id"],
                                    "name": tc_data["name"],
                                    "arguments": tc_data["arguments"],
                                },
                            )

            latency_ms = int((time.monotonic() - start_time) * 1000)
            yield StreamChunk(
                type="done",
                metadata={
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                    "latency_ms": latency_ms,
                    "model": kwargs["model"],
                    "full_content": full_content,
                    "tool_calls": list(tool_calls_buffer.values()),
                },
            )

        except asyncio.CancelledError:
            logger.info("Stream cancelled by client")
            yield StreamChunk(type="error", error="Stream cancelled")
        except Exception as e:
            logger.error(f"Streaming error: {e}", exc_info=True)
            yield StreamChunk(type="error", error=f"Stream error: {str(e)}")

    async def create_embedding(self, text: str) -> List[float]:
        """Create a vector embedding for text."""
        response = await self.client.embeddings.create(
            model=settings.EMBEDDING_MODEL,
            input=text[:8191],  # Max tokens for embedding model
        )
        return response.data[0].embedding

    async def create_embeddings_batch(self, texts: List[str]) -> List[List[float]]:
        """Create embeddings for multiple texts efficiently."""
        response = await self.client.embeddings.create(
            model=settings.EMBEDDING_MODEL,
            input=[t[:8191] for t in texts],
        )
        return [item.embedding for item in sorted(response.data, key=lambda x: x.index)]

    async def summarize_conversation(self, messages: List[Dict[str, str]]) -> str:
        """Create a compressed summary of a conversation for memory storage."""
        summary_messages = [
            {
                "role": "system",
                "content": (
                    "You are a conversation summarizer. Create a concise but comprehensive "
                    "summary of the conversation that captures: key topics discussed, "
                    "decisions made, important facts shared, and user preferences revealed. "
                    "Output only the summary, no preamble."
                ),
            },
            {
                "role": "user",
                "content": f"Summarize this conversation:\n\n{json.dumps(messages, indent=2)}",
            },
        ]

        response = await self.complete(
            messages=summary_messages,
            model=self.fallback_model,
            max_tokens=500,
            temperature=0.3,
        )
        return response.choices[0].message.content or ""

    async def extract_key_facts(self, content: str) -> List[str]:
        """Extract important facts from content for memory storage."""
        response = await self.complete(
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Extract key facts, preferences, and important information from the text. "
                        "Return a JSON array of strings, each being a concise fact. "
                        "Max 5 facts. Return only valid JSON."
                    ),
                },
                {"role": "user", "content": content},
            ],
            model=self.fallback_model,
            max_tokens=300,
            temperature=0.1,
        )

        try:
            raw = response.choices[0].message.content or "[]"
            return json.loads(raw)
        except json.JSONDecodeError:
            return []

    async def generate_conversation_title(self, first_message: str) -> str:
        """Generate a short, descriptive title for a conversation."""
        response = await self.complete(
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Generate a short, descriptive title (max 60 chars) for a conversation "
                        "that starts with the given message. Output only the title, no quotes."
                    ),
                },
                {"role": "user", "content": first_message[:500]},
            ],
            model=self.fallback_model,
            max_tokens=30,
            temperature=0.5,
        )
        return (response.choices[0].message.content or "New Conversation")[:60]


async def warm_up_cache():
    """Pre-warm the LLM service on startup."""
    logger.info("LLM service ready")


# Singleton
llm_service = LLMService()
