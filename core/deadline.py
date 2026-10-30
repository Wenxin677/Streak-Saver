"""A time budget for slow outside calls made while a person waits on a page.

gunicorn kills a request after 120 s. A page that calls Zernio or a chat
platform sets a budget; each outside call then waits at most what is left of
it, and loops stop starting new calls once it is spent. Work that runs with
nobody waiting (inbox_listen, a task worker) sets no budget and uses each
call's own timeout.
"""

import time
from contextlib import contextmanager
from contextvars import ContextVar

_deadline = ContextVar("deadline", default=None)


@contextmanager
def time_budget(seconds):
    """Let the calls inside take `seconds` in all. A budget inside another
    never outlasts the outer one."""
    end = time.monotonic() + seconds
    outer = _deadline.get()
    token = _deadline.set(end if outer is None else min(end, outer))
    try:
        yield
    finally:
        _deadline.reset(token)


def remaining(cap):
    """Seconds the next outside call may take: `cap`, or less when the budget
    runs out sooner; 0 once it is spent."""
    end = _deadline.get()
    if end is None:
        return cap
    return max(0.0, min(cap, end - time.monotonic()))


def spent():
    """True once the budget (if any) is used up."""
    return remaining(1) <= 0
