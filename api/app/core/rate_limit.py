"""Single-worker authentication throttling; bounded state, no trust in client XFF."""
import math
import threading
import time

from fastapi import HTTPException


class LoginLimiter:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.lock = threading.Lock()
        self.buckets = {}

    def check(self, ip: str, username: str) -> None:
        now = self.clock()
        with self.lock:
            self.buckets = {k: v for k, v in self.buckets.items() if v[0] > now}
            keys = [("ip:" + ip, 100), ("user:" + username, 10)]
            for key, limit in keys:
                expires, count = self.buckets.get(key, (now + 60, 0))
                if count >= limit or (key not in self.buckets and len(self.buckets) >= 10000):
                    raise HTTPException(429, "登录尝试过于频繁，请稍后重试",
                                        headers={"Retry-After": str(max(1, math.ceil(expires - now)))})
            for key, _ in keys:
                expires, count = self.buckets.get(key, (now + 60, 0))
                self.buckets[key] = (expires, count + 1)


login_limiter = LoginLimiter()
