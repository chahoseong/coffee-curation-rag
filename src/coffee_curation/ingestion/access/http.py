"""Explicit, read-only collection access and per-host request budget."""

import random
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlsplit

import httpx2
from filelock import FileLock

from ..models import Attempt, Payload, now
from ..repository import atomic, safe

MIN_INTERVAL = 2.0


class AccessError(Exception):
    def __init__(self, code: str, attempts: list[Attempt] | None = None):
        super().__init__(code)
        self.code = code
        self.attempts = attempts or []


def retry_delay(value: str | None) -> float:
    if not value:
        return 0
    try:
        if value.isdigit():
            return float(value)
        return max(0, (parsedate_to_datetime(value) - now()).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return 0


class HostBudget:
    def __init__(self, root: Path, *, sleep: Callable[[float], None] = time.sleep):
        self.root = root
        self.sleep = sleep
        self.stopped: set[str] = set()

    @contextmanager
    def slot(self, host: str, interval: float) -> Iterator[None]:
        if host in self.stopped:
            raise AccessError("host-stopped")
        path = safe(self.root, "locks", host + ".time")
        path.parent.mkdir(parents=True, exist_ok=True)
        with FileLock(safe(self.root, "locks", host + ".lock"), timeout=65):
            previous = float(path.read_text()) if path.exists() else 0
            wait = previous - time.time()
            if wait > max(60, interval):
                raise AccessError("host-cooldown")
            if wait > 0:
                self.sleep(wait)
            atomic(path, str(time.time() + interval).encode())
            yield


class Access:
    def __init__(
        self,
        client: httpx2.Client,
        budget: HostBudget,
        allowed: Callable[[str], bool],
    ):
        self.client = client
        self.budget = budget
        self.allowed = allowed

    def check(self, url: str) -> str:
        u = urlsplit(url)
        if (
            not self.allowed(url)
            or u.scheme != "https"
            or not u.hostname
            or u.netloc != u.hostname
        ):
            raise AccessError("disallowed-address")
        return u.hostname

    @contextmanager
    def slot(self, url: str) -> Iterator[None]:
        host = self.check(url)
        with self.budget.slot(host, MIN_INTERVAL):
            yield

    def get(self, url: str) -> Payload:
        host = self.check(url)
        attempts: list[Attempt] = []
        for n in range(1, 4):
            with self.slot(url):
                started = now()
                delay = 0.0
                try:
                    self.client.cookies.clear()
                    with self.client.stream(
                        "GET", url, follow_redirects=False
                    ) as response:
                        status = response.status_code
                        result = str(status)
                        if status == 200:
                            body = bytearray()
                            for chunk in response.iter_bytes():
                                if len(body) + len(chunk) > 16 * 1024 * 1024:
                                    raise AccessError("response-too-large", attempts)
                                body.extend(chunk)
                            attempts.append(Attempt(n=n, at=started, result=result))
                            return Payload(
                                bytes(body),
                                response.headers.get("content-type", ""),
                                {
                                    "method": "GET",
                                    "url": url,
                                    "final_url": str(response.url),
                                    "status": status,
                                    "etag": response.headers.get("etag"),
                                },
                                attempts,
                            )
                        delay = retry_delay(response.headers.get("retry-after"))
                except httpx2.TransportError:
                    status = 0
                    result = "network-error"
                retry = status in (0, 408, 429) or 500 <= status < 600
                if status in (401, 403) or (status == 429 and n > 1) or delay > 60:
                    self.budget.stopped.add(host)
                    retry = False
                wait = (
                    max(delay, 2**n + random.uniform(0, 0.4)) if retry and n < 3 else 0
                )
                attempts.append(
                    Attempt(n=n, at=started, result=result, wait_ms=round(wait * 1000))
                )
                if delay:
                    atomic(
                        safe(self.budget.root, "locks", host + ".time"),
                        str(time.time() + max(delay, MIN_INTERVAL)).encode(),
                    )
                if not wait:
                    raise AccessError("http-" + result, attempts)
            self.budget.sleep(wait)
        raise AssertionError("retry loop")
