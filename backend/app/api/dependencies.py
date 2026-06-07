"""
Auth, rate-limiters, DB sessions inject for VeriVote-AI
"""
import time
import structlog
from collections import defaultdict
from fastapi import Request, HTTPException, status, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from app.database.connection import get_pg_session, get_sqlite_session
from app.core.auth import get_current_active_operator, oauth2_scheme

logger = structlog.get_logger()

# Simple in-memory rate limiter fallback
_rate_limit_store: dict[str, list[float]] = defaultdict(list)
_redis_client = None

def get_redis_client():
    global _redis_client
    if _redis_client is None:
        try:
            import redis.asyncio as aioredis
            _redis_client = aioredis.from_url(settings.redis_url, socket_timeout=2.0)
        except Exception as e:
            logger.warning("Failed to initialize Redis client for rate limiter, fallback active", error=str(e))
    return _redis_client


async def rate_limiter(request: Request):
    """
    Sliding window rate limiter using Redis (distributed) with self-cleaning in-memory fallback.
    Limits: settings.rate_limit_requests per settings.rate_limit_window seconds.
    """
    client_ip = request.client.host if request.client else "unknown"
    now = time.time()
    window = settings.rate_limit_window
    limit = settings.rate_limit_requests

    redis_client = get_redis_client()
    if redis_client:
        try:
            key = f"rate_limit:{client_ip}"
            pipe = redis_client.pipeline()
            await pipe.zremrangebyscore(key, 0, now - window)
            await pipe.zadd(key, {str(now): now})
            await pipe.zcard(key)
            await pipe.expire(key, window)
            _, _, count, _ = await pipe.execute()

            if count > limit:
                logger.warning("Rate limit exceeded (Redis)", ip=client_ip, limit=limit, window=window)
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Rate limit exceeded: {limit} requests per {window}s",
                    headers={"Retry-After": str(window)},
                )
            return
        except HTTPException:
            raise
        except Exception as e:
            logger.warning("Redis rate limiter failed, using in-memory fallback", error=str(e))

    # Self-cleaning in-memory fallback to prevent memory leaks
    if len(_rate_limit_store) > 1000 or (int(now) % 100 == 0):
        expired_ips = []
        for ip, ts_list in list(_rate_limit_store.items()):
            _rate_limit_store[ip] = [t for t in ts_list if now - t < window]
            if not _rate_limit_store[ip]:
                expired_ips.append(ip)
        for ip in expired_ips:
            _rate_limit_store.pop(ip, None)

    _rate_limit_store[client_ip] = [
        t for t in _rate_limit_store[client_ip] if now - t < window
    ]

    if len(_rate_limit_store[client_ip]) >= limit:
        logger.warning("Rate limit exceeded (in-memory)", ip=client_ip, limit=limit, window=window)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded: {limit} requests per {window}s",
            headers={"Retry-After": str(window)},
        )

    _rate_limit_store[client_ip].append(now)


async def get_db(session: AsyncSession = Depends(get_pg_session)):
    """Primary PostgreSQL session dependency."""
    return session


async def get_local_db(session: AsyncSession = Depends(get_sqlite_session)):
    """Local SQLite session dependency (offline fallback)."""
    return session


async def get_station_id(request: Request) -> str:
    """Extract station ID from request headers."""
    station_id = request.headers.get("X-Station-ID", "UNKNOWN")
    return station_id


async def get_session_id(request: Request) -> str:
    """Extract or generate session ID from request headers."""
    session_id = request.headers.get("X-Session-ID", "")
    if not session_id:
        import uuid
        session_id = str(uuid.uuid4())
    return session_id
