"""Tests of the JSON-RPC / error handling helpers (no Home Assistant needed)."""

from __future__ import annotations

import json

from pure_loader import load
import pytest

exc = load("exceptions")
protocol = load("protocol")


def test_http_ok_is_not_an_error() -> None:
    assert protocol.classify_http_error(200, "{}") is None


def test_http_401_invalid_and_expired() -> None:
    err = protocol.classify_http_error(401, json.dumps({"error": "UNAUTHORIZED"}))
    assert isinstance(err, exc.RucherBorealAuthError) and not err.expired
    err = protocol.classify_http_error(401, json.dumps({"error": "ACCESS_EXPIRED"}))
    assert isinstance(err, exc.RucherBorealAuthError) and err.expired


def test_http_401_with_garbage_body() -> None:
    err = protocol.classify_http_error(401, "<html>")
    assert isinstance(err, exc.RucherBorealAuthError) and not err.expired


@pytest.mark.parametrize("code", ["NO_PERMISSION", "MCP_NOT_ENABLED"])
def test_http_403(code: str) -> None:
    err = protocol.classify_http_error(403, json.dumps({"error": code}))
    assert isinstance(err, exc.RucherBorealAccessDeniedError)
    assert err.code == code


def test_http_429_retry_after() -> None:
    err = protocol.classify_http_error(429, "{}", "60")
    assert isinstance(err, exc.RucherBorealRateLimitedError)
    assert err.retry_after == 60
    assert protocol.classify_http_error(429, "{}", "soon").retry_after is None


def test_http_503() -> None:
    err = protocol.classify_http_error(503, json.dumps({"error": "MCP_DISABLED"}))
    assert isinstance(err, exc.RucherBorealServiceDisabledError)
    assert isinstance(protocol.classify_http_error(503, "{}"), exc.RucherBorealServerError)
    assert isinstance(protocol.classify_http_error(500, "{}"), exc.RucherBorealServerError)


def test_parse_payload_json_and_sse() -> None:
    assert protocol.parse_payload('{"a": 1}', "application/json") == {"a": 1}
    sse = 'event: message\ndata: {"jsonrpc": "2.0", "id": 1, "result": {}}\n\n'
    assert protocol.parse_payload(sse, "text/event-stream")["id"] == 1
    with pytest.raises(exc.RucherBorealProtocolError):
        protocol.parse_payload("nope", "application/json")
    with pytest.raises(exc.RucherBorealProtocolError):
        protocol.parse_payload("", "text/event-stream")


def test_extract_result() -> None:
    assert protocol.extract_result({"jsonrpc": "2.0", "id": 1, "result": {"x": 1}}) == {"x": 1}
    with pytest.raises(exc.RucherBorealRateLimitedError):
        protocol.extract_result({"error": {"code": -32000, "message": "RATE_LIMITED"}})
    with pytest.raises(exc.RucherBorealProtocolError):
        protocol.extract_result({"error": {"code": -32603, "message": "INTERNAL"}})
    with pytest.raises(exc.RucherBorealProtocolError):
        protocol.extract_result({"id": 1})


def test_structured_content_drops_notice() -> None:
    result = {"content": [], "structuredContent": {"apiaries": [], "_notice": "reconnect"}}
    assert protocol.structured_content(result) == {"apiaries": []}


def test_structured_content_missing() -> None:
    with pytest.raises(exc.RucherBorealProtocolError):
        protocol.structured_content({"content": [{"type": "text", "text": "hi"}]})


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("PLAN_REQUIRED", "RucherBorealPlanRequiredError"),
        ("AREA_NOT_ALLOWED", "RucherBorealAreaNotAllowedError"),
        ("NOT_FOUND", "RucherBorealNotFoundError"),
        ("RATE_LIMITED", "RucherBorealRateLimitedError"),
        ("MCP_NOT_ENABLED", "RucherBorealAccessDeniedError"),
        ("INVALID_INPUT", "RucherBorealToolError"),
        ("INTERNAL", "RucherBorealToolError"),
    ],
)
def test_tool_errors(code: str, expected: str) -> None:
    result = {"isError": True, "structuredContent": {"error": code}}
    with pytest.raises(getattr(exc, expected)) as info:
        protocol.structured_content(result)
    assert type(info.value).__name__ == expected


def test_tool_error_without_structured_content_is_internal() -> None:
    with pytest.raises(exc.RucherBorealToolError) as info:
        protocol.structured_content({"isError": True, "content": []})
    assert info.value.code == "INTERNAL"


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_http_redirects_are_server_errors(status: int) -> None:
    """A redirect must never be followed (the Authorization header would be re-sent): classified as an error."""
    err = protocol.classify_http_error(status, "", None)
    assert isinstance(err, exc.RucherBorealServerError)
    assert "redirect" in str(err)


def test_error_codes_must_look_like_fixed_codes() -> None:
    """Free text from the server never becomes an error code (it ends up in exception messages / logs)."""
    err = protocol.classify_http_error(401, json.dumps({"error": "Ruche secrète rb_live_xxx"}))
    assert isinstance(err, exc.RucherBorealAuthError)
    assert str(err) == "UNAUTHORIZED"
    err = protocol.classify_http_error(403, json.dumps({"error": "lowercase text"}))
    assert err.code == "NO_PERMISSION"


def test_rpc_error_message_is_not_echoed() -> None:
    with pytest.raises(exc.RucherBorealProtocolError) as info:
        protocol.extract_result({"error": {"code": -1, "message": "Ruche secrète"}})
    assert "secrète" not in str(info.value)


def test_tool_error_free_text_becomes_internal() -> None:
    with pytest.raises(exc.RucherBorealToolError) as info:
        protocol.structured_content({"isError": True, "structuredContent": {"error": "some user text"}})
    assert info.value.code == "INTERNAL"
