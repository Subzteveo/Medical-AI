"""In-process token-bucket rate limits (chunk C6).

Sign-in attempts are limited per client address and evidence queries per
authenticated participant. State lives in this single process, which matches the
one-worker constraint; it resets on restart and is not shared across hosts.

Client addresses are taken from ``X-Forwarded-For`` only when a trusted proxy count
is configured, and then only from the hop the proxy itself wrote, so a client cannot
choose its own bucket. Keys are hashed so raw addresses are not held in memory
longer than needed.
"""

from __future__ import annotations

import hashlib
import ipaddress
import math
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Request


@dataclass(frozen=True)
class RateLimitPolicy:
    capacity: int
    refill_per_second: float


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    retry_after_seconds: int


@dataclass
class _Bucket:
    tokens: float
    updated: float


class TokenBucketLimiter:
    def __init__(
        self,
        policy: RateLimitPolicy,
        *,
        clock: Callable[[], float] = time.monotonic,
        max_keys: int = 10_000,
    ) -> None:
        if policy.capacity < 1 or not policy.refill_per_second > 0 or max_keys < 1:
            raise ValueError("Rate limit policy needs capacity >= 1, a positive refill and max_keys >= 1")
        self._policy = policy
        self._clock = clock
        self._max_keys = max_keys
        self._buckets: OrderedDict[str, _Bucket] = OrderedDict()
        self._lock = threading.Lock()

    def __len__(self) -> int:
        return len(self._buckets)

    def __contains__(self, key: object) -> bool:
        return key in self._buckets

    def _refill(self, bucket: _Bucket, now: float) -> None:
        elapsed = max(0.0, now - bucket.updated)
        bucket.tokens = min(float(self._policy.capacity), bucket.tokens + elapsed * self._policy.refill_per_second)
        bucket.updated = now

    def _evict_one(self, now: float) -> None:
        # Prefer the least recently used bucket that has refilled completely: dropping
        # it loses no state. Only when every bucket is partly drained does the oldest go.
        for key, bucket in self._buckets.items():
            self._refill(bucket, now)
            if bucket.tokens >= self._policy.capacity:
                del self._buckets[key]
                return
        self._buckets.popitem(last=False)

    def acquire(self, key: str) -> RateLimitDecision:
        with self._lock:
            now = self._clock()
            bucket = self._buckets.get(key)
            if bucket is None:
                while len(self._buckets) >= self._max_keys:
                    self._evict_one(now)
                bucket = _Bucket(tokens=float(self._policy.capacity), updated=now)
                self._buckets[key] = bucket
            else:
                self._refill(bucket, now)
            self._buckets.move_to_end(key)
            if bucket.tokens >= 1.0:
                bucket.tokens -= 1.0
                return RateLimitDecision(allowed=True, retry_after_seconds=0)
            wait = (1.0 - bucket.tokens) / self._policy.refill_per_second
            return RateLimitDecision(allowed=False, retry_after_seconds=max(1, math.ceil(wait)))


def _hashed(prefix: str, value: str) -> str:
    return prefix + hashlib.sha256(value.encode("utf-8")).hexdigest()[:32]


def client_ip_key(request: Request, trusted_proxy_count: int) -> str:
    peer = request.client.host if request.client is not None else "unknown"
    address = peer
    if trusted_proxy_count > 0:
        hops = [hop.strip() for hop in request.headers.get("x-forwarded-for", "").split(",") if hop.strip()]
        if len(hops) >= trusted_proxy_count:
            candidate = hops[-trusted_proxy_count]
            try:
                address = str(ipaddress.ip_address(candidate))
            except ValueError:
                address = peer
    return _hashed("ip:", address)


def participant_key(request: Request) -> str:
    participant_id: object = getattr(request.state, "pilot_participant_id", None)
    if not isinstance(participant_id, str) or not participant_id:
        raise ValueError("participant_key requires an authenticated participant")
    return "participant:" + participant_id
