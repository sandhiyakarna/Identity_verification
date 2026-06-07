"""
SQLAlchemy structural tables & collections for VeriVote-AI
"""
import uuid
from datetime import datetime, timezone
from sqlalchemy import (  # type: ignore
    Column, String, Boolean, DateTime, Float, Integer,
    Enum as SAEnum, Text, ForeignKey, UniqueConstraint, Index,
    UUID
)
from sqlalchemy.orm import relationship  # type: ignore
from pgvector.sqlalchemy import Vector  # type: ignore

from app.database.connection import Base
import enum


class VoteStatus(str, enum.Enum):
    NOT_VOTED = "NOT_VOTED"
    VOTED = "VOTED"
    BLOCKED = "BLOCKED"


class VerificationResult(str, enum.Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    SPOOF_DETECTED = "SPOOF_DETECTED"
    ALREADY_VOTED = "ALREADY_VOTED"


class UserRole(str, enum.Enum):
    OPERATOR = "OPERATOR"
    ADMIN = "ADMIN"
    SUPERVISOR = "SUPERVISOR"


class ElectionMode(str, enum.Enum):
    ELECTION = "ELECTION"
    KYC = "KYC"
    ACCESS = "ACCESS"


# ─── Voter Registry ──────────────────────────────────────────────────────────

class Voter(Base):
    __tablename__ = "voters"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    voter_id = Column(String(64), unique=True, nullable=False, index=True)
    name = Column(String(256), nullable=False)
    dob = Column(String(10), nullable=True)
    gender = Column(String(16), nullable=True)
    booth_id = Column(String(64), nullable=True, index=True)
    constituency = Column(String(256), nullable=True)
    vote_status = Column(SAEnum(VoteStatus), default=VoteStatus.NOT_VOTED, nullable=False)
    face_embedding = Column(Vector(512), nullable=True)
    id_document_type = Column(String(64), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    voted_at = Column(DateTime, nullable=True)

    verifications = relationship("VerificationLog", back_populates="voter")

    __table_args__ = (
        Index("idx_voters_face_embedding", "face_embedding", postgresql_using="ivfflat"),
    )


# ─── Verification Log ─────────────────────────────────────────────────────────

class VerificationLog(Base):
    __tablename__ = "verification_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    voter_id_fk = Column(UUID(as_uuid=True), ForeignKey("voters.id"), nullable=True)
    station_id = Column(String(64), nullable=False)
    operator_id = Column(UUID(as_uuid=True), ForeignKey("operators.id"), nullable=True)
    session_id = Column(String(128), nullable=False, index=True)

    # Liveness
    liveness_score = Column(Float, nullable=True)
    texture_score = Column(Float, nullable=True)
    depth_score = Column(Float, nullable=True)
    liveness_passed = Column(Boolean, nullable=True)

    # OCR
    ocr_name = Column(String(256), nullable=True)
    ocr_dob = Column(String(10), nullable=True)
    ocr_gender = Column(String(16), nullable=True)
    ocr_id_number = Column(String(64), nullable=True)
    ocr_confidence = Column(Float, nullable=True)
    document_type = Column(String(64), nullable=True)

    # Face match
    face_match_score = Column(Float, nullable=True)
    face_match_passed = Column(Boolean, nullable=True)
    live_embedding = Column(Vector(512), nullable=True)

    # Result
    result = Column(SAEnum(VerificationResult), default=VerificationResult.PENDING)
    mode = Column(SAEnum(ElectionMode), default=ElectionMode.ELECTION)
    error_message = Column(Text, nullable=True)
    processing_ms = Column(Integer, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)

    voter = relationship("Voter", back_populates="verifications")
    operator = relationship("Operator", back_populates="verification_logs")


# ─── Operators ───────────────────────────────────────────────────────────────

class Operator(Base):
    __tablename__ = "operators"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    username = Column(String(64), unique=True, nullable=False, index=True)
    email = Column(String(256), unique=True, nullable=False)
    hashed_password = Column(String(256), nullable=False)
    role = Column(SAEnum(UserRole), default=UserRole.OPERATOR)
    station_id = Column(String(64), nullable=True)
    is_active = Column(Boolean, default=True)
    last_login = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    verification_logs = relationship("VerificationLog", back_populates="operator")


# ─── Elections ───────────────────────────────────────────────────────────────

class Election(Base):
    __tablename__ = "elections"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(256), nullable=False)
    constituency = Column(String(256), nullable=False)
    polling_date = Column(DateTime, nullable=False)
    is_active = Column(Boolean, default=False)
    total_voters = Column(Integer, default=0)
    votes_cast = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
