"""
NeuraChat Test Configuration
Shared fixtures, test database setup, and mock factories.
"""

import asyncio
import uuid
from typing import AsyncGenerator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from app.main import create_application
from app.core.config import settings
from app.core.security import create_access_token, hash_password
from app.db.models.models import Base, User, Conversation, Message, Memory, Document
from app.db.models.models import MessageRole, ConversationStatus, MemoryType, DocumentStatus
from app.db.session import get_db

# Use SQLite for tests (fast, no external dependency)
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture(scope="session")
def event_loop():
    """Create a single event loop for the test session."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="session")
async def test_engine():
    """Create a test database engine."""
    engine = create_async_engine(
        TEST_DATABASE_URL,
        echo=False,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(test_engine) -> AsyncGenerator[AsyncSession, None]:
    """Provide a clean database session per test with automatic rollback."""
    TestSessionLocal = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )
    async with TestSessionLocal() as session:
        yield session
        await session.rollback()


@pytest_asyncio.fixture
async def app(db_session: AsyncSession) -> FastAPI:
    """Create the FastAPI application with test database override."""
    application = create_application()

    async def override_get_db():
        yield db_session

    application.dependency_overrides[get_db] = override_get_db
    return application


@pytest_asyncio.fixture
async def client(app: FastAPI) -> AsyncGenerator[AsyncClient, None]:
    """Async HTTP test client."""
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as ac:
        yield ac


# ─── User Fixtures ─────────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def test_user(db_session: AsyncSession) -> User:
    """Create a test user in the database."""
    user = User(
        id=uuid.uuid4(),
        email="test@neurachat.ai",
        username="testuser",
        hashed_password=hash_password("TestPassword1"),
        full_name="Test User",
        is_active=True,
        is_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest_asyncio.fixture
async def test_user_2(db_session: AsyncSession) -> User:
    """Second test user for isolation tests."""
    user = User(
        id=uuid.uuid4(),
        email="other@neurachat.ai",
        username="otheruser",
        hashed_password=hash_password("TestPassword1"),
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture
def user_token(test_user: User) -> str:
    """JWT token for the test user."""
    return create_access_token(str(test_user.id))


@pytest.fixture
def auth_headers(user_token: str) -> dict:
    """Authorization headers for authenticated requests."""
    return {"Authorization": f"Bearer {user_token}"}


# ─── Conversation Fixtures ────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def test_conversation(db_session: AsyncSession, test_user: User) -> Conversation:
    """Create a test conversation."""
    conv = Conversation(
        id=uuid.uuid4(),
        user_id=test_user.id,
        title="Test Conversation",
        model="gpt-4o",
        status=ConversationStatus.ACTIVE,
        message_count=0,
    )
    db_session.add(conv)
    await db_session.commit()
    await db_session.refresh(conv)
    return conv


@pytest_asyncio.fixture
async def test_message(
    db_session: AsyncSession, test_conversation: Conversation
) -> Message:
    """Create a test message."""
    msg = Message(
        id=uuid.uuid4(),
        conversation_id=test_conversation.id,
        role=MessageRole.USER,
        content="Hello, test message!",
        input_tokens=10,
        output_tokens=0,
    )
    db_session.add(msg)
    await db_session.commit()
    await db_session.refresh(msg)
    return msg


@pytest_asyncio.fixture
async def test_memory(db_session: AsyncSession, test_user: User) -> Memory:
    """Create a test memory."""
    memory = Memory(
        id=uuid.uuid4(),
        user_id=test_user.id,
        memory_type=MemoryType.LONG_TERM,
        content="User prefers detailed technical explanations.",
        importance_score=0.8,
    )
    db_session.add(memory)
    await db_session.commit()
    await db_session.refresh(memory)
    return memory


@pytest_asyncio.fixture
async def test_document(db_session: AsyncSession, test_user: User) -> Document:
    """Create a test document record."""
    doc = Document(
        id=uuid.uuid4(),
        user_id=test_user.id,
        filename="test_doc.pdf",
        original_filename="test_doc.pdf",
        file_type="pdf",
        file_size=1024,
        file_path="/tmp/test_doc.pdf",
        status=DocumentStatus.READY,
        chunk_count=5,
    )
    db_session.add(doc)
    await db_session.commit()
    await db_session.refresh(doc)
    return doc


# ─── Mock Fixtures ─────────────────────────────────────────────────────────────

@pytest.fixture
def mock_llm_service():
    """Mock LLM service to avoid real API calls in tests."""
    with patch("app.services.ai.llm.llm_service") as mock:
        mock.complete = AsyncMock(return_value=MagicMock(
            choices=[MagicMock(
                message=MagicMock(content="Mocked AI response"),
                finish_reason="stop",
            )],
            usage=MagicMock(prompt_tokens=10, completion_tokens=20, total_tokens=30),
        ))

        async def mock_stream(*args, **kwargs):
            from app.schemas.schemas import StreamChunk
            yield StreamChunk(type="stream_start", metadata={"model": "gpt-4o"})
            yield StreamChunk(type="text", content="Mocked ")
            yield StreamChunk(type="text", content="response")
            yield StreamChunk(type="done", metadata={
                "input_tokens": 10,
                "output_tokens": 5,
                "latency_ms": 100,
                "model": "gpt-4o",
                "full_content": "Mocked response",
                "tool_calls": [],
            })

        mock.stream_complete = mock_stream
        mock.create_embedding = AsyncMock(return_value=[0.1] * 1536)
        mock.create_embeddings_batch = AsyncMock(return_value=[[0.1] * 1536])
        mock.summarize_conversation = AsyncMock(return_value="Test summary.")
        mock.extract_key_facts = AsyncMock(return_value=["Fact 1", "Fact 2"])
        mock.generate_conversation_title = AsyncMock(return_value="Test Title")
        mock.build_system_prompt = MagicMock(return_value="System prompt")
        yield mock


@pytest.fixture
def mock_chroma_service():
    """Mock ChromaDB service."""
    with patch("app.services.ai.chroma.chroma_service") as mock:
        mock.add_memory = AsyncMock(return_value="mem_test123")
        mock.search_memories = AsyncMock(return_value=[])
        mock.delete_memory = AsyncMock(return_value=True)
        mock.add_document_chunks = AsyncMock(return_value=["chunk_0", "chunk_1"])
        mock.search_documents = AsyncMock(return_value=[])
        mock.delete_document_chunks = AsyncMock(return_value=True)
        yield mock


@pytest.fixture
def mock_redis_cache():
    """Mock Redis cache."""
    with patch("app.core.redis.cache") as mock:
        mock.get = AsyncMock(return_value=None)
        mock.set = AsyncMock(return_value=True)
        mock.delete = AsyncMock(return_value=1)
        mock.exists = AsyncMock(return_value=False)
        yield mock
