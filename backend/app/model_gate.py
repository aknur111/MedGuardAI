"""A limit on the requests that wait for the language model at the same time.

The model reads one note in 11 to 14 seconds on a laptop, and a waiting request keeps one
of the server's worker threads. Without a limit, a burst of notes takes all of them and
every other request stops, the safety check included (NFR-01). Here at most `running`
calls run and `waiting` more wait for their turn; the next one is refused at once, and
the doctor enters the findings by hand (FR-18), as when the model is switched off.

The gate belongs to one server process.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from threading import BoundedSemaphore, Lock

from app.config import get_settings
from app.extraction import Chat, ModelUnavailable


class ModelBusy(ModelUnavailable):
    """Too many notes are already waiting for the model."""


class ModelGate:
    def __init__(self, running: int, waiting: int, wait_seconds: float) -> None:
        self._capacity = running + waiting
        self._turn = BoundedSemaphore(running)
        self._wait_seconds = wait_seconds
        self._lock = Lock()
        self._inside = 0

    @contextmanager
    def slot(self) -> Iterator[None]:
        """Hold a place at the model; raises ModelBusy instead of waiting too long."""
        with self._lock:
            if self._inside >= self._capacity:
                raise ModelBusy("The language model is busy, too many notes are waiting")
            self._inside += 1
        try:
            if not self._turn.acquire(timeout=self._wait_seconds):
                raise ModelBusy("The language model is busy, the note waited too long")
            try:
                yield
            finally:
                self._turn.release()
        finally:
            with self._lock:
                self._inside -= 1

    def limited(self, chat: Chat) -> Chat:
        """The same model call, but only through a slot."""

        def call(system: str, prompt: str, schema: dict) -> str:
            with self.slot():
                return chat(system, prompt, schema)

        return call


@lru_cache
def get_gate() -> ModelGate:
    settings = get_settings()
    return ModelGate(settings.llm_running, settings.llm_waiting, settings.llm_wait_seconds)
