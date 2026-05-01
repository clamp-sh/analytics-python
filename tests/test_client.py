"""Smoke tests covering the wire-contract behaviors documented in
`packages/SDK-DESIGN.md`."""

from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from clamp_analytics import (
    ClampHTTPError,
    ClampNotInitializedError,
    Money,
    capture_error,
    init,
    track,
)
from clamp_analytics._client import _reset_for_tests


@pytest.fixture(autouse=True)
def reset_state() -> None:
    _reset_for_tests()


def test_init_then_track_happy_path(httpx_mock):
    httpx_mock.add_response(
        url="https://api.clamp.sh/e/s",
        method="POST",
        status_code=200,
    )

    init(project_id="proj_test", api_key="sk_proj_test")
    assert track("signup", properties={"plan": "pro"}) is True

    request = httpx_mock.get_request()
    body = json.loads(request.content)
    assert body["p"] == "proj_test"
    assert body["name"] == "signup"
    assert body["properties"] == {"plan": "pro"}
    assert request.headers["x-clamp-key"] == "sk_proj_test"
    assert request.headers["content-type"] == "application/json"


def test_track_without_init_raises():
    with pytest.raises(ClampNotInitializedError):
        track("signup")


def test_property_value_types_roundtrip(httpx_mock):
    httpx_mock.add_response(
        url="https://api.clamp.sh/e/s",
        method="POST",
        status_code=200,
    )

    init(project_id="proj_test", api_key="sk_proj_test")
    track(
        "purchase",
        properties={
            "plan": "pro",
            "items": 3,
            "discount": 0.15,
            "refunded": False,
            "total": Money(29.00, "USD"),
        },
    )

    body = json.loads(httpx_mock.get_request().content)
    props = body["properties"]
    assert props["plan"] == "pro"
    assert props["items"] == 3
    assert props["discount"] == 0.15
    assert props["refunded"] is False
    assert props["total"] == {"amount": 29.00, "currency": "USD"}


def test_unsupported_property_type_raises(httpx_mock):
    init(project_id="proj_test", api_key="sk_proj_test")
    with pytest.raises(ValueError, match="unsupported type"):
        track("event", properties={"items": [1, 2, 3]})


def test_non_2xx_response_raises(httpx_mock):
    httpx_mock.add_response(
        url="https://api.clamp.sh/e/s",
        method="POST",
        status_code=401,
        text="invalid api key",
    )

    init(project_id="proj_test", api_key="sk_proj_bad")
    with pytest.raises(ClampHTTPError) as exc:
        track("signup")
    assert exc.value.status_code == 401
    assert "invalid api key" in exc.value.body


def test_endpoint_override(httpx_mock):
    httpx_mock.add_response(
        url="https://staging.clamp.example/e/s",
        method="POST",
        status_code=200,
    )

    init(
        project_id="proj_test",
        api_key="sk_proj_test",
        endpoint="https://staging.clamp.example",
    )
    track("signup")

    request = httpx_mock.get_request()
    assert str(request.url) == "https://staging.clamp.example/e/s"


def test_optional_fields_present_when_provided(httpx_mock):
    httpx_mock.add_response(
        url="https://api.clamp.sh/e/s",
        method="POST",
        status_code=200,
    )

    init(project_id="proj_test", api_key="sk_proj_test")
    ts = datetime(2026, 4, 29, 12, 0, 0, tzinfo=timezone.utc)
    track("signup", anonymous_id="aid_xyz", timestamp=ts)

    body = json.loads(httpx_mock.get_request().content)
    assert body["anonymousId"] == "aid_xyz"
    assert body["timestamp"] == "2026-04-29T12:00:00Z"


def test_optional_fields_omitted_when_absent(httpx_mock):
    httpx_mock.add_response(
        url="https://api.clamp.sh/e/s",
        method="POST",
        status_code=200,
    )

    init(project_id="proj_test", api_key="sk_proj_test")
    track("signup")

    body = json.loads(httpx_mock.get_request().content)
    assert "anonymousId" not in body
    # timestamp is always sent (server-fill behavior is on the SDK side: we
    # default to now-UTC so the user's clock is the source of truth).
    assert "timestamp" in body
    # No properties key when none supplied.
    assert "properties" not in body


def test_string_timestamp_passed_through(httpx_mock):
    httpx_mock.add_response(
        url="https://api.clamp.sh/e/s",
        method="POST",
        status_code=200,
    )

    init(project_id="proj_test", api_key="sk_proj_test")
    track("signup", timestamp="2026-04-29T12:00:00Z")

    body = json.loads(httpx_mock.get_request().content)
    assert body["timestamp"] == "2026-04-29T12:00:00Z"


def test_capture_error_sends_error_event(httpx_mock):
    httpx_mock.add_response(
        url="https://api.clamp.sh/e/s",
        method="POST",
        status_code=200,
    )

    init(project_id="proj_test", api_key="sk_proj_test")

    try:
        raise ValueError("checkout failed: invalid plan")
    except ValueError as e:
        capture_error(e, context={"plan": "ultra", "retry": 1})

    body = json.loads(httpx_mock.get_request().content)
    assert body["name"] == "$error"
    props = body["properties"]
    assert props["error.message"] == "checkout failed: invalid plan"
    assert props["error.type"] == "ValueError"
    assert "ValueError" in props["error.stack"]
    assert props["error.handled"] is True
    # Context propagated:
    assert props["plan"] == "ultra"
    assert props["retry"] == 1


def test_capture_error_drops_handled_context_key(httpx_mock):
    httpx_mock.add_response(
        url="https://api.clamp.sh/e/s",
        method="POST",
        status_code=200,
    )

    init(project_id="proj_test", api_key="sk_proj_test")
    capture_error(RuntimeError("oops"), context={"handled": False, "ok": True})

    body = json.loads(httpx_mock.get_request().content)
    props = body["properties"]
    # The reserved "handled" key in context never overrides our True.
    assert props["error.handled"] is True
    assert props["ok"] is True


def test_naive_datetime_assumed_utc(httpx_mock):
    httpx_mock.add_response(
        url="https://api.clamp.sh/e/s",
        method="POST",
        status_code=200,
    )

    init(project_id="proj_test", api_key="sk_proj_test")
    naive = datetime(2026, 4, 29, 12, 0, 0)
    track("signup", timestamp=naive)

    body = json.loads(httpx_mock.get_request().content)
    assert body["timestamp"].endswith("Z")
