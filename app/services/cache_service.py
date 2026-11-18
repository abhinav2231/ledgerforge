"""In-memory TTL Cache for expensive Financial Statement aggregations (LF-18)."""

import time
from typing import Any, Callable, Dict, Tuple

_REPORT_CACHE: Dict[str, Tuple[float, Any]] = {}
DEFAULT_TTL_SECONDS = 60.0


def get_or_set_cache(key: str, builder_fn: Callable[[], Any], ttl_seconds: float = DEFAULT_TTL_SECONDS) -> Tuple[Any, bool]:
    """Return (cached_value, is_hit). Recomputes and caches if expired or missing."""
    now = time.monotonic()
    if key in _REPORT_CACHE:
        expires_at, val = _REPORT_CACHE[key]
        if now < expires_at:
            return val, True
    val = builder_fn()
    _REPORT_CACHE[key] = (now + ttl_seconds, val)
    return val, False


def invalidate_report_cache() -> int:
    """Clear all cached financial reports whenever a new journal entry is posted or reversed."""
    count = len(_REPORT_CACHE)
    _REPORT_CACHE.clear()
    return count


def get_cache_stats() -> Dict[str, Any]:
    now = time.monotonic()
    active_keys = [k for k, (exp, _) in _REPORT_CACHE.items() if now < exp]
    return {"cached_entries": len(active_keys), "keys": active_keys}
