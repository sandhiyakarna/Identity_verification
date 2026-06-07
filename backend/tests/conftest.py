"""
Fixed database fixture maps for VeriVote-AI test suite
"""
import asyncio
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import StaticPool
from httpx import AsyncClient, ASGITransport

from main import app
from app.database.connection import Base
from app.database.models import Voter, Operator, VoteStatus, UserRole
from app.core.auth import get_password_hash


# Use in-memory SQLite for tests
TEST_DB_URL = "sqlite+aiosqlite:///:memory:"

test_engine = create_async_engine(
    TEST_DB_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSession = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="function")
async def db_session():
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with TestSession() as session:
        yield session

    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture(scope="function")
async def client(db_session):
    async def override_get_pg():
        yield db_session

    from app.database.connection import get_pg_session
    app.dependency_overrides[get_pg_session] = override_get_pg
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def sample_voter(db_session) -> Voter:
    voter = Voter(
        voter_id="ABC1234567",
        name="Test Voter",
        dob="01/01/1990",
        gender="MALE",
        booth_id="BOOTH_001",
        constituency="Test Constituency",
        vote_status=VoteStatus.NOT_VOTED,
        id_document_type="VOTER_ID",
    )
    db_session.add(voter)
    await db_session.commit()
    return voter


@pytest_asyncio.fixture
async def voted_voter(db_session) -> Voter:
    voter = Voter(
        voter_id="XYZ9876543",
        name="Already Voted",
        dob="15/08/1985",
        gender="FEMALE",
        booth_id="BOOTH_001",
        constituency="Test Constituency",
        vote_status=VoteStatus.VOTED,
    )
    db_session.add(voter)
    await db_session.commit()
    return voter


@pytest_asyncio.fixture
async def admin_operator(db_session) -> Operator:
    operator = Operator(
        username="admin",
        email="admin@verivote.test",
        hashed_password=get_password_hash("Admin@123"),
        role=UserRole.ADMIN,
        station_id="STATION_001",
        is_active=True,
    )
    db_session.add(operator)
    await db_session.commit()
    return operator


@pytest_asyncio.fixture
async def auth_headers(client, admin_operator) -> dict:
    response = await client.post("/api/v1/auth/token", data={
        "username": "admin",
        "password": "Admin@123",
    })
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
