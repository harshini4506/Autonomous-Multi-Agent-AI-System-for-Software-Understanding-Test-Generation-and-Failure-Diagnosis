from typing import List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.database.models import KnowledgeChunk
from backend.app.rag.embedder import embedder
from backend.app.schemas.common import KnowledgeSearchResult

class CodeRetriever:
    @staticmethod
    async def search(
        session: AsyncSession,
        repository_id: str,
        query: str,
        top_k: int = 5,
        filter_type: Optional[str] = None
    ) -> List[KnowledgeSearchResult]:
        query_vec = embedder.embed_text(query)
        keywords = [k.lower() for k in query.split() if len(k) > 2]

        stmt = select(KnowledgeChunk).where(KnowledgeChunk.repository_id == repository_id)
        if filter_type:
            stmt = stmt.where(KnowledgeChunk.chunk_type == filter_type)

        result = await session.execute(stmt)
        chunks = result.scalars().all()

        scored_results = []
        for chunk in chunks:
            # Semantic cosine similarity
            chunk_vec = chunk.embedding_vector or []
            semantic_score = embedder.cosine_similarity(query_vec, chunk_vec) if chunk_vec else 0.0

            # Keyword lexical match boost
            content_lower = chunk.content.lower()
            symbol_lower = (chunk.symbol_name or "").lower()
            keyword_hits = sum(1 for kw in keywords if kw in content_lower or kw in symbol_lower)
            lexical_boost = min(0.3, keyword_hits * 0.1)

            final_score = (0.7 * semantic_score) + (0.3 * min(1.0, lexical_boost))

            scored_results.append((final_score, chunk))

        # Sort descending by score
        scored_results.sort(key=lambda x: x[0], reverse=True)
        top_matches = scored_results[:top_k]

        search_results = []
        for score, chunk in top_matches:
            search_results.append(KnowledgeSearchResult(
                chunk_id=chunk.id,
                file_path=chunk.file_path,
                symbol_name=chunk.symbol_name,
                start_line=chunk.start_line,
                end_line=chunk.end_line,
                content=chunk.content,
                similarity_score=round(score, 4)
            ))

        return search_results
