"""Small bounded, thread-safe limiter for the single-process demo server."""
from collections import OrderedDict, deque
from threading import Lock
from time import monotonic

from fastapi import HTTPException, status


class RequestLimiter:
    def __init__(self, max_requests: int, window_seconds: int, max_keys: int = 4096):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._requests: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = Lock()

    def check(self, key: str) -> None:
        now = monotonic()
        with self._lock:
            attempts = self._requests.setdefault(key, deque())
            self._requests.move_to_end(key)
            while attempts and attempts[0] <= now - self.window_seconds:
                attempts.popleft()
            if len(attempts) >= self.max_requests:
                retry = max(1, int(self.window_seconds - (now - attempts[0])) + 1)
                raise HTTPException(
                    status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Quá nhiều yêu cầu. Vui lòng thử lại sau.",
                    headers={"Retry-After": str(retry)},
                )
            attempts.append(now)
            if len(self._requests) > self.max_keys:
                self._requests.popitem(last=False)
