"""Server-side analytics SDK for Clamp.

Send tracked events from any Python server runtime to Clamp. Idiomatic Python
API; the wire shape stays consistent with every other Clamp SDK.

Quick start:

    from clamp_analytics import init, track, Money

    init(project_id="proj_abc", api_key="sk_proj_xxx")

    track("signup", properties={"plan": "pro", "method": "email"})

    track(
        "subscription_started",
        anonymous_id="aid_xxx",
        properties={"plan": "pro", "total": Money(29.0, "USD")},
    )
"""

from __future__ import annotations

from clamp_analytics._client import (
    ClampError,
    ClampHTTPError,
    ClampNotInitializedError,
    Money,
    capture_error,
    init,
    track,
)

__all__ = [
    "ClampError",
    "ClampHTTPError",
    "ClampNotInitializedError",
    "Money",
    "capture_error",
    "init",
    "track",
]

__version__ = "0.2.0"
