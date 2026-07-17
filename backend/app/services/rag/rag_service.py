"""
NeuraChat RAG Service
Document processing, chunking, vector indexing, and hybrid retrieval
with optional reranking for high-precision knowledge retrieval.
"""

import hashlib
import logging
import os
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update

from app.core.config import settings
from app.db.models.models import Document, DocumentChunk, DocumentStatus
from app.services.ai.chroma import chroma_service
from app.services.ai.llm import llm_service

logger = logging.getLogger(__name__)


class TextChunker:
    """Recursive character-based text chunker with overlap."""

    def __init__(
        self,
        chunk_size: int = settings.RAG_CHUNK_SIZE,
        chunk_overlap: int = settings.RAG_CHUNK_OVERLAP,
    ):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.separators = ["\n\n", "\n", ". ", " ", ""]

    def split(self, text: str) -> List[str]:
        """Split text into overlapping chunks."""
        chunks = []
        text = text.strip()

        if len(text) <= self.chunk_size:
            return [text] if text else []

        # Try to find a good split point
        for sep in self.separators:
            if sep in text:
                splits = text.split(sep)
                current_chunk = ""
                for split in splits:
                    if not split:
                        continue
                    candidate = (current_chunk + sep + split).strip() if current_chunk else split
                    if len(candidate) <= self.chunk_size:
                        current_chunk = candidate
                    else:
                        if current_chunk:
                            chunks.append(current_chunk)
                        current_chunk = split

                if current_chunk:
                    chunks.append(current_chunk)

                # Add overlapping context
                if self.chunk_overlap > 0 and len(chunks) > 1:
                    overlapped = []
                    for i, chunk in enumerate(chunks):
                        if i > 0:
                            prev_words = chunks[i - 1].split()[-self.chunk_overlap // 5:]
                            overlap = " ".join(prev_words)
                            chunk = f"{overlap} {chunk}".strip()
                        overlapped.append(chunk[:self.chunk_size])
                    return overlapped

                return chunks

        # Fallback: hard split
        for i in range(0, len(text), self.chunk_size - self.chunk_overlap):
            chunks.append(text[i:i + self.chunk_size])
        return chunks


class DocumentProcessor:
    """Handles parsing of different document types."""

    async def process(self, file_path: str, file_type: str) -> str:
        """Extract text from a document based on its type."""
        if file_type == "pdf":
            return await self._process_pdf(file_path)
        elif file_type in ("txt", "md"):
            return await self._process_text(file_path)
        elif file_type == "docx":
            return await self._process_docx(file_path)
        elif file_type == "csv":
            return await self._process_csv(file_path)
        elif file_type == "json":
            return await self._process_json(file_path)
        else:
            raise ValueError(f"Unsupported file type: {file_type}")

    async def _process_pdf(self, file_path: str) -> str:
        """Extract text from PDF using PyMuPDF."""
        try:
            import fitz  # PyMuPDF
            doc = fitz.open(file_path)
            pages = []
            for page_num in range(len(doc)):
                page = doc[page_num]
                text = page.get_text("text")
                if text.strip():
                    pages.append(f"[Page {page_num + 1}]\n{text}")
            doc.close()
            return "\n\n".join(pages)
        except ImportError:
            # Fallback to pypdf
            import pypdf
            reader = pypdf.PdfReader(file_path)
            return "\n\n".join(
                f"[Page {i+1}]\n{page.extract_text()}"
                for i, page in enumerate(reader.pages)
                if page.extract_text()
            )

    async def _process_text(self, file_path: str) -> str:
        """Read plain text or markdown files."""
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()

    async def _process_docx(self, file_path: str) -> str:
        """Extract text from Word documents."""
        try:
            from docx import Document
            doc = Document(file_path)
            paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
            return "\n\n".join(paragraphs)
        except ImportError:
            raise ValueError("python-docx not installed for DOCX processing")

    async def _process_csv(self, file_path: str) -> str:
        """Convert CSV to readable text representation."""
        import csv
        rows = []
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            reader = csv.DictReader(f)
            headers = reader.fieldnames or []
            rows.append("Columns: " + ", ".join(headers))
            for i, row in enumerate(reader):
                if i >= 100:  # Limit CSV rows
                    rows.append(f"... ({i} more rows)")
                    break
                rows.append(" | ".join(f"{k}: {v}" for k, v in row.items()))
        return "\n".join(rows)

    async def _process_json(self, file_path: str) -> str:
        """Convert JSON to readable text."""
        import json
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return json.dumps(data, indent=2)[:50000]  # Cap at 50k chars


class RAGService:
    """
    Full RAG pipeline:
    1. Document ingestion and chunking
    2. Vector indexing in ChromaDB
    3. Hybrid retrieval (semantic + keyword)
    4. Optional reranking
    5. Context assembly for LLM
    """

    def __init__(self):
        self.chunker = TextChunker()
        self.processor = DocumentProcessor()

    async def ingest_document(
        self,
        db: AsyncSession,
        document_id: str,
        user_id: str,
        file_path: str,
        file_type: str,
        original_filename: str,
    ) -> Document:
        """Full ingestion pipeline for a document."""
        # Mark as processing
        await db.execute(
            update(Document)
            .where(Document.id == uuid.UUID(document_id))
            .values(status=DocumentStatus.PROCESSING)
        )
        await db.commit()

        try:
            # 1. Extract text
            logger.info(f"Processing document {document_id} ({file_type})")
            raw_text = await self.processor.process(file_path, file_type)

            if not raw_text.strip():
                raise ValueError("Document contains no extractable text")

            # 2. Chunk the text
            chunks = self.chunker.split(raw_text)
            logger.info(f"Document {document_id} split into {len(chunks)} chunks")

            # 3. Prepare metadata per chunk
            chunk_metadatas = [
                {
                    "original_filename": original_filename,
                    "file_type": file_type,
                    "chunk_index": i,
                }
                for i in range(len(chunks))
            ]

            # 4. Index in ChromaDB
            await chroma_service.add_document_chunks(
                user_id=user_id,
                document_id=document_id,
                chunks=chunks,
                metadatas=chunk_metadatas,
            )

            # 5. Store chunks in PostgreSQL
            db_chunks = [
                DocumentChunk(
                    document_id=uuid.UUID(document_id),
                    chunk_index=i,
                    content=chunk,
                    chroma_id=f"doc_{document_id}_chunk_{i}",
                    token_count=len(chunk.split()) * 4 // 3,  # Approx token count
                    metadata=chunk_metadatas[i],
                )
                for i, chunk in enumerate(chunks)
            ]
            db.add_all(db_chunks)

            # 6. Update document status
            await db.execute(
                update(Document)
                .where(Document.id == uuid.UUID(document_id))
                .values(
                    status=DocumentStatus.READY,
                    chunk_count=len(chunks),
                    collection_name=settings.CHROMA_COLLECTION_DOCUMENTS,
                    processing_metadata={"total_chars": len(raw_text), "chunk_count": len(chunks)},
                )
            )
            await db.commit()

            logger.info(f"Document {document_id} successfully ingested: {len(chunks)} chunks")

            stmt = select(Document).where(Document.id == uuid.UUID(document_id))
            result = await db.execute(stmt)
            return result.scalar_one()

        except Exception as e:
            logger.error(f"Document ingestion failed for {document_id}: {e}")
            await db.execute(
                update(Document)
                .where(Document.id == uuid.UUID(document_id))
                .values(
                    status=DocumentStatus.FAILED,
                    error_message=str(e)[:1000],
                )
            )
            await db.commit()
            raise

    async def retrieve(
        self,
        user_id: str,
        query: str,
        document_ids: Optional[List[str]] = None,
        top_k: int = settings.RAG_TOP_K,
        use_hybrid: bool = settings.RAG_HYBRID_SEARCH,
        use_reranking: bool = settings.RAG_RERANKING,
    ) -> List[Dict[str, Any]]:
        """
        Retrieve relevant document chunks using hybrid search.

        Hybrid search combines:
        - Semantic search (vector similarity)
        - Keyword search (BM25-style term matching)
        """
        # Semantic search
        semantic_results = await chroma_service.search_documents(
            user_id=user_id,
            query=query,
            top_k=top_k * 2 if use_reranking else top_k,
            document_ids=document_ids,
        )

        if not semantic_results:
            return []

        results = semantic_results

        # Hybrid: boost results that also match keywords
        if use_hybrid:
            query_terms = set(query.lower().split())
            for result in results:
                content_lower = result["content"].lower()
                term_matches = sum(1 for term in query_terms if term in content_lower)
                keyword_boost = term_matches / max(len(query_terms), 1) * 0.15
                result["hybrid_score"] = result["score"] + keyword_boost

            results.sort(key=lambda x: x.get("hybrid_score", x["score"]), reverse=True)

        # Reranking with LLM
        if use_reranking and len(results) > top_k:
            results = await self._rerank(query, results, top_k)

        return results[:top_k]

    async def _rerank(
        self,
        query: str,
        results: List[Dict[str, Any]],
        top_k: int,
    ) -> List[Dict[str, Any]]:
        """Use LLM to rerank retrieved chunks by relevance."""
        try:
            chunks_text = "\n\n".join(
                f"[{i}] {r['content'][:300]}" for i, r in enumerate(results[:top_k * 2])
            )
            response = await llm_service.complete(
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are a relevance ranker. Given a query and document chunks, "
                            "return a JSON array of chunk indices sorted by relevance (most "
                            "relevant first). Output only the JSON array, e.g. [2,0,3,1]."
                        ),
                    },
                    {
                        "role": "user",
                        "content": f"Query: {query}\n\nChunks:\n{chunks_text}",
                    },
                ],
                model=settings.FALLBACK_MODEL,
                max_tokens=100,
                temperature=0.0,
            )

            import json
            ranking = json.loads(response.choices[0].message.content or "[]")
            reranked = [results[i] for i in ranking if i < len(results)]
            # Append any not in ranking
            ranked_set = set(ranking)
            for i, r in enumerate(results):
                if i not in ranked_set:
                    reranked.append(r)

            return reranked[:top_k]

        except Exception as e:
            logger.warning(f"Reranking failed, using semantic order: {e}")
            return results[:top_k]

    async def build_rag_context(
        self,
        user_id: str,
        query: str,
        document_ids: Optional[List[str]] = None,
    ) -> Tuple[List[str], List[Dict]]:
        """
        Build RAG context strings for prompt injection.
        Returns (context_strings, raw_results).
        """
        results = await self.retrieve(
            user_id=user_id,
            query=query,
            document_ids=document_ids,
        )

        if not results:
            return [], []

        context_strings = []
        for r in results:
            doc_name = r.get("metadata", {}).get("original_filename", "Document")
            score = r.get("score", 0)
            context_strings.append(
                f"Source: {doc_name} (relevance: {score:.2f})\n{r['content']}"
            )

        return context_strings, results


# Singleton
rag_service = RAGService()
