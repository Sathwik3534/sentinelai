import time
from collections import defaultdict, deque
from threading import Lock


class SlidingWindowLimiter:
    """In-memory sliding window. Fine for a single-process MVP; swap for Redis when scaling out."""

    def __init__(self, max_hits: int, window_seconds: int):
        self.max_hits = max_hits
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def hit(self, key: str) -> int:
        """Counts an attempt and returns 0, or returns the seconds to wait if the limit is reached.

        Checking and counting happen under one lock. As two steps, parallel requests all pass the check first.
        """
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > self.window:
                q.popleft()
            if len(q) >= self.max_hits:
                return int(self.window - (now - q[0])) + 1
            q.append(now)
            return 0

    def undo(self, key: str) -> None:
        with self._lock:
            if self._hits[key]:
                self._hits[key].pop()

    def reset(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)
