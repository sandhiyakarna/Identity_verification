"""
Atomic voter state tracking controller for VeriVote-AI
Handles idempotent vote state transitions with ACID guarantees
"""
import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.repositories import VoterRepository, VerificationLogRepository
from app.database.models import VerificationResult, ElectionMode
from config import settings

logger = structlog.get_logger()


class ElectionManager:
    """
    Manages election-mode verification logic including:
    - Atomic vote state transitions (NOT_VOTED → VOTED)
    - Duplicate vote detection
    - Voter eligibility checks
    - Verification audit logging
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.voter_repo = VoterRepository(session)
        self.log_repo = VerificationLogRepository(session)

    async def process_vote(
        self, voter_id: str
    ) -> tuple[bool, str]:
        """
        Atomically process a vote cast attempt.

        Returns:
            (success, reason)
            - (True, "VOTED") on success
            - (False, "ALREADY_VOTED") if duplicate
            - (False, "VOTER_NOT_FOUND") if not registered
            - (False, "VOTER_BLOCKED") if blocked
        """
        try:
            success, reason = await self.voter_repo.atomic_cast_vote(voter_id)
            if success:
                await self.session.commit()
                logger.info("Vote successfully cast", voter_id=voter_id[:4] + "****")
            else:
                logger.warning("Vote blocked", reason=reason)
            return success, reason
        except Exception as e:
            await self.session.rollback()
            logger.error("Vote processing error", error=str(e))
            return False, "SYSTEM_ERROR"

    async def check_eligibility(self, voter_id: str) -> dict:
        """
        Check voter eligibility without casting a vote.
        Returns eligibility status and voter metadata.
        """
        voter = await self.voter_repo.get_by_voter_id(voter_id)
        if voter is None:
            return {"eligible": False, "reason": "VOTER_NOT_FOUND", "vote_status": None}

        return {
            "eligible": voter.vote_status.value == "NOT_VOTED",
            "reason": voter.vote_status.value,
            "vote_status": voter.vote_status.value,
            "booth_id": voter.booth_id,
            "constituency": voter.constituency,
        }

    async def log_verification(
        self,
        station_id: str,
        session_id: str,
        result: VerificationResult,
        liveness_score: float = 0.0,
        texture_score: float = 0.0,
        depth_score: float = 0.0,
        face_match_score: float = 0.0,
        processing_ms: int = 0,
        mode: ElectionMode = ElectionMode.ELECTION,
        ocr_data: dict | None = None,
        operator_id=None,
        voter_id_fk=None,
    ) -> None:
        """Persist a verification audit log entry."""
        log_data = {
            "station_id": station_id,
            "session_id": session_id,
            "result": result,
            "liveness_score": liveness_score,
            "texture_score": texture_score,
            "depth_score": depth_score,
            "liveness_passed": liveness_score >= settings.liveness_threshold,
            "face_match_score": face_match_score,
            "face_match_passed": face_match_score >= settings.face_match_threshold,
            "processing_ms": processing_ms,
            "mode": mode,
            "operator_id": operator_id,
            "voter_id_fk": voter_id_fk,
        }
        if ocr_data:
            log_data.update({
                "ocr_name": ocr_data.get("fields", {}).get("name"),
                "ocr_dob": ocr_data.get("fields", {}).get("dob"),
                "ocr_gender": ocr_data.get("fields", {}).get("gender"),
                "ocr_id_number": ocr_data.get("fields", {}).get("id_number"),
                "ocr_confidence": ocr_data.get("confidence"),
                "document_type": ocr_data.get("document_type"),
            })

        try:
            await self.log_repo.create(log_data)
            await self.session.commit()
        except Exception as e:
            logger.error("Failed to persist verification log", error=str(e))
            await self.session.rollback()

    async def get_turnout_stats(self, booth_id: str | None = None) -> dict:
        """Get live turnout statistics for the dashboard."""
        from sqlalchemy import select, func
        from app.database.models import Voter, VoteStatus

        query = select(
            func.count(Voter.id).label("total"),
            func.sum(
                func.cast(Voter.vote_status == VoteStatus.VOTED, __import__("sqlalchemy").Integer)
            ).label("voted"),
        )
        if booth_id:
            query = query.where(Voter.booth_id == booth_id)

        result = await self.session.execute(query)
        row = result.one()
        total = row.total or 0
        voted = row.voted or 0
        return {
            "total_registered": total,
            "votes_cast": voted,
            "remaining": total - voted,
            "turnout_percent": round((voted / total * 100) if total else 0, 2),
        }
