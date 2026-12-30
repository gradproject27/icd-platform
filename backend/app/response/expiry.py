"""The expiry worker (FR-27, AS-10; decision D5): a loop thread inside the worker process.

It runs next to C1's job loop, not inside it, so a long ingest job never delays an expiry. Each
pass closes every due window exactly once; a second pass, a restart or a second worker only finds
windows that are already closed (expiry_duplicate_ignored is written for a lost race). Each pass
also ends the simulated IP blocks whose planned end has passed, each exactly once (P2).
"""

import logging
import math
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, text

from app.response.clock import Clock, DatabaseClock
from app.response.containment import ContainmentConfig
from app.response.engine import ResponseEngine
from app.soc.risks import end_acceptances

log = logging.getLogger("icd.response.expiry")

POLL_SECONDS = 0.5
REGISTER_SECONDS = 60  # an acceptance ends on a day, not on a second


@contextmanager
def only_one(engine: Engine) -> Iterator[bool]:
    """True for one worker at a time. Every worker runs the loop, so an expiry survives the loss of
    one; the lock belongs to the database connection and ends with it."""
    with engine.connect() as connection:
        got = connection.scalar(text("SELECT pg_try_advisory_lock(hashtext('icd.expiry'))"))
        try:
            yield bool(got)
        finally:
            if got:
                connection.execute(text("SELECT pg_advisory_unlock(hashtext('icd.expiry'))"))
            connection.rollback()


def _one_pass(response: ResponseEngine) -> None:
    for outcome in response.expire_due():
        log.info("window %s: %s", outcome.window_id, outcome.result.value)
    for action_id in response.run_pending_actions():
        log.warning("approved action %s was not simulated yet; simulated now", action_id)
    for containment_id in response.revert_due():  # P2: timed simulated IP blocks
        log.info("simulated block %s ended on schedule (SIMULATED)", containment_id)


def run_expiry_loop(
    engine: Engine,
    stop: threading.Event,
    clock: Clock | None = None,
    poll: float = POLL_SECONDS,
    containment: ContainmentConfig | None = None,
) -> None:
    clock = clock or DatabaseClock(engine)
    response = ResponseEngine(engine, clock, containment=containment)
    looked = -math.inf
    log.info("response expiry loop started")
    while not stop.is_set():
        try:
            with only_one(engine) as mine:
                if mine:
                    _one_pass(response)
                    if time.monotonic() - looked >= REGISTER_SECONDS:
                        looked = time.monotonic()
                        for risk_id in end_acceptances(engine, clock.now()):
                            log.info("the acceptance of risk R-%s ended", risk_id)
        except Exception:  # database down: keep the loop alive and try again
            log.exception("response expiry loop error")
        stop.wait(poll)


def start_expiry_thread(engine: Engine, stop: threading.Event) -> threading.Thread:
    thread = threading.Thread(
        target=run_expiry_loop, args=(engine, stop), name="response-expiry", daemon=True
    )
    thread.start()
    return thread
