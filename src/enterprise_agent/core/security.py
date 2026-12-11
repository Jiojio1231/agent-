"""Authentication, tenant context and rate limiting."""

from __future__ import annotations

import hashlib
import secrets
import time
from collections import deque
from dataclasses import dataclass, field

from fastapi import Request

from enterprise_agent.core.config import Settings
from enterprise_agent.core.errors import AuthenticationError, RateLimitError


@dataclass(frozen=True, slots=True)
class Principal:
    tenant_id: str
    user_id: str
    roles: tuple[str, ...] = ("member",)

    def can(self, allowed_roles: tuple[str, ...] | list[str]) -> bool:
        if "admin" in self.roles:
            return True
        return bool(set(self.roles).intersection(allowed_roles))


@dataclass
class RateLimiter:
    limit: int
    window_seconds: float = 60.0
    _buckets: dict[str, deque[float]] = field(default_factory=dict)

    def check(self, key: str) -> None:
        now = time.monotonic()
        bucket = self._buckets.setdefault(key, deque())
        while bucket and now - bucket[0] >= self.window_seconds:
            bucket.popleft()
        if len(bucket) >= self.limit:
            retry_after = max(1, int(self.window_seconds - (now - bucket[0])))
            raise RateLimitError(retry_after=retry_after)
        bucket.append(now)


def _api_key_hash(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


def authenticate(request: Request, settings: Settings) -> Principal:
    api_key = request.headers.get("x-api-key", "").strip()
    allowed = settings.allowed_api_keys()
    if not api_key or not any(secrets.compare_digest(api_key, item) for item in allowed):
        raise AuthenticationError()

    is_owner = secrets.compare_digest(api_key, settings.owner_api_key)
    tenant = request.headers.get("x-tenant-id", "").strip() or settings.default_tenant_id
    user = request.headers.get("x-user-id", "").strip() or f"user-{_api_key_hash(api_key)}"
    roles = ("admin",) if is_owner else ("member",)

    limiter: RateLimiter = request.app.state.rate_limiter
    limiter.check(f"{tenant}:{user}")
    return Principal(tenant_id=tenant, user_id=user, roles=roles)