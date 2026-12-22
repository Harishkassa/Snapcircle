from collections import Counter

from fastapi.concurrency import run_in_threadpool
from limits import parse
from starlette.requests import HTTPConnection

from src.utils import *

from src.core import settings


def get_client_ip(request: HTTPConnection) -> str:
    """IP address of the actual connection.

    X-Forwarded-For is ignored on purpose: any client can write anything in it and get a fresh limit
    each time. When a reverse proxy is added, let uvicorn read the header from that proxy only
    (--proxy-headers --forwarded-allow-ips=<proxy ip>); this function then needs no change.

    Works for WebSockets too. The parameter must be called `request`: slowapi looks for that name.
    """
    return request.client.host if request.client else "unknown"


limiter = Limiter(
    key_func=get_client_ip,
    storage_uri=f"redis://:{settings.REDIS_PASSWORD}@{settings.REDIS_HOST}:{settings.REDIS_PORT}"
)


class WebSocketLimiter:
    """Limits for WebSockets, which slowapi does not cover: new connections per minute and open ones per IP."""

    def __init__(self, name: str, rate: str, max_open: int):
        self.name = name
        self.rate = parse(rate)
        self.max_open = max_open
        self.open = Counter()   # per process, like the sockets themselves

    async def acquire(self, ip: str) -> bool:
        """Takes a slot for this IP. Every True must be followed by one release()."""
        if not limiter.enabled:
            return True
        if self.open[ip] >= self.max_open:
            return False
        self.open[ip] += 1   # counted before the await, so parallel connections can't slip past the check
        allowed = False
        try:
            allowed = await run_in_threadpool(limiter.limiter.hit, self.rate, self.name, ip)
        finally:
            if not allowed:
                self.release(ip)
        return allowed

    def release(self, ip: str) -> None:
        if self.open[ip] <= 1:
            self.open.pop(ip, None)
        else:
            self.open[ip] -= 1
