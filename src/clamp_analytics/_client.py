"""Internal client implementation for the Clamp analytics SDK."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Union

import httpx

DEFAULT_ENDPOINT = "https://api.clamp.sh"


class ClampError(Exception):
    """Base exception for all Clamp SDK errors."""


class ClampNotInitializedError(ClampError):
    """Raised when track() is called before init()."""


class ClampHTTPError(ClampError):
    """Raised when the ingestion API returns a non-2xx response."""

    def __init__(self, status_code: int, body: str) -> None:
        self.status_code = status_code
        self.body = body
        super().__init__(f"clamp_analytics: {status_code} {body}")


@dataclass(frozen=True)
class Money:
    """A typed monetary value attached to any event property.

    Send multiple per event when a purchase has subtotal, tax, shipping, etc.

        track("purchase", properties={
            "plan":  "pro",
            "total": Money(29.00, "USD"),
            "tax":   Money(4.35, "USD"),
        })
    """

    amount: float
    currency: str

    def to_wire(self) -> dict[str, Any]:
        return {"amount": self.amount, "currency": self.currency}


PropertyValue = Union[str, int, float, bool, Money]
Properties = Mapping[str, PropertyValue]


@dataclass
class _ClientConfig:
    project_id: str
    api_key: str
    endpoint: str


_config: _ClientConfig | None = None


def init(project_id: str, api_key: str, endpoint: str | None = None) -> None:
    """Initialize the Clamp SDK. Call once at process start.

    Args:
        project_id: Your Clamp project ID.
        api_key: A server API key starting with `sk_proj_`. Found in Settings → API Keys.
        endpoint: Override the ingestion endpoint. Defaults to https://api.clamp.sh.
            Use this for self-hosted Clamp deployments or integration testing.
    """
    global _config
    _config = _ClientConfig(
        project_id=project_id,
        api_key=api_key,
        endpoint=endpoint or DEFAULT_ENDPOINT,
    )


def track(
    name: str,
    properties: Properties | None = None,
    anonymous_id: str | None = None,
    timestamp: datetime | str | None = None,
) -> bool:
    """Track a server-side event.

    Args:
        name: The event name (e.g. "signup", "subscription_started").
        properties: Optional key-value properties. Values may be str, int,
            float, bool, or Money. No nested dicts (other than Money) and
            no arrays.
        anonymous_id: Optional. Links this server event to a browser visitor.
            Get the browser's anonymous ID via the browser SDK's
            getAnonymousId() and pass it through your auth flow (e.g. as
            Stripe's client_reference_id).
        timestamp: Optional. ISO 8601 string or a datetime. If omitted, the
            server uses its receive time.

    Returns:
        True on success.

    Raises:
        ClampNotInitializedError: If init() has not been called.
        ClampHTTPError: If the API returns a non-2xx response.
    """
    if _config is None:
        raise ClampNotInitializedError(
            "clamp_analytics: call init() before track()"
        )

    payload: dict[str, Any] = {
        "p": _config.project_id,
        "name": name,
    }
    if anonymous_id is not None:
        payload["anonymousId"] = anonymous_id
    if properties:
        payload["properties"] = _serialize_properties(properties)
    payload["timestamp"] = _serialize_timestamp(timestamp)

    response = httpx.post(
        f"{_config.endpoint}/e/s",
        json=payload,
        headers={
            "content-type": "application/json",
            "x-clamp-key": _config.api_key,
        },
    )

    if not response.is_success:
        raise ClampHTTPError(response.status_code, response.text)

    return True


def capture_error(
    exception: BaseException,
    context: Mapping[str, str | int | float | bool] | None = None,
    anonymous_id: str | None = None,
    timestamp: datetime | str | None = None,
) -> bool:
    """Capture an exception as a ``$error`` event.

    Convenience wrapper that extracts message/type/stack from the exception
    and forwards to :func:`track`. The server adds a stable fingerprint at
    ingest so the same bug groups across occurrences.

    Args:
        exception: Any exception instance. Stack trace is captured via
            ``traceback.format_exception``.
        context: Optional flat mapping of additional properties. Values
            must be primitives (str, int, float, bool); nested values are
            ignored. The reserved key ``handled`` is dropped if present.
        anonymous_id: Optional. Links the error to a browser visitor.
        timestamp: Optional. ISO 8601 string or a datetime.

    Returns:
        True on success.

    Raises:
        ClampNotInitializedError: If init() has not been called.
        ClampHTTPError: If the API returns a non-2xx response.

    Example::

        try:
            process_webhook(payload)
        except Exception as e:
            capture_error(e, context={"webhook": "stripe"})
    """
    import traceback

    message = (str(exception) or "Unknown error")[:1024]
    error_type = type(exception).__name__[:64]
    stack = "".join(
        traceback.format_exception(type(exception), exception, exception.__traceback__)
    )[:16384]

    properties: dict[str, str | int | float | bool] = {
        "error.message": message,
        "error.type": error_type,
        "error.stack": stack,
        "error.handled": True,
    }
    if context:
        for key, value in context.items():
            if key == "handled":
                continue
            if isinstance(value, (str, int, float, bool)):
                properties[key] = value

    return track(
        "$error",
        properties=properties,
        anonymous_id=anonymous_id,
        timestamp=timestamp,
    )


def _serialize_properties(properties: Properties) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in properties.items():
        if isinstance(value, Money):
            out[key] = value.to_wire()
        elif isinstance(value, bool):
            # bool is a subclass of int in Python; check it before int.
            out[key] = value
        elif isinstance(value, (str, int, float)):
            out[key] = value
        else:
            raise ValueError(
                f"clamp_analytics: property '{key}' has unsupported type "
                f"{type(value).__name__}. Allowed: str, int, float, bool, Money."
            )
    return out


def _serialize_timestamp(timestamp: datetime | str | None) -> str:
    if timestamp is None:
        return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    if isinstance(timestamp, datetime):
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        return timestamp.isoformat().replace("+00:00", "Z")
    return timestamp


def _reset_for_tests() -> None:
    """Reset the module-level config. Used by tests to ensure clean state."""
    global _config
    _config = None
