"""
NeuraChat ChromaDB Service
Vector store operations for semantic memory and RAG document retrieval.
"""

import logging
import uuid
from typing import Any, Dict, List, Optional, Tuple

import chromadb
from chromadb import AsyncHttpClient
from chromadb.config import Settings as ChromaSettings

from app.core.config import settings
from app.services.ai.llm import llm_service

logger = logging.getLogger(__name__)


class ChromaService:
    """
    ChromaDB operations for:
    - Memory vector storage and semantic search
    - Document chunk storage and hybrid retrieval
    """

    def __init__(self):
        self._client: Optional[AsyncHttpClient] = None

    async def get_client(self) -> AsyncHttpClient:
        """Get or initialize the ChromaDB async client."""
        if self._client is None:
            self._client = await chromadb.AsyncHttpClient(
                host=settings.CHROMA_HOST,
                port=settings.CHROMA_PORT,
                settings=ChromaSettings(anonymized_telemetry=False),
            )
            logger.info(f"ChromaDB client connected to {settings.CHROMA_HOST}:{settings.CHROMA_PORT}")
        return self._client

    async def _get_or_create_collection(self, name: str) -> Any:
        """Get or create a ChromaDB collection."""
        client = await self.get_client()
        return await client.get_or_create_collection(
            name=name,
            metadata={"hnsw:space": "cosine"},
        )

    async def ensure_collections(self) -> None:
        """Ensure all required collections exist on startup."""
        logger.info("Ensuring ChromaDB collections exist...")
        await self._get_or_create_collection(settings.CHROMA_COLLECTION_CONVERSATIONS)
        await self._get_or_create_collection(settings.CHROMA_COLLECTION_DOCUMENTS)
        await self._get_or_create_collection(settings.CHROMA_COLLECTION_KNOWLEDGE)
        logger.info("ChromaDB collections verified")

    # ─── Memory Operations ────────────────────────────────────────────────────

    async def add_memory(
        self,
        memory_id: str,
        user_id: str,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Add a memory to the ChromaDB collection."""
        collection = await self._get_or_create_collection(
            settings.CHROMA_COLLECTION_CONVERSATIONS
        )
        embedding = await llm_service.create_embedding(content)

        chroma_id = f"mem_{memory_id}"
        await collection.upsert(
            ids=[chroma_id],
            embeddings=[embedding],
            documents=[content],
            metadatas=[{
                "user_id": user_id,
                "memory_id": memory_id,
                **(metadata or {}),
            }],
        )
        return chroma_id

    async def search_memories(
        self,
        user_id: str,
        query: str,
        top_k: int = 10,
    ) -> List[Dict[str, Any]]:
        """Semantic search for memories belonging to a user."""
        try:
            collection = await self._get_or_create_collection(
                settings.CHROMA_COLLECTION_CONVERSATIONS
            )
            query_embedding = await llm_service.create_embedding(query)

            results = await collection.query(
                query_embeddings=[query_embedding],
                n_results=top_k,
                where={"user_id": user_id},
                include=["documents", "metadatas", "distances"],
            )

            output = []
            if results["ids"] and results["ids"][0]:
                for i, doc_id in enumerate(results["ids"][0]):
                    # Convert cosine distance to similarity score
                    distance = results["distances"][0][i]
                    similarity = 1.0 - distance

                    # Extract memory_id from metadata
                    meta = results["metadatas"][0][i] if results["metadatas"] else {}
                    output.append({
                        "id": meta.get("memory_id", doc_id.replace("mem_", "")),
                        "chroma_id": doc_id,
                        "content": results["documents"][0][i],
                        "score": similarity,
                        "metadata": meta,
                    })

            return output
        except Exception as e:
            logger.error(f"Memory search error: {e}")
            return []

    async def delete_memory(self, chroma_id: str) -> bool:
        """Delete a memory from ChromaDB."""
        try:
            collection = await self._get_or_create_collection(
                settings.CHROMA_COLLECTION_CONVERSATIONS
            )
            await collection.delete(ids=[chroma_id])
            return True
        except Exception as e:
            logger.error(f"Failed to delete memory {chroma_id}: {e}")
            return False

    # ─── Document / RAG Operations ────────────────────────────────────────────

    async def add_document_chunks(
        self,
        user_id: str,
        document_id: str,
        chunks: List[str],
        metadatas: Optional[List[Dict]] = None,
    ) -> List[str]:
        """Add document chunks to the RAG collection."""
        collection = await self._get_or_create_collection(
            settings.CHROMA_COLLECTION_DOCUMENTS
        )

        # Create embeddings in batch
        embeddings = await llm_service.create_embeddings_batch(chunks)

        ids = [f"doc_{document_id}_chunk_{i}" for i in range(len(chunks))]
        chunk_metadatas = []
        for i, chunk in enumerate(chunks):
            meta = {
                "user_id": user_id,
                "document_id": document_id,
                "chunk_index": i,
                "total_chunks": len(chunks),
            }
            if metadatas and i < len(metadatas):
                meta.update(metadatas[i])
            chunk_metadatas.append(meta)

        await collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=chunks,
            metadatas=chunk_metadatas,
        )

        logger.info(f"Indexed {len(chunks)} chunks for document {document_id}")
        return ids

    async def search_documents(
        self,
        user_id: str,
        query: str,
        top_k: int = 5,
        document_ids: Optional[List[str]] = None,
        min_score: float = settings.RAG_SIMILARITY_THRESHOLD,
    ) -> List[Dict[str, Any]]:
        """Semantic search over user's document chunks."""
        try:
            collection = await self._get_or_create_collection(
                settings.CHROMA_COLLECTION_DOCUMENTS
            )
            query_embedding = await llm_service.create_embedding(query)

            where_filter: Dict[str, Any] = {"user_id": user_id}
            if document_ids:
                where_filter["document_id"] = {"$in": document_ids}

            results = await collection.query(
                query_embeddings=[query_embedding],
                n_results=top_k,
                where=where_filter,
                include=["documents", "metadatas", "distances"],
            )

            output = []
            if results["ids"] and results["ids"][0]:
                for i, doc_id in enumerate(results["ids"][0]):
                    distance = results["distances"][0][i]
                    similarity = 1.0 - distance

                    if similarity < min_score:
                        continue

                    meta = results["metadatas"][0][i] if results["metadatas"] else {}
                    output.append({
                        "chroma_id": doc_id,
                        "content": results["documents"][0][i],
                        "score": similarity,
                        "document_id": meta.get("document_id", ""),
                        "chunk_index": meta.get("chunk_index", 0),
                        "metadata": meta,
                    })

            return sorted(output, key=lambda x: x["score"], reverse=True)
        except Exception as e:
            logger.error(f"Document search error: {e}")
            return []

    async def delete_document_chunks(self, document_id: str) -> bool:
        """Delete all chunks for a document from ChromaDB."""
        try:
            collection = await self._get_or_create_collection(
                settings.CHROMA_COLLECTION_DOCUMENTS
            )
            await collection.delete(where={"document_id": document_id})
            return True
        except Exception as e:
            logger.error(f"Failed to delete document chunks for {document_id}: {e}")
            return False

    async def get_collection_stats(self) -> Dict[str, Any]:
        """Get stats for all collections."""
        try:
            client = await self.get_client()
            collections = await client.list_collections()
            stats = {}
            for col in collections:
                stats[col.name] = {"count": await col.count()}
            return stats
        except Exception as e:
            logger.error(f"Failed to get ChromaDB stats: {e}")
            return {}


async def check_chroma_connection() -> bool:
    """Health check for ChromaDB connectivity."""
    try:
        client = await chromadb.AsyncHttpClient(
            host=settings.CHROMA_HOST,
            port=settings.CHROMA_PORT,
        )
        await client.heartbeat()
        return True
    except Exception as e:
        logger.error(f"ChromaDB health check failed: {e}")
        return False


# Singleton
chroma_service = ChromaService()
