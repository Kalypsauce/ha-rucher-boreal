"""Client hardening tests: https only, no redirects, size cap, no secret in repr / errors (fake session, no network)."""

from __future__ import annotations

import json
from typing import Any

from pure_loader import load
import pytest
import sample_data as sd

pytest.importorskip("aiohttp")  # the client imports aiohttp (always present with Home Assistant)

api = load("api")
const = load("const")
exc = load("exceptions")


class FakeContent:
    def __init__(self, body: bytes) -> None:
        self._body = body

    async def iter_chunked(self, size: int):
        for i in range(0, len(self._body), size):
            yield self._body[i : i + size]


class FakeResponse:
    def __init__(self, status: int, body: bytes, headers: dict[str, str] | None = None) -> None:
        self.status = status
        self.headers = headers or {"Content-Type": "application/json"}
        self.content = FakeContent(body)
        declared = self.headers.get("Content-Length")
        self.content_length = int(declared) if declared is not None else None

    async def __aenter__(self) -> FakeResponse:
        return self

    async def __aexit__(self, *_: object) -> None:
        return None


class FakeSession:
    def __init__(self, response: FakeResponse) -> None:
        self.response = response
        self.calls: list[dict[str, Any]] = []

    def post(self, url: str, **kwargs: Any) -> FakeResponse:
        self.calls.append({"url": url, **kwargs})
        return self.response


def _client(session: FakeSession) -> Any:
    return api.RucherBorealClient(session, sd.API_KEY)


def _ok_body() -> bytes:
    return json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2025-11-25"}}).encode()


def test_endpoint_is_the_https_constant() -> None:
    client = _client(FakeSession(FakeResponse(200, b"")))
    assert client.endpoint == const.MCP_ENDPOINT == "https://rucherboreal.com/api/mcp"


@pytest.mark.parametrize("endpoint", ["http://rucherboreal.com/api/mcp", "ftp://x", "//rucherboreal.com", ""])
def test_cleartext_endpoint_is_refused(endpoint: str) -> None:
    with pytest.raises(ValueError, match="https"):
        api.RucherBorealClient(FakeSession(FakeResponse(200, b"")), sd.API_KEY, endpoint=endpoint)


def test_repr_and_str_do_not_contain_the_key() -> None:
    client = _client(FakeSession(FakeResponse(200, b"")))
    assert sd.API_KEY not in repr(client)
    assert sd.API_KEY not in str(client)
    assert "rb_live_" not in repr(client)
    assert sd.API_KEY not in repr(vars(client).keys())  # attribute names only; the value is name-mangled


async def test_request_is_sent_without_redirects_to_the_constant_endpoint() -> None:
    session = FakeSession(FakeResponse(200, _ok_body()))
    await _client(session).async_initialize()
    (call,) = session.calls
    assert call["url"] == const.MCP_ENDPOINT
    assert call["allow_redirects"] is False
    assert "ssl" not in call
    assert call["headers"]["Authorization"] == f"Bearer {sd.API_KEY}"


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
async def test_redirects_are_errors_and_never_followed(status: int) -> None:
    session = FakeSession(FakeResponse(status, b"<a>moved</a>", {"Location": "https://evil.example/"}))
    with pytest.raises(exc.RucherBorealServerError):
        await _client(session).async_initialize()
    assert len(session.calls) == 1


async def test_response_over_the_cap_is_rejected() -> None:
    session = FakeSession(FakeResponse(200, b"x" * (const.MAX_RESPONSE_BYTES + 1)))
    with pytest.raises(exc.RucherBorealProtocolError, match="response too large"):
        await _client(session).async_initialize()


async def test_declared_content_length_over_the_cap_is_rejected() -> None:
    headers = {"Content-Type": "application/json", "Content-Length": str(const.MAX_RESPONSE_BYTES + 1)}
    session = FakeSession(FakeResponse(200, b"{}", headers))
    with pytest.raises(exc.RucherBorealProtocolError, match="response too large"):
        await _client(session).async_initialize()


async def test_invalid_utf8_is_replaced_not_fatal() -> None:
    body = b'{"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2025-11-25", "x": "\xff"}}'
    await _client(FakeSession(FakeResponse(200, body))).async_initialize()


async def test_errors_never_contain_the_key_or_the_body() -> None:
    secret_body = json.dumps({"error": "boom", "echo": f"Bearer {sd.API_KEY}", "name": "Ruche secrète"}).encode()
    session = FakeSession(FakeResponse(500, secret_body))
    with pytest.raises(exc.RucherBorealServerError) as info:
        await _client(session).async_initialize()
    assert sd.API_KEY not in str(info.value)
    assert "secrète" not in str(info.value)
