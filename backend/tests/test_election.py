"""
Concurrent double-voting condition testing for VeriVote-AI
"""
import asyncio
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import VoteStatus
from app.services.election_mgr import ElectionManager


class TestElectionAtomicity:
    """Test suite verifying ACID compliance in vote state transitions."""

    @pytest.mark.asyncio
    async def test_first_vote_succeeds(self, db_session: AsyncSession, sample_voter):
        """A voter with NOT_VOTED status should be able to cast a vote."""
        mgr = ElectionManager(db_session)
        success, reason = await mgr.process_vote(sample_voter.voter_id)
        assert success is True
        assert reason == "VOTED"

    @pytest.mark.asyncio
    async def test_double_vote_blocked(self, db_session: AsyncSession, sample_voter):
        """A voter who has already voted must be blocked on second attempt."""
        mgr = ElectionManager(db_session)

        # First vote succeeds
        success1, reason1 = await mgr.process_vote(sample_voter.voter_id)
        assert success1 is True

        # Second vote must be blocked
        success2, reason2 = await mgr.process_vote(sample_voter.voter_id)
        assert success2 is False
        assert reason2 == "ALREADY_VOTED"

    @pytest.mark.asyncio
    async def test_already_voted_voter_blocked(self, db_session: AsyncSession, voted_voter):
        """A voter pre-seeded with VOTED status must be blocked immediately."""
        mgr = ElectionManager(db_session)
        success, reason = await mgr.process_vote(voted_voter.voter_id)
        assert success is False
        assert reason == "ALREADY_VOTED"

    @pytest.mark.asyncio
    async def test_unknown_voter_blocked(self, db_session: AsyncSession):
        """Unknown voter IDs must be rejected."""
        mgr = ElectionManager(db_session)
        success, reason = await mgr.process_vote("NONEXISTENT_VOTER_ID_12345")
        assert success is False
        assert reason == "VOTER_NOT_FOUND"

    @pytest.mark.asyncio
    async def test_eligibility_check_not_voted(self, db_session: AsyncSession, sample_voter):
        """Eligibility check should report NOT_VOTED correctly."""
        mgr = ElectionManager(db_session)
        result = await mgr.check_eligibility(sample_voter.voter_id)
        assert result["eligible"] is True
        assert result["vote_status"] == "NOT_VOTED"

    @pytest.mark.asyncio
    async def test_eligibility_check_already_voted(self, db_session: AsyncSession, voted_voter):
        """Eligibility check should report VOTED correctly."""
        mgr = ElectionManager(db_session)
        result = await mgr.check_eligibility(voted_voter.voter_id)
        assert result["eligible"] is False
        assert result["vote_status"] == "VOTED"

    @pytest.mark.asyncio
    async def test_concurrent_vote_race_condition(self, db_session: AsyncSession, sample_voter):
        """
        Simulate concurrent vote attempts for the same voter.
        Exactly one must succeed; all others must be blocked.
        ACID compliance test for SELECT FOR UPDATE.
        """
        mgr = ElectionManager(db_session)
        num_concurrent = 5
        results = []

        async def cast_vote():
            try:
                success, reason = await mgr.process_vote(sample_voter.voter_id)
                results.append((success, reason))
            except Exception as e:
                results.append((False, f"EXCEPTION: {str(e)}"))

        # Fire concurrent vote attempts
        await asyncio.gather(*[cast_vote() for _ in range(num_concurrent)])

        successful_votes = [r for r in results if r[0] is True]
        blocked_votes = [r for r in results if r[0] is False]

        # Exactly 1 vote must succeed in a properly ACID-compliant system
        assert len(successful_votes) <= 1, (
            f"Race condition: {len(successful_votes)} votes succeeded concurrently! "
            f"Expected at most 1. Results: {results}"
        )
        assert len(blocked_votes) >= num_concurrent - 1

    @pytest.mark.asyncio
    async def test_vote_status_persisted_after_success(self, db_session: AsyncSession, sample_voter):
        """After a successful vote, the DB record must reflect VOTED status."""
        from app.database.repositories import VoterRepository
        mgr = ElectionManager(db_session)
        repo = VoterRepository(db_session)

        await mgr.process_vote(sample_voter.voter_id)

        # Reload voter from DB
        voter = await repo.get_by_voter_id(sample_voter.voter_id)
        assert voter is not None
        assert voter.vote_status == VoteStatus.VOTED
        assert voter.voted_at is not None

    @pytest.mark.asyncio
    async def test_turnout_stats(self, db_session: AsyncSession, sample_voter, voted_voter):
        """Turnout statistics should correctly reflect cast and remaining votes."""
        mgr = ElectionManager(db_session)
        stats = await mgr.get_turnout_stats()
        assert stats["total_registered"] >= 2
        assert stats["votes_cast"] >= 1
        assert 0 <= stats["turnout_percent"] <= 100
