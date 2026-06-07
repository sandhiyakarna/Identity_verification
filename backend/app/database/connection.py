"""
PostgreSQL, MongoDB, & Local SQLite clients
"""
# pyrefly: ignore [missing-import]
import structlog  # type: ignore
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker  # type: ignore
from sqlalchemy.orm import DeclarativeBase  # type: ignore
from motor.motor_asyncio import AsyncIOMotorClient  # type: ignore
import aiosqlite  # type: ignore

from config import settings

logger = structlog.get_logger()

# ─── PostgreSQL (Primary) ────────────────────────────────────────────────────

pg_engine = create_async_engine(
    settings.database_url,
    echo=settings.debug,
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True,
)

AsyncPGSession = async_sessionmaker(
    pg_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


# ─── SQLite (Offline Local Cache) ────────────────────────────────────────────

sqlite_engine = create_async_engine(
    settings.sqlite_url,
    echo=settings.debug,
    connect_args={"check_same_thread": False},
)

AsyncSQLiteSession = async_sessionmaker(
    sqlite_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


# ─── MongoDB (Telemetry) ─────────────────────────────────────────────────────

_mongo_client: AsyncIOMotorClient | None = None


def get_mongo_client() -> AsyncIOMotorClient:
    global _mongo_client
    if _mongo_client is None:
        _mongo_client = AsyncIOMotorClient(settings.mongodb_url)
    return _mongo_client


def get_mongo_db():
    return get_mongo_client()[settings.mongodb_db]


# ─── Lifecycle ───────────────────────────────────────────────────────────────

async def init_db():
    """Initialize all database connections and create tables."""
    # PostgreSQL
    async with pg_engine.begin() as conn:
        from app.database.models import Base as PGBase
        # Enable pgvector extension
        await conn.execute(
            __import__("sqlalchemy", fromlist=["text"]).text("CREATE EXTENSION IF NOT EXISTS vector")
        )
        await conn.run_sync(PGBase.metadata.create_all)
    logger.info("PostgreSQL tables initialized")

    # SQLite (for offline fallback)
    async with sqlite_engine.begin() as conn:
        from app.database.models import Base as PGBase
        await conn.run_sync(PGBase.metadata.create_all)
    logger.info("SQLite local cache initialized")

    # Seed default admin operator in PostgreSQL
    from app.database.models import Operator, UserRole
    from app.core.auth import get_password_hash
    from sqlalchemy import select  # type: ignore
    from datetime import datetime

    try:
        async with AsyncPGSession() as session:
            async with session.begin():
                result = await session.execute(select(Operator).where(Operator.username == "admin"))
                admin = result.scalar_one_or_none()
                if not admin:
                    admin = Operator(
                        username="admin",
                        email="admin@verivote.test",
                        hashed_password=get_password_hash("Admin@123"),
                        role=UserRole.ADMIN,
                        station_id="STATION_001",
                        is_active=True,
                        created_at=datetime.utcnow(),
                    )
                    session.add(admin)
                    logger.info("Default admin operator seeded in PostgreSQL")
                else:
                    admin.hashed_password = get_password_hash("Admin@123")
                    admin.is_active = True
                    logger.info("Default admin operator password verified/updated in PostgreSQL")
    except Exception as e:
        import traceback
        logger.error("Failed to seed PostgreSQL admin operator", error=str(e), traceback=traceback.format_exc())

    # Seed default admin operator in SQLite
    try:
        async with AsyncSQLiteSession() as session:
            async with session.begin():
                result = await session.execute(select(Operator).where(Operator.username == "admin"))
                admin = result.scalar_one_or_none()
                if not admin:
                    admin = Operator(
                        username="admin",
                        email="admin@verivote.test",
                        hashed_password=get_password_hash("Admin@123"),
                        role=UserRole.ADMIN,
                        station_id="STATION_001",
                        is_active=True,
                        created_at=datetime.utcnow(),
                    )
                    session.add(admin)
                    logger.info("Default admin operator seeded in SQLite cache")
                else:
                    admin.hashed_password = get_password_hash("Admin@123")
                    admin.is_active = True
                    logger.info("Default admin operator password verified/updated in SQLite cache")
    except Exception as e:
        logger.error("Failed to seed SQLite admin operator", error=str(e))

    # MongoDB ping
    try:
        await get_mongo_client().admin.command("ping")
        logger.info("MongoDB connection established")
    except Exception as e:
        logger.warning("MongoDB unavailable — telemetry will be disabled", error=str(e))


async def close_db():
    """Close all database connections."""
    await pg_engine.dispose()
    await sqlite_engine.dispose()
    if _mongo_client:
        _mongo_client.close()
    logger.info("Database connections closed")


async def get_pg_session():
    async with AsyncPGSession() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def get_sqlite_session():
    async with AsyncSQLiteSession() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
