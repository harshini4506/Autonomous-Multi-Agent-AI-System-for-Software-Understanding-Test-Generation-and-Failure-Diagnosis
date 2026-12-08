import uuid
import datetime
import logging
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.database.models import AuditEvent
from backend.app.llm.adapter import LLMAdapter

class BaseAgent(ABC):
    def __init__(self, name: str, description: str):
        self.name = name
        self.description = description
        self.llm = LLMAdapter()
        self.logger = logging.getLogger(f"Agent.{name}")

    async def log_audit(
        self,
        session: AsyncSession,
        action: str,
        repository_id: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        audit = AuditEvent(
            id=str(uuid.uuid4()),
            repository_id=repository_id,
            agent_name=self.name,
            action=action,
            details=details or {},
            timestamp=datetime.datetime.utcnow()
        )
        session.add(audit)
        await session.flush()
        self.logger.info(f"[{self.name}] {action} on repo {repository_id}")

    @abstractmethod
    async def run(self, *args, **kwargs) -> Any:
        pass
