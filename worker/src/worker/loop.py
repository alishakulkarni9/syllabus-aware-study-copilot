"""The worker loop: claim a job → run it → mark it done, or record the failure.

Each step uses its OWN short database session. WHY: a job can run for a minute;
keeping one transaction open that long would hold locks and connections, and a
failure halfway through would roll back the bookkeeping too.
"""

import logging
import threading
import time

from sqlalchemy.orm import Session, sessionmaker

from shared.jobs import PermanentJobError, claim_next_job, complete_job, fail_job
from shared.logs import request_id_var
from worker.handlers import Handler

logger = logging.getLogger(__name__)

GENERIC_FAILURE = "processing failed after several attempts; please upload the file again"


def run_once(session_factory: sessionmaker[Session], handlers: dict[str, Handler]) -> bool:
    """Process at most one job. Returns False if there was nothing to do."""
    with session_factory() as session:
        job = claim_next_job(session, list(handlers))
    if job is None:
        return False

    # Every log line for this job carries the ID of the request that created it.
    token = request_id_var.set(job.payload.get("request_id") or f"job-{job.id}")
    handler = handlers[job.type]
    started = time.perf_counter()
    log_fields = {"job_id": job.id, "job_type": job.type, "attempt": job.attempts}
    try:
        if job.attempts > job.max_attempts:
            # A job whose lease expired too many times keeps killing its worker
            # (a "poison" job): stop retrying it.
            raise PermanentJobError(GENERIC_FAILURE)
        with session_factory() as session:
            handler.run(session, job.payload)
        with session_factory() as session:
            complete_job(session, job.id)
        duration_ms = round((time.perf_counter() - started) * 1000)
        logger.info("job_done", extra={**log_fields, "duration_ms": duration_ms})
    except Exception as error:
        permanent = isinstance(error, PermanentJobError)
        logger.warning("job_failed", extra={**log_fields, "permanent": permanent}, exc_info=True)
        with session_factory() as session:
            status = fail_job(session, job.id, repr(error), permanent=permanent)
        if status == "dead":
            # Only our own PermanentJobError messages are shown to students;
            # anything unexpected gets a generic message (internals stay in the logs).
            message = str(error) if permanent else GENERIC_FAILURE
            with session_factory() as session:
                handler.give_up(session, job.payload, message)
            logger.error("job_dead", extra=log_fields)
    finally:
        request_id_var.reset(token)
    return True


def run_forever(
    session_factory: sessionmaker[Session],
    handlers: dict[str, Handler],
    poll_seconds: float,
    stop: threading.Event | None = None,
) -> None:
    """Keep processing jobs; when the queue is empty, wait `poll_seconds` and look again."""
    stop = stop or threading.Event()
    while not stop.is_set():
        try:
            worked = run_once(session_factory, handlers)
        except Exception:
            # e.g. the database is down while claiming. Don't crash: wait and retry.
            logger.exception("worker_loop_error")
            worked = False
        if not worked:
            stop.wait(poll_seconds)
