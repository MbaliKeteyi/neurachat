"""
NeuraChat Integration Tests
End-to-end API tests covering auth, conversations, messages, memory, documents, analytics.
"""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import AsyncClient

from app.db.models.models import (
    User, Conversation, Message, Memory, Document,
    ConversationStatus, MessageRole, MemoryType, DocumentStatus
)
from app.core.security import create_access_token, hash_password


# ─── Auth Integration Tests ───────────────────────────────────────────────────

class TestAuthEndpoints:
    @pytest.mark.asyncio
    async def test_register_success(self, client: AsyncClient, mock_redis_cache):
        response = await client.post("/api/v1/auth/register", json={
            "email": "newuser@neurachat.ai",
            "username": "newuser",
            "password": "SecurePass1",
            "full_name": "New User",
        })
        assert response.status_code == 201
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"
        assert data["expires_in"] > 0

    @pytest.mark.asyncio
    async def test_register_duplicate_email(
        self, client: AsyncClient, test_user: User, mock_redis_cache
    ):
        response = await client.post("/api/v1/auth/register", json={
            "email": test_user.email,
            "username": "another",
            "password": "SecurePass1",
        })
        assert response.status_code == 409

    @pytest.mark.asyncio
    async def test_register_weak_password(self, client: AsyncClient):
        response = await client.post("/api/v1/auth/register", json={
            "email": "weak@test.com",
            "username": "weakuser",
            "password": "weak",
        })
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_login_success(
        self, client: AsyncClient, test_user: User, mock_redis_cache
    ):
        response = await client.post("/api/v1/auth/login", json={
            "email": test_user.email,
            "password": "TestPassword1",
        })
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data

    @pytest.mark.asyncio
    async def test_login_wrong_password(self, client: AsyncClient, test_user: User):
        response = await client.post("/api/v1/auth/login", json={
            "email": test_user.email,
            "password": "WrongPassword1",
        })
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_login_unknown_email(self, client: AsyncClient):
        response = await client.post("/api/v1/auth/login", json={
            "email": "unknown@test.com",
            "password": "SecurePass1",
        })
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_get_me_authenticated(
        self, client: AsyncClient, test_user: User, auth_headers: dict
    ):
        response = await client.get("/api/v1/auth/me", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == test_user.email
        assert data["username"] == test_user.username

    @pytest.mark.asyncio
    async def test_get_me_unauthenticated(self, client: AsyncClient):
        response = await client.get("/api/v1/auth/me")
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_logout(
        self, client: AsyncClient, auth_headers: dict, mock_redis_cache
    ):
        response = await client.post("/api/v1/auth/logout", headers=auth_headers)
        assert response.status_code == 204

    @pytest.mark.asyncio
    async def test_refresh_token(self, client: AsyncClient, mock_redis_cache):
        # Register to get tokens
        reg_response = await client.post("/api/v1/auth/register", json={
            "email": "refresh@test.com",
            "username": "refreshuser",
            "password": "SecurePass1",
        })
        tokens = reg_response.json()
        refresh_token = tokens["refresh_token"]

        # Mock stored refresh token
        mock_redis_cache.get.return_value = refresh_token

        response = await client.post("/api/v1/auth/refresh", json={
            "refresh_token": refresh_token,
        })
        assert response.status_code == 200
        new_tokens = response.json()
        assert "access_token" in new_tokens


# ─── Conversation Integration Tests ──────────────────────────────────────────

class TestConversationEndpoints:
    @pytest.mark.asyncio
    async def test_create_conversation(
        self, client: AsyncClient, auth_headers: dict
    ):
        response = await client.post("/api/v1/conversations/", headers=auth_headers, json={
            "title": "My Test Conversation",
            "model": "gpt-4o",
            "tags": ["test"],
        })
        assert response.status_code == 201
        data = response.json()
        assert data["title"] == "My Test Conversation"
        assert data["model"] == "gpt-4o"
        assert data["status"] == "active"
        assert "id" in data

    @pytest.mark.asyncio
    async def test_list_conversations(
        self, client: AsyncClient, auth_headers: dict, test_conversation: Conversation
    ):
        response = await client.get("/api/v1/conversations/", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert "conversations" in data
        assert "total" in data
        assert data["total"] >= 1

    @pytest.mark.asyncio
    async def test_list_conversations_pagination(
        self, client: AsyncClient, auth_headers: dict
    ):
        response = await client.get(
            "/api/v1/conversations/?page=1&page_size=5",
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data["conversations"]) <= 5

    @pytest.mark.asyncio
    async def test_get_conversation(
        self, client: AsyncClient, auth_headers: dict, test_conversation: Conversation
    ):
        response = await client.get(
            f"/api/v1/conversations/{test_conversation.id}",
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == str(test_conversation.id)

    @pytest.mark.asyncio
    async def test_get_conversation_not_found(
        self, client: AsyncClient, auth_headers: dict
    ):
        response = await client.get(
            f"/api/v1/conversations/{uuid.uuid4()}",
            headers=auth_headers,
        )
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_get_other_user_conversation_fails(
        self, client: AsyncClient, db_session, test_user_2: User, test_conversation: Conversation
    ):
        """Users cannot access other users' conversations."""
        other_token = create_access_token(str(test_user_2.id))
        response = await client.get(
            f"/api/v1/conversations/{test_conversation.id}",
            headers={"Authorization": f"Bearer {other_token}"},
        )
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_update_conversation(
        self, client: AsyncClient, auth_headers: dict, test_conversation: Conversation
    ):
        response = await client.patch(
            f"/api/v1/conversations/{test_conversation.id}",
            headers=auth_headers,
            json={"title": "Updated Title", "is_pinned": True},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["title"] == "Updated Title"
        assert data["is_pinned"] is True

    @pytest.mark.asyncio
    async def test_delete_conversation(
        self, client: AsyncClient, auth_headers: dict, mock_redis_cache
    ):
        # Create one to delete
        create_resp = await client.post(
            "/api/v1/conversations/",
            headers=auth_headers,
            json={"title": "To Delete"},
        )
        conv_id = create_resp.json()["id"]

        response = await client.delete(
            f"/api/v1/conversations/{conv_id}",
            headers=auth_headers,
        )
        assert response.status_code == 204


# ─── Memory Integration Tests ─────────────────────────────────────────────────

class TestMemoryEndpoints:
    @pytest.mark.asyncio
    async def test_list_memories(
        self, client: AsyncClient, auth_headers: dict, test_memory: Memory
    ):
        response = await client.get("/api/v1/memory/", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) >= 1

    @pytest.mark.asyncio
    async def test_search_memories(
        self, client: AsyncClient, auth_headers: dict, test_memory: Memory, mock_chroma_service
    ):
        mock_chroma_service.search_memories.return_value = [
            {
                "id": str(test_memory.id),
                "content": test_memory.content,
                "score": 0.9,
                "metadata": {},
            }
        ]

        response = await client.post(
            "/api/v1/memory/search",
            headers=auth_headers,
            json={"query": "technical explanations", "top_k": 5},
        )
        assert response.status_code == 200
        data = response.json()
        assert "memories" in data
        assert "query" in data
        assert data["query"] == "technical explanations"

    @pytest.mark.asyncio
    async def test_delete_memory(
        self, client: AsyncClient, auth_headers: dict, test_memory: Memory, mock_chroma_service
    ):
        response = await client.delete(
            f"/api/v1/memory/{test_memory.id}",
            headers=auth_headers,
        )
        assert response.status_code == 204

    @pytest.mark.asyncio
    async def test_delete_nonexistent_memory(
        self, client: AsyncClient, auth_headers: dict
    ):
        response = await client.delete(
            f"/api/v1/memory/{uuid.uuid4()}",
            headers=auth_headers,
        )
        assert response.status_code == 404


# ─── Document Integration Tests ───────────────────────────────────────────────

class TestDocumentEndpoints:
    @pytest.mark.asyncio
    async def test_list_documents(
        self, client: AsyncClient, auth_headers: dict, test_document: Document
    ):
        response = await client.get("/api/v1/documents/", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert "documents" in data
        assert data["total"] >= 1

    @pytest.mark.asyncio
    async def test_get_document(
        self, client: AsyncClient, auth_headers: dict, test_document: Document
    ):
        response = await client.get(
            f"/api/v1/documents/{test_document.id}",
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == str(test_document.id)
        assert data["status"] == "ready"

    @pytest.mark.asyncio
    async def test_get_document_not_found(
        self, client: AsyncClient, auth_headers: dict
    ):
        response = await client.get(
            f"/api/v1/documents/{uuid.uuid4()}",
            headers=auth_headers,
        )
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_rag_query(
        self, client: AsyncClient, auth_headers: dict, mock_chroma_service
    ):
        mock_chroma_service.search_documents.return_value = [
            {
                "chroma_id": "chunk_0",
                "content": "Relevant content here",
                "score": 0.85,
                "document_id": str(uuid.uuid4()),
                "chunk_index": 0,
                "metadata": {"original_filename": "test.pdf"},
            }
        ]

        response = await client.post(
            "/api/v1/documents/query",
            headers=auth_headers,
            json={"query": "test query", "top_k": 5},
        )
        assert response.status_code == 200
        data = response.json()
        assert "results" in data
        assert "query" in data
        assert data["query"] == "test query"
        assert "retrieval_time_ms" in data


# ─── Analytics Integration Tests ──────────────────────────────────────────────

class TestAnalyticsEndpoints:
    @pytest.mark.asyncio
    async def test_get_usage_stats(self, client: AsyncClient, auth_headers: dict):
        response = await client.get(
            "/api/v1/analytics/usage?period=7d",
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert "total_messages" in data
        assert "total_tokens_used" in data
        assert "period" in data
        assert data["period"] == "7d"

    @pytest.mark.asyncio
    async def test_get_usage_invalid_period(
        self, client: AsyncClient, auth_headers: dict
    ):
        response = await client.get(
            "/api/v1/analytics/usage?period=invalid",
            headers=auth_headers,
        )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_get_dashboard(self, client: AsyncClient, auth_headers: dict):
        response = await client.get(
            "/api/v1/analytics/dashboard",
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert "summary" in data
        assert "daily_usage" in data
        assert "top_conversations" in data


# ─── Health Check Tests ───────────────────────────────────────────────────────

class TestHealthEndpoints:
    @pytest.mark.asyncio
    async def test_health_check(self, client: AsyncClient):
        response = await client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "version" in data

    @pytest.mark.asyncio
    async def test_unauthenticated_protected_route(self, client: AsyncClient):
        response = await client.get("/api/v1/conversations/")
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_invalid_token_rejected(self, client: AsyncClient):
        response = await client.get(
            "/api/v1/conversations/",
            headers={"Authorization": "Bearer invalid.token.here"},
        )
        assert response.status_code == 401
