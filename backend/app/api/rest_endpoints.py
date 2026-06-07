"""
Multi-ID processing & Election routes for VeriVote-AI REST API
"""
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
import structlog  # type: ignore
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status  # type: ignore
from fastapi.security import OAuth2PasswordRequestForm  # type: ignore
from pydantic import BaseModel, Field, EmailStr  # type: ignore
from sqlalchemy.ext.asyncio import AsyncSession  # type: ignore

from config import settings
from app.api.dependencies import get_db, get_station_id, rate_limiter
from app.core.auth import (
    authenticate_operator, create_access_token, get_current_active_operator,
    get_password_hash, require_admin,
)
from app.core.privacy import pii_scrubber
from app.database.models import (
    Operator, Voter, VoteStatus, VerificationResult, UserRole, ElectionMode,
)
from app.database.repositories import (
    VoterRepository, VerificationLogRepository, OperatorRepository,
)
from app.services.election_mgr import ElectionManager

logger = structlog.get_logger()
router = APIRouter()


# ─── Schemas ─────────────────────────────────────────────────────────────────

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    operator_id: str
    role: str
    station_id: Optional[str]


class VoterCreateRequest(BaseModel):
    voter_id: str = Field(..., min_length=4, max_length=64)
    name: str = Field(..., min_length=2, max_length=256)
    dob: Optional[str] = None
    gender: Optional[str] = None
    booth_id: Optional[str] = None
    constituency: Optional[str] = None
    id_document_type: Optional[str] = None


class VoterResponse(BaseModel):
    id: str
    voter_id: str
    name: str
    vote_status: str
    booth_id: Optional[str]
    constituency: Optional[str]
    created_at: datetime
    voted_at: Optional[datetime]


class VerificationStatsResponse(BaseModel):
    station_id: str
    stats: dict
    period: str


class ElectionSummaryResponse(BaseModel):
    total_voters: int
    votes_cast: int
    turnout_percent: float
    approved: int
    rejected: int
    spoof_detected: int
    already_voted: int
    avg_processing_ms: float


class OperatorCreateRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64)
    email: EmailStr
    password: str = Field(..., min_length=8)
    role: UserRole = UserRole.OPERATOR
    station_id: Optional[str] = None


# ─── Auth Routes ─────────────────────────────────────────────────────────────

@router.post("/auth/token", response_model=TokenResponse, tags=["Auth"])
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    session: AsyncSession = Depends(get_db),
):
    """Authenticate an operator and return a JWT access token."""
    operator = await authenticate_operator(form_data.username, form_data.password, session)
    if not operator:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(
        data={"sub": operator.username, "role": operator.role.value, "station": operator.station_id}
    )
    operator.last_login = datetime.utcnow()
    await session.commit()

    return TokenResponse(
        access_token=access_token,
        expires_in=settings.access_token_expire_minutes * 60,
        operator_id=str(operator.id),
        role=operator.role.value,
        station_id=operator.station_id,
    )


@router.post("/auth/operators", tags=["Auth"])
async def create_operator(
    request: OperatorCreateRequest,
    session: AsyncSession = Depends(get_db),
    _admin: Operator = Depends(require_admin),
):
    """Create a new operator account (Admin only)."""
    repo = OperatorRepository(session)
    existing = await repo.get_by_username(request.username)
    if existing:
        raise HTTPException(status_code=400, detail="Username already exists")

    operator = await repo.create({
        "username": request.username,
        "email": request.email,
        "hashed_password": get_password_hash(request.password),
        "role": request.role,
        "station_id": request.station_id,
    })
    await session.commit()
    return {"id": str(operator.id), "username": operator.username, "role": operator.role.value}


# ─── Voter Routes ─────────────────────────────────────────────────────────────

@router.post("/voters", tags=["Voters"])
async def register_voter(
    request: VoterCreateRequest,
    session: AsyncSession = Depends(get_db),
    current_operator: Operator = Depends(get_current_active_operator),
):
    """Register a voter in the election database."""
    repo = VoterRepository(session)
    existing = await repo.get_by_voter_id(request.voter_id)
    if existing:
        raise HTTPException(status_code=409, detail="Voter ID already registered")

    voter = await repo.create(request.model_dump())
    await session.commit()
    return {"id": str(voter.id), "voter_id": voter.voter_id, "status": "registered"}


@router.get("/voters/{voter_id}", response_model=VoterResponse, tags=["Voters"])
async def get_voter(
    voter_id: str,
    session: AsyncSession = Depends(get_db),
    current_operator: Operator = Depends(get_current_active_operator),
):
    """Retrieve voter details by voter ID."""
    repo = VoterRepository(session)
    voter = await repo.get_by_voter_id(voter_id)
    if not voter:
        raise HTTPException(status_code=404, detail="Voter not found")

    return VoterResponse(
        id=str(voter.id),
        voter_id=voter.voter_id,
        name=voter.name,
        vote_status=voter.vote_status.value,
        booth_id=voter.booth_id,
        constituency=voter.constituency,
        created_at=voter.created_at,
        voted_at=voter.voted_at,
    )


@router.post("/voters/{voter_id}/reset-vote", tags=["Voters"])
async def reset_voter_status(
    voter_id: str,
    session: AsyncSession = Depends(get_db),
    _admin: Operator = Depends(require_admin),
):
    """Reset a voter's vote status (Admin only — for testing/correction)."""
    repo = VoterRepository(session)
    voter = await repo.get_by_voter_id(voter_id)
    if not voter:
        raise HTTPException(status_code=404, detail="Voter not found")
    voter.vote_status = VoteStatus.NOT_VOTED
    voter.voted_at = None
    await session.commit()
    return {"voter_id": voter_id, "status": "reset"}


# ─── Verification & Election Routes ──────────────────────────────────────────

@router.post("/verify/document", tags=["Verification"])
async def verify_document_upload(
    file: UploadFile = File(...),
    doc_type: str = Form(default="auto"),
    session: AsyncSession = Depends(get_db),
    current_operator: Operator = Depends(get_current_active_operator),
    station_id: str = Depends(get_station_id),
    _: None = Depends(rate_limiter),
):
    """
    REST endpoint for single document OCR processing.
    Prefer the WebSocket endpoint for real-time verification.
    """
    from app.services.vision_prep import VisionPreprocessor
    from app.services.ocr_engine import OCREngine

    # Bounded chunk reader to prevent memory exhaustion DoS
    max_size = 10 * 1024 * 1024
    content_bytes = bytearray()
    while True:
        chunk = await file.read(65536)
        if not chunk:
            break
        content_bytes.extend(chunk)
        if len(content_bytes) > max_size:
            raise HTTPException(status_code=413, detail="File too large (max 10MB)")
    content = bytes(content_bytes)

    vision = VisionPreprocessor()
    ocr = OCREngine()

    image = vision.decode_frame(content)
    if image is None:
        raise HTTPException(status_code=400, detail="Could not decode image")

    enhanced = vision.enhance_document(image)
    result = ocr.extract_fields(enhanced, doc_type)

    return pii_scrubber.scrub_ocr_result(result)


@router.get("/election/summary", response_model=ElectionSummaryResponse, tags=["Election"])
async def get_election_summary(
    booth_id: Optional[str] = None,
    session: AsyncSession = Depends(get_db),
    current_operator: Operator = Depends(get_current_active_operator),
    station_id: str = Depends(get_station_id),
):
    """Get real-time election turnout and verification statistics."""
    log_repo = VerificationLogRepository(session)
    stats = await log_repo.get_station_stats(station_id)

    total = sum(v["count"] for v in stats.values())
    approved = stats.get("APPROVED", {}).get("count", 0)
    rejected = stats.get("REJECTED", {}).get("count", 0)
    spoof = stats.get("SPOOF_DETECTED", {}).get("count", 0)
    already_voted = stats.get("ALREADY_VOTED", {}).get("count", 0)
    avg_ms = stats.get("APPROVED", {}).get("avg_ms", 0)

    from sqlalchemy import select, func  # type: ignore
    from app.database.models import Voter
    voter_result = await session.execute(select(func.count(Voter.id)))
    total_voters = voter_result.scalar() or 0
    votes_cast_result = await session.execute(
        select(func.count(Voter.id)).where(Voter.vote_status == VoteStatus.VOTED)
    )
    votes_cast = votes_cast_result.scalar() or 0

    return ElectionSummaryResponse(
        total_voters=total_voters,
        votes_cast=votes_cast,
        turnout_percent=round((votes_cast / total_voters * 100) if total_voters else 0, 2),
        approved=approved,
        rejected=rejected,
        spoof_detected=spoof,
        already_voted=already_voted,
        avg_processing_ms=round(avg_ms, 1),
    )


@router.get("/verification/logs", tags=["Verification"])
async def get_verification_logs(
    limit: int = 50,
    session: AsyncSession = Depends(get_db),
    current_operator: Operator = Depends(get_current_active_operator),
    station_id: str = Depends(get_station_id),
):
    """Retrieve recent verification logs for this station (anonymized)."""
    log_repo = VerificationLogRepository(session)
    logs = await log_repo.get_recent(station_id, limit)
    return [pii_scrubber.anonymize_verification_log({
        "id": str(log.id),
        "station_id": log.station_id,
        "session_id": log.session_id,
        "result": log.result.value if log.result else None,
        "liveness_passed": log.liveness_passed,
        "face_match_passed": log.face_match_passed,
        "processing_ms": log.processing_ms,
        "created_at": log.created_at.isoformat() if log.created_at else None,
        "mode": log.mode.value if log.mode else None,
    }) for log in logs]


@router.get("/dashboard/telemetry", tags=["Dashboard"])
async def get_dashboard_telemetry(
    session: AsyncSession = Depends(get_db),
    current_operator: Operator = Depends(get_current_active_operator),
    station_id: str = Depends(get_station_id),
):
    """Real-time administrator telemetry for the dashboard."""
    log_repo = VerificationLogRepository(session)
    stats = await log_repo.get_station_stats(station_id)
    recent_logs = await log_repo.get_recent(station_id, 10)

    return {
        "station_id": station_id,
        "stats": stats,
        "recent_activity": [
            pii_scrubber.anonymize_verification_log({
                "id": str(log.id),
                "station_id": log.station_id,
                "session_id": log.session_id,
                "result": log.result.value if log.result else None,
                "liveness_passed": log.liveness_passed,
                "face_match_passed": log.face_match_passed,
                "processing_ms": log.processing_ms,
                "created_at": log.created_at.isoformat() if log.created_at else None,
                "mode": log.mode.value if log.mode else None,
            }) for log in recent_logs
        ],
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
