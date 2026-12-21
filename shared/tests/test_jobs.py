import uuid
from datetime import timedelta

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, sessionmaker

from shared.jobs import claim_next_job, complete_job, enqueue, fail_job, retry_delay_seconds
from shared.models import Job


@pytest.mark.parametrize("attempt", [1, 2, 3, 10])
def test_retry_delay_is_jittered_and_capped(attempt: int):
    ceiling = min(600, 10 * 2**attempt)
    delays = [retry_delay_seconds(attempt) for _ in range(50)]
    assert all(0 <= delay <= ceiling for delay in delays)
    assert len(set(delays)) > 1  # random, so failing jobs don't all retry together


# ---------- Integration tests (need Docker's Postgres) ----------
# Each test uses its own unique job type, so leftover jobs never interfere.


def _new_job(session_factory: sessionmaker[Session]) -> str:
    job_type = f"test-{uuid.uuid4()}"
    with session_factory() as session:
        enqueue(session, job_type, {"n": 1})
        session.commit()
    return job_type


def test_claim_then_complete(session_factory: sessionmaker[Session]):
    job_type = _new_job(session_factory)

    with session_factory() as session:
        job = claim_next_job(session, [job_type])
        assert job is not None
        assert (job.status, job.attempts) == ("running", 1)
        # Already claimed, so nobody else can take it.
        assert claim_next_job(session, [job_type]) is None
        complete_job(session, job.id)
        assert _status(session, job.id) == "done"


def _status(session: Session, job_id: int) -> str:
    # Read from the database, not SQLAlchemy's in-memory copy of the row.
    return session.scalars(select(Job.status).where(Job.id == job_id)).one()


def test_failure_is_retried_later_then_dead(session_factory: sessionmaker[Session]):
    job_type = _new_job(session_factory)

    with session_factory() as session:
        job = claim_next_job(session, [job_type])
        assert fail_job(session, job.id, "boom", permanent=False) == "queued"
        retry_is_later = session.scalars(
            select(Job.run_after >= func.now()).where(Job.id == job.id)
        ).one()
        assert retry_is_later  # backoff: the retry is scheduled, not immediate

        # Pretend the retries are due, and fail every attempt.
        for _ in range(2):
            session.execute(update(Job).where(Job.id == job.id).values(run_after=func.now()))
            session.commit()
            job = claim_next_job(session, [job_type])
            status = fail_job(session, job.id, "boom", permanent=False)
        assert status == "dead"  # 3 attempts used: into the dead-letter state


def test_permanent_failure_dies_immediately(session_factory: sessionmaker[Session]):
    job_type = _new_job(session_factory)
    with session_factory() as session:
        job = claim_next_job(session, [job_type])
        assert fail_job(session, job.id, "corrupt PDF", permanent=True) == "dead"


def test_expired_lease_is_reclaimed(session_factory: sessionmaker[Session]):
    # Simulates a worker that crashed mid-job: its lease runs out.
    job_type = _new_job(session_factory)
    with session_factory() as session:
        job = claim_next_job(session, [job_type], lease_seconds=300)
        expired = func.now() - timedelta(minutes=1)
        session.execute(update(Job).where(Job.id == job.id).values(locked_until=expired))
        session.commit()

        reclaimed = claim_next_job(session, [job_type])
        assert reclaimed is not None
        assert (reclaimed.id, reclaimed.attempts) == (job.id, 2)
