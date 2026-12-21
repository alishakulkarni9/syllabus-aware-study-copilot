"""The job queue: a Postgres table (DESIGN.md D5).

Lifecycle:  queued ──claim──► running ──► done
                ▲                 │
                └── retry later ◄─┤ (temporary error, attempts left)
                                  └──► dead  (permanent error, or out of attempts:
                                              the "dead-letter queue")
"""

import random
from datetime import timedelta

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session

from shared.logs import request_id_var
from shared.models import Job


class PermanentJobError(Exception):
    """Retrying can't help (e.g. a corrupt or password-protected PDF).

    The message is shown to the student, so keep it friendly and free of internals.
    """


def enqueue(session: Session, job_type: str, payload: dict) -> Job:
    """Add a job to the caller's transaction. Deliberately does NOT commit.

    WHY: the caller commits the job together with whatever it relates to (e.g. the
    new document). Both are saved or neither is, so there's never a document without
    a job, or a job pointing at a document that doesn't exist.
    """
    # Carry the request ID into the job, so the worker's logs can be traced
    # back to the request that created it.
    job = Job(type=job_type, payload={**payload, "request_id": request_id_var.get()})
    session.add(job)
    return job


def claim_next_job(session: Session, job_types: list[str], lease_seconds: int = 300) -> Job | None:
    """Atomically take the oldest runnable job, or return None if there isn't one.

    FOR UPDATE SKIP LOCKED is what makes this safe with several workers: each one
    locks the row it picks, and the others SKIP locked rows instead of waiting,
    so no two workers ever take the same job.

    A job is runnable if it's queued and due, OR it's "running" but its lease has
    expired, which means the worker handling it died. That's how crashed jobs get
    picked up again without a separate clean-up process.
    """
    now = func.now()
    next_job_id = (
        select(Job.id)
        .where(
            Job.type.in_(job_types),
            or_(
                and_(Job.status == "queued", Job.run_after <= now),
                and_(Job.status == "running", Job.locked_until < now),
            ),
        )
        .order_by(Job.run_after)
        .limit(1)
        .with_for_update(skip_locked=True)
        .scalar_subquery()
    )
    job = session.scalars(
        update(Job)
        .where(Job.id == next_job_id)
        .values(
            status="running",
            attempts=Job.attempts + 1,
            locked_until=now + timedelta(seconds=lease_seconds),
        )
        .returning(Job)
        # populate_existing: if this session already holds this job in memory,
        # overwrite it with the values just returned by the database.
        .execution_options(synchronize_session=False, populate_existing=True)
    ).one_or_none()
    session.commit()  # make the claim visible to other workers right away
    return job


def complete_job(session: Session, job_id: int) -> None:
    session.execute(
        update(Job)
        .where(Job.id == job_id)
        .values(status="done", locked_until=None, last_error=None)
    )
    session.commit()


def fail_job(session: Session, job_id: int, error_message: str, permanent: bool) -> str:
    """Record a failure and either schedule a retry or give up. Returns the new status."""
    job = session.get_one(Job, job_id)
    if permanent or job.attempts >= job.max_attempts:
        job.status = "dead"
    else:
        job.status = "queued"
        job.run_after = func.now() + timedelta(seconds=retry_delay_seconds(job.attempts))
    job.locked_until = None
    job.last_error = error_message[:2000]
    session.commit()
    return job.status


def retry_delay_seconds(attempt: int, base: float = 10, cap: float = 600) -> float:
    """Exponential backoff with "full jitter".

    The ceiling doubles with each attempt (10 s, 20 s, 40 s… up to 10 min), and the
    actual delay is random between 0 and that ceiling. WHY random: if many jobs fail
    together (say the database blipped), fixed delays would make them all retry at
    the same moment and cause the same overload again. Jitter spreads them out.
    """
    return random.uniform(0, min(cap, base * 2**attempt))
