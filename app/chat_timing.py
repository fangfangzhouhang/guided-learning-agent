"""Request-local durations only. Never log questions, credentials or learner IDs."""
from contextlib import contextmanager
from contextvars import ContextVar
from time import perf_counter

_current = ContextVar("chat_durations", default=None)


@contextmanager
def measure(stage):
    values = _current.get()
    start = perf_counter()
    try:
        yield
    finally:
        if values is not None:
            values[stage] = (perf_counter() - start) * 1000


@contextmanager
def capture():
    values = {}
    token = _current.set(values)
    try:
        with measure("total"):
            yield values
    finally:
        _current.reset(token)
