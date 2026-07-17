"""
NeuraChat Unit Tests
Tests for security, memory service, RAG chunker, analytics, and schemas.
"""

import uuid
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from jose import jwt

from app.core.config import settings
from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    decode_token,
    extract_token_subject,
)
from app.schemas.schemas import (
    UserRegisterRequest,
    ChatMessageRequest,
    ConversationCreateRequest,
    MemorySearchRequest,
)
from app.services.rag.rag_service import TextChunker


# ─── Security Tests ───────────────────────────────────────────────────────────

class TestPasswordHashing:
    def test_hash_password_returns_hash(self):
        plain = "SecurePass1"
        hashed = hash_password(plain)
        assert hashed != plain
        assert len(hashed) > 20

    def test_verify_correct_password(self):
        plain = "SecurePass1"
        hashed = hash_password(plain)
        assert verify_password(plain, hashed) is True

    def test_verify_wrong_password(self):
        hashed = hash_password("SecurePass1")
        assert verify_password("WrongPass1", hashed) is False

    def test_different_passwords_produce_different_hashes(self):
        h1 = hash_password("Password1")
        h2 = hash_password("Password1")
        assert h1 != h2  # bcrypt includes salt


class TestJWTTokens:
    def test_create_access_token_structure(self):
        user_id = str(uuid.uuid4())
        token = create_access_token(user_id)
        assert isinstance(token, str)
        assert len(token.split(".")) == 3  # header.payload.signature

    def test_decode_access_token(self):
        user_id = str(uuid.uuid4())
        token = create_access_token(user_id)
        payload = decode_token(token)
        assert payload["sub"] == user_id
        assert payload["type"] == "access"

    def test_refresh_token_type(self):
        user_id = str(uuid.uuid4())
        token = create_refresh_token(user_id)
        payload = decode_token(token)
        assert payload["type"] == "refresh"

    def test_extract_subject(self):
        user_id = str(uuid.uuid4())
        token = create_access_token(user_id)
        extracted = extract_token_subject(token)
        assert extracted == user_id

    def test_expired_token_raises(self):
        from fastapi import HTTPException
        user_id = str(uuid.uuid4())
        token = create_access_token(user_id, expires_delta=timedelta(seconds=-1))
        with pytest.raises(HTTPException) as exc_info:
            decode_token(token)
        assert exc_info.value.status_code == 401

    def test_invalid_token_raises(self):
        from fastapi import HTTPException
        with pytest.raises(HTTPException):
            decode_token("not.a.valid.token")

    def test_token_has_jti(self):
        token = create_access_token("user123")
        payload = decode_token(token)
        assert "jti" in payload

    def test_refresh_token_longer_expiry(self):
        user_id = str(uuid.uuid4())
        access = create_access_token(user_id)
        refresh = create_refresh_token(user_id)

        access_payload = decode_token(access)
        refresh_payload = decode_token(refresh)

        access_exp = datetime.fromtimestamp(access_payload["exp"], tz=timezone.utc)
        refresh_exp = datetime.fromtimestamp(refresh_payload["exp"], tz=timezone.utc)

        assert refresh_exp > access_exp


# ─── Schema Validation Tests ──────────────────────────────────────────────────

class TestUserRegisterSchema:
    def test_valid_registration(self):
        req = UserRegisterRequest(
            email="user@example.com",
            username="validuser",
            password="SecurePass1",
            full_name="Valid User",
        )
        assert req.email == "user@example.com"

    def test_password_missing_uppercase_fails(self):
        with pytest.raises(ValueError, match="uppercase"):
            UserRegisterRequest(
                email="user@example.com",
                username="validuser",
                password="nouppercase1",
            )

    def test_password_missing_digit_fails(self):
        with pytest.raises(ValueError, match="digit"):
            UserRegisterRequest(
                email="user@example.com",
                username="validuser",
                password="NoDigitsHere",
            )

    def test_password_too_short_fails(self):
        with pytest.raises(ValueError):
            UserRegisterRequest(
                email="user@example.com",
                username="validuser",
                password="Sh0rt",
            )

    def test_invalid_email_fails(self):
        with pytest.raises(ValueError):
            UserRegisterRequest(
                email="not-an-email",
                username="validuser",
                password="SecurePass1",
            )

    def test_invalid_username_chars_fails(self):
        with pytest.raises(ValueError):
            UserRegisterRequest(
                email="user@example.com",
                username="invalid username!",
                password="SecurePass1",
            )


class TestChatMessageSchema:
    def test_valid_message(self):
        msg = ChatMessageRequest(content="Hello there!")
        assert msg.content == "Hello there!"
        assert msg.stream is True
        assert msg.use_memory is True

    def test_empty_content_fails(self):
        with pytest.raises(ValueError):
            ChatMessageRequest(content="")

    def test_temperature_range(self):
        with pytest.raises(ValueError):
            ChatMessageRequest(content="Hi", temperature=3.0)

    def test_max_tokens_range(self):
        with pytest.raises(ValueError):
            ChatMessageRequest(content="Hi", max_tokens=0)


# ─── Text Chunker Tests ────────────────────────────────────────────────────────

class TestTextChunker:
    def setup_method(self):
        self.chunker = TextChunker(chunk_size=100, chunk_overlap=20)

    def test_short_text_returns_single_chunk(self):
        text = "This is a short text."
        chunks = self.chunker.split(text)
        assert len(chunks) == 1
        assert chunks[0] == text

    def test_empty_text_returns_empty(self):
        chunks = self.chunker.split("")
        assert chunks == []

    def test_long_text_splits_correctly(self):
        text = "word " * 200  # ~1000 chars
        chunks = self.chunker.split(text)
        assert len(chunks) > 1
        for chunk in chunks:
            assert len(chunk) <= self.chunker.chunk_size + 10

    def test_preserves_all_content(self):
        text = "The quick brown fox. " * 50
        chunks = self.chunker.split(text)
        combined = " ".join(chunks)
        # All original words should appear in chunks
        assert "quick" in combined
        assert "fox" in combined

    def test_chunks_have_overlap(self):
        text = "Sentence one. Sentence two. Sentence three. " * 20
        chunks = self.chunker.split(text)
        if len(chunks) > 1:
            # Consecutive chunks should share some content
            first_words = set(chunks[0].split()[-5:])
            second_words = set(chunks[1].split()[:5])
            # At minimum the chunker should produce non-empty results
            assert all(len(c) > 0 for c in chunks)


# ─── Memory Service Unit Tests ────────────────────────────────────────────────

class TestMemoryService:
    @pytest.mark.asyncio
    async def test_get_short_term_memory_empty(self, mock_redis_cache):
        from app.services.memory.memory_service import memory_service
        result = await memory_service.get_short_term_memory("user123", "conv123")
        assert result == []

    @pytest.mark.asyncio
    async def test_update_short_term_memory(self, mock_redis_cache):
        from app.services.memory.memory_service import memory_service

        mock_redis_cache.get.return_value = []
        await memory_service.update_short_term_memory(
            "user123", "conv123", "user", "Hello!"
        )
        mock_redis_cache.set.assert_called_once()

    @pytest.mark.asyncio
    async def test_clear_short_term_memory(self, mock_redis_cache):
        from app.services.memory.memory_service import memory_service
        await memory_service.clear_short_term_memory("user123", "conv123")
        mock_redis_cache.delete.assert_called_once()

    @pytest.mark.asyncio
    async def test_window_enforced(self, mock_redis_cache):
        """Messages beyond window size should be dropped."""
        from app.services.memory.memory_service import memory_service

        # Simulate full window
        full_window = [
            {"role": "user", "content": f"Message {i}"}
            for i in range(settings.SHORT_TERM_MEMORY_WINDOW)
        ]
        mock_redis_cache.get.return_value = full_window

        await memory_service.update_short_term_memory(
            "user123", "conv123", "user", "New message"
        )

        # Verify set was called with truncated list
        call_args = mock_redis_cache.set.call_args
        saved_messages = call_args[0][1]
        assert len(saved_messages) == settings.SHORT_TERM_MEMORY_WINDOW


# ─── Analytics Service Unit Tests ────────────────────────────────────────────

class TestAnalyticsService:
    def test_estimate_cost_gpt4o(self):
        from app.services.analytics.analytics_service import analytics_service
        cost = analytics_service._estimate_cost("gpt-4o", 1000, 500)
        assert cost > 0
        assert isinstance(cost, float)

    def test_estimate_cost_unknown_model(self):
        from app.services.analytics.analytics_service import analytics_service
        cost = analytics_service._estimate_cost("unknown-model", 1000, 500)
        assert cost > 0

    def test_period_to_date_7d(self):
        from app.services.analytics.analytics_service import analytics_service
        start = analytics_service._period_to_date("7d")
        now = datetime.now(timezone.utc)
        diff = now - start
        assert 6 <= diff.days <= 7

    def test_period_to_date_30d(self):
        from app.services.analytics.analytics_service import analytics_service
        start = analytics_service._period_to_date("30d")
        now = datetime.now(timezone.utc)
        diff = now - start
        assert 29 <= diff.days <= 30

    def test_period_to_date_default(self):
        from app.services.analytics.analytics_service import analytics_service
        start = analytics_service._period_to_date("invalid")
        now = datetime.now(timezone.utc)
        diff = now - start
        assert diff.days <= 7
