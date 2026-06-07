"""
RBAC enforcement & token validators for VeriVote-AI
"""
from datetime import datetime, timedelta, timezone
from typing import Optional
import structlog
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
import bcrypt
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from app.database.connection import get_pg_session
from app.database.models import Operator, UserRole
from app.database.repositories import OperatorRepository

logger = structlog.get_logger()

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token")


# ─── Password Utilities ──────────────────────────────────────────────────────

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain password against its hashed version using bcrypt."""
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            hashed_password.encode("utf-8")
        )
    except Exception as e:
        logger.error("Failed to verify password", error=str(e))
        return False


def get_password_hash(password: str) -> str:
    """Hash a password using bcrypt."""
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password.encode("utf-8"), salt)
    return hashed.decode("utf-8")


# ─── JWT Utilities ────────────────────────────────────────────────────────────

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    )
    to_encode.update({"exp": expire, "iat": datetime.now(timezone.utc)})
    return jwt.encode(to_encode, settings.secret_key, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
    except JWTError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from e


# ─── Current User Dependency ─────────────────────────────────────────────────

async def get_current_operator(
    token: str = Depends(oauth2_scheme),
    session: AsyncSession = Depends(get_pg_session),
) -> Operator:
    payload = decode_token(token)
    username: str = payload.get("sub")
    if username is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token payload")

    repo = OperatorRepository(session)
    operator = await repo.get_by_username(username)
    if operator is None or not operator.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Operator not found or inactive")
    return operator


async def get_current_active_operator(
    current_operator: Operator = Depends(get_current_operator),
) -> Operator:
    if not current_operator.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Inactive operator account")
    return current_operator


# ─── Role-Based Access Control ────────────────────────────────────────────────

def require_role(*roles: UserRole):
    async def role_checker(current_operator: Operator = Depends(get_current_active_operator)):
        if current_operator.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Required roles: {[r.value for r in roles]}",
            )
        return current_operator
    return role_checker


require_admin = require_role(UserRole.ADMIN, UserRole.SUPERVISOR)
require_supervisor = require_role(UserRole.SUPERVISOR)
require_operator_or_above = require_role(UserRole.OPERATOR, UserRole.ADMIN, UserRole.SUPERVISOR)


# ─── Authenticate Operator ───────────────────────────────────────────────────

async def authenticate_operator(
    username: str, password: str, session: AsyncSession
) -> Optional[Operator]:
    repo = OperatorRepository(session)
    operator = await repo.get_by_username(username)
    if operator is None:
        return None
    if not verify_password(password, operator.hashed_password):
        logger.warning("Failed login attempt", username=username)
        return None
    return operator
