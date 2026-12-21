"""The job queue: a Postgres table (DESIGN.md D5). The worker side arrives in component 3b."""

from sqlalchemy.orm import Session

from shared.logs import request_id_var
from shared.models import Job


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
