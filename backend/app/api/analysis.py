from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.database.session import get_db
from backend.app.database.models import Repository, RepositoryAnalysis, KnowledgeChunk, GraphRelationship
from backend.app.schemas.common import (
    RepositoryAnalysisResponse, KnowledgeGraphResponse, GraphNode, GraphEdge,
    KnowledgeChunkResponse, KnowledgeSearchRequest, KnowledgeSearchResult
)
from backend.app.agents.repo_understanding import RepositoryUnderstandingAgent
from backend.app.rag.retriever import CodeRetriever

router = APIRouter(prefix="/repositories/{repo_id}", tags=["Analysis & Knowledge Graph"])

@router.post("/analyze", response_model=RepositoryAnalysisResponse)
async def trigger_repository_analysis(repo_id: str, db: AsyncSession = Depends(get_db)):
    repo = await db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")

    agent = RepositoryUnderstandingAgent()
    analysis = await agent.run(db, repo)
    await db.commit()
    await db.refresh(analysis)
    return analysis

@router.get("/analysis", response_model=RepositoryAnalysisResponse)
async def get_repository_analysis(repo_id: str, db: AsyncSession = Depends(get_db)):
    stmt = select(RepositoryAnalysis).where(RepositoryAnalysis.repository_id == repo_id)
    res = await db.execute(stmt)
    analysis = res.scalars().first()
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found for this repository")
    return analysis

@router.get("/graph", response_model=KnowledgeGraphResponse)
async def get_repository_knowledge_graph(repo_id: str, db: AsyncSession = Depends(get_db)):
    stmt = select(GraphRelationship).where(GraphRelationship.repository_id == repo_id)
    res = await db.execute(stmt)
    relationships = list(res.scalars().all())

    # Build unique nodes from edges
    nodes_map = {}
    edges = []
    for rel in relationships:
        if rel.source_entity not in nodes_map:
            nodes_map[rel.source_entity] = GraphNode(
                id=rel.source_entity,
                label=rel.source_entity.split(":")[-1],
                type="entity"
            )
        if rel.target_entity not in nodes_map:
            nodes_map[rel.target_entity] = GraphNode(
                id=rel.target_entity,
                label=rel.target_entity.split(":")[-1],
                type="entity"
            )
        edges.append(GraphEdge(
            source=rel.source_entity,
            target=rel.target_entity,
            relation=rel.relation_type,
            confidence=rel.confidence
        ))

    return KnowledgeGraphResponse(nodes=list(nodes_map.values()), edges=edges)

@router.get("/chunks", response_model=List[KnowledgeChunkResponse])
async def list_knowledge_chunks(repo_id: str, db: AsyncSession = Depends(get_db)):
    stmt = select(KnowledgeChunk).where(KnowledgeChunk.repository_id == repo_id).limit(100)
    res = await db.execute(stmt)
    return list(res.scalars().all())

@router.post("/search-knowledge", response_model=List[KnowledgeSearchResult])
async def search_knowledge_base(
    repo_id: str,
    payload: KnowledgeSearchRequest,
    db: AsyncSession = Depends(get_db)
):
    results = await CodeRetriever.search(
        session=db,
        repository_id=repo_id,
        query=payload.query,
        top_k=payload.top_k,
        filter_type=payload.filter_type
    )
    return results
