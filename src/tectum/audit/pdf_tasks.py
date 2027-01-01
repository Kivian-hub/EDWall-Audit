"""Bound the number of simultaneous PDF checks and retain only small receipts."""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import logging
import secrets
from threading import Lock
from time import monotonic


class ReviewTasks:
    def __init__(self, capacity=2):
        self._lock = Lock()
        self._capacity = capacity
        self._pool = ThreadPoolExecutor(max_workers=capacity, thread_name_prefix="pdf-review")
        self._writing = set()
        self._pending = {}
        self._results = OrderedDict()

    def close(self):
        self._pool.shutdown(wait=True)

    def _claim(self, key):
        if key in self._writing:
            raise ValueError("STALE_PDF_REVIEW")
        self._writing.add(key)

    @contextmanager
    def writing(self, key):
        with self._lock:
            self._claim(key)
        try:
            yield
        finally:
            with self._lock:
                self._writing.remove(key)

    def start(self, key, view, save):
        ticket = secrets.token_hex(16)
        with self._lock:
            if len(self._pending) >= self._capacity:
                raise ValueError("WORKER_ACTIVE")
            self._claim(key)
            self._pending[ticket] = (key, view)
            try:
                self._pool.submit(self._finish, ticket, save)
            except RuntimeError:
                self._writing.remove(key)
                del self._pending[ticket]
                raise
        return {"ticket": ticket}

    def _finish(self, ticket, save):
        try:
            receipt = save()
        except ValueError as exc:
            code = "STALE_PDF_REVIEW" if str(exc).startswith("STALE_") else "INVALID_PDF_REVIEW"
            receipt = {"error": code}
        except Exception:
            logging.getLogger(__name__).warning("PDF review could not be completed")
            receipt = {"error": "REQUEST_FAILED"}
        with self._lock:
            owner = self._pending.pop(ticket)
            self._writing.remove(owner[0])
            self._results[ticket] = (owner, monotonic(), receipt)
            while len(self._results) > 256:
                self._results.popitem(last=False)

    def status(self, key, view, ticket):
        owner = (key, view)
        with self._lock:
            if self._pending.get(ticket) == owner:
                return {"ticket": ticket}
            item = self._results.get(ticket)
            if not item or item[0] != owner or monotonic() - item[1] > 600:
                return None
            return item[2]
