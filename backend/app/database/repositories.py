"""
Write operations & pgvector query definitions for VeriVote-AI
"""
import uuid
from datetime import datetime, timezone
from typing import Optional
import numpy as np  # type: ignore
import structlog  # type: ignore
from sqlalchemy import select, update  # type: ignore
from sqlalchemy.ext.asyncio import AsyncSession  # type: ignore

from app.database.models import (
    Voter, VerificationLog, Operator, Election,
    VoteStatus, VerificationResult, ElectionMode,
)

logger = structlog.get_logger()


# ─── Voter Repository ────────────────────────────────────────────────────────

class VoterRepository:

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_voter_id(self, voter_id: str) -> Optional[Voter]:
        result = await self.session.execute(
            select(Voter).where(Voter.voter_id == voter_id)
        )
        return result.scalar_one_or_none()

    async def get_by_id(self, voter_uuid: uuid.UUID) -> Optional[Voter]:
        result = await self.session.execute(
            select(Voter).where(Voter.id == voter_uuid)
        )
        return result.scalar_one_or_none()

    async def search_by_embedding(
        self,
        embedding: list[float],
        threshold: float = 0.65,
        limit: int = 5,
    ) -> list[tuple[Voter, float]]:
        """
        Cosine similarity search using pgvector.
        Returns voters with similarity scores above threshold.
        """
        result = await self.session.execute(
            select(
                Voter,
                (1 - Voter.face_embedding.cosine_distance(embedding)).label("similarity"),
            )
            .where(Voter.face_embedding.isnot(None))
            .order_by(Voter.face_embedding.cosine_distance(embedding))
            .limit(limit)
        )
        rows = result.all()
        return [(row.Voter, row.similarity) for row in rows if row.similarity >= threshold]

    async def atomic_cast_vote(self, voter_id: str) -> tuple[bool, str]:
        """
        Atomically transition vote_status from NOT_VOTED → VOTED.
        Returns (success, message).
        ACID-compliant — uses SELECT FOR UPDATE to prevent race conditions.
        """
        result = await self.session.execute(
            select(Voter)
            .where(Voter.voter_id == voter_id)
            .with_for_update()
        )
        voter = result.scalar_one_or_none()

        if voter is None:
            return False, "VOTER_NOT_FOUND"

        if voter.vote_status == VoteStatus.VOTED:
            return False, "ALREADY_VOTED"

        if voter.vote_status == VoteStatus.BLOCKED:
            return False, "VOTER_BLOCKED"

        voter.vote_status = VoteStatus.VOTED
        voter.voted_at = datetime.utcnow()
        await self.session.flush()

        logger.info("Vote cast atomically", voter_id=voter_id)
        return True, "VOTED"

    async def create(self, data: dict) -> Voter:
        voter = Voter(**data)
        self.session.add(voter)
        await self.session.flush()
        return voter

    async def update_embedding(self, voter_id: str, embedding: list[float]) -> bool:
        result = await self.session.execute(
            update(Voter)
            .where(Voter.voter_id == voter_id)
            .values(face_embedding=embedding)
        )
        return result.rowcount > 0


# ─── Verification Log Repository ─────────────────────────────────────────────

class VerificationLogRepository:

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, data: dict) -> VerificationLog:
        log = VerificationLog(**data)
        self.session.add(log)
        await self.session.flush()
        return log

    async def get_by_session(self, session_id: str) -> list[VerificationLog]:
        result = await self.session.execute(
            select(VerificationLog)
            .where(VerificationLog.session_id == session_id)
            .order_by(VerificationLog.created_at.desc())
        )
        return list(result.scalars().all())

    async def get_station_stats(self, station_id: str) -> dict:
        from sqlalchemy import func
        result = await self.session.execute(
            select(
                VerificationLog.result,
                func.count(VerificationLog.id).label("count"),
                func.avg(VerificationLog.processing_ms).label("avg_ms"),
            )
            .where(VerificationLog.station_id == station_id)
            .group_by(VerificationLog.result)
        )
        rows = result.all()
        return {
            str(row.result): {"count": row.count, "avg_ms": float(row.avg_ms or 0)}
            for row in rows
        }

    async def get_recent(self, station_id: str, limit: int = 50) -> list[VerificationLog]:
        result = await self.session.execute(
            select(VerificationLog)
            .where(VerificationLog.station_id == station_id)
            .order_by(VerificationLog.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())


# ─── Operator Repository ─────────────────────────────────────────────────────

class OperatorRepository:

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_username(self, username: str) -> Optional[Operator]:
        result = await self.session.execute(
            select(Operator).where(Operator.username == username)
        )
        return result.scalar_one_or_none()

    async def get_by_id(self, operator_id: uuid.UUID) -> Optional[Operator]:
        result = await self.session.execute(
            select(Operator).where(Operator.id == operator_id)
        )
        return result.scalar_one_or_none()

    async def create(self, data: dict) -> Operator:
        operator = Operator(**data)
        self.session.add(operator)
        await self.session.flush()
        return operator
