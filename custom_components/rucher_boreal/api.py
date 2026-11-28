"""Async client for the Rucher Boréal MCP endpoint (stateless Streamable HTTP, JSON-RPC 2.0, read-only).

Only HTTP I/O lives here; response handling is in `protocol.py` and parsing in `models.py` so they stay testable
without Home Assistant. The client never sends an `Origin` header and never calls a write tool.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
import logging
from typing import Any

import aiohttp

from .const import (
    CLIENT_NAME,
    INTEGRATION_VERSION,
    MAX_RESPONSE_BYTES,
    MCP_ENDPOINT,
    MCP_PROTOCOL_VERSION,
    MISSIONS_MAX_PAGES,
    MISSIONS_PAGE_LIMIT,
    REQUEST_TIMEOUT,
)
from .exceptions import RucherBorealConnectionError, RucherBorealProtocolError
from .models import (
    Apiary,
    Devices,
    Mission,
    parse_apiaries,
    parse_devices,
    parse_missions_page,
)
from .protocol import (
    classify_http_error,
    extract_result,
    parse_payload,
    structured_content,
)

_LOGGER = logging.getLogger(__name__)


async def _read_limited(resp: aiohttp.ClientResponse) -> str:
    """Read the body with a hard size cap and decode it as UTF-8 (invalid bytes replaced)."""
    if resp.content_length is not None and resp.content_length > MAX_RESPONSE_BYTES:
        raise RucherBorealProtocolError("response too large")
    body = bytearray()
    async for chunk in resp.content.iter_chunked(64 * 1024):
        body += chunk
        if len(body) > MAX_RESPONSE_BYTES:
            raise RucherBorealProtocolError("response too large")
    return body.decode("utf-8", errors="replace")


class RucherBorealClient:
    """Minimal MCP client: `initialize`, `tools/list` and the three read tools the integration needs."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        api_key: str,
        version: str = INTEGRATION_VERSION,
        *,
        endpoint: str = MCP_ENDPOINT,
    ) -> None:
        # Never allow the key to travel over cleartext (a real exception, not `assert`, so `python -O` keeps it).
        if not endpoint.startswith("https://"):
            raise ValueError("endpoint must be an https:// URL")
        self._session = session
        self.__api_key = api_key  # private (name-mangled); never logged, never in repr()
        self._endpoint = endpoint
        self._version = version
        self._protocol_version = MCP_PROTOCOL_VERSION
        self._next_id = 0
        self.calls_today = 0
        self._calls_day: str | None = None

    def __repr__(self) -> str:
        """Representation without the API key."""
        return f"RucherBorealClient(endpoint={self._endpoint!r})"

    @property
    def endpoint(self) -> str:
        """Full URL of the MCP endpoint."""
        return self._endpoint

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.__api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": self._protocol_version,
            "User-Agent": f"HomeAssistant-RucherBoreal/{self._version}",
        }

    async def _rpc(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._next_id += 1
        payload: dict[str, Any] = {"jsonrpc": "2.0", "id": self._next_id, "method": method}
        if params is not None:
            payload["params"] = params
        try:
            async with asyncio.timeout(REQUEST_TIMEOUT):
                # allow_redirects=False: a redirect would re-send the Authorization header elsewhere.
                async with self._session.post(
                    self._endpoint, json=payload, headers=self._headers(), allow_redirects=False
                ) as resp:
                    status = resp.status
                    retry_after = resp.headers.get("Retry-After")
                    content_type = resp.headers.get("Content-Type")
                    # A redirect body is never read.
                    text = "" if 300 <= status < 400 else await _read_limited(resp)
        except TimeoutError as err:
            raise RucherBorealConnectionError("timeout") from err
        except aiohttp.ClientError as err:
            # Only the exception class: aiohttp messages can embed URLs / peer details.
            raise RucherBorealConnectionError(type(err).__name__) from err

        http_error = classify_http_error(status, text, retry_after)
        if http_error is not None:
            raise http_error
        return extract_result(parse_payload(text, content_type))

    async def async_initialize(self) -> None:
        """Send `initialize` (records the client name server-side) and adopt the negotiated protocol version."""
        result = await self._rpc(
            "initialize",
            {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": CLIENT_NAME, "version": self._version},
            },
        )
        negotiated = result.get("protocolVersion")
        if isinstance(negotiated, str) and negotiated:
            self._protocol_version = negotiated

    async def async_list_tools(self) -> list[str]:
        """Send `tools/list` once (records the catalog version server-side); returns the tool names."""
        result = await self._rpc("tools/list")
        tools = result.get("tools")
        if not isinstance(tools, list):
            raise RucherBorealProtocolError("tools/list without tools")
        return [t["name"] for t in tools if isinstance(t, dict) and isinstance(t.get("name"), str)]

    async def async_call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        """Call a read tool and return its `structuredContent` (raises typed errors)."""
        today = datetime.now(UTC).date().isoformat()
        if today != self._calls_day:
            self._calls_day, self.calls_today = today, 0
        self.calls_today += 1
        result = await self._rpc("tools/call", {"name": name, "arguments": arguments or {}})
        return structured_content(result)

    async def async_list_apiaries(self) -> list[Apiary]:
        """`list_apiaries`."""
        return parse_apiaries(await self.async_call_tool("list_apiaries"))

    async def async_list_devices(self, apiary_id: str) -> Devices:
        """`list_devices` of one apiary (gateways + nodes with their latest T / H)."""
        return parse_devices(await self.async_call_tool("list_devices", {"apiaryId": apiary_id}))

    async def async_list_missions(self, apiary_id: str, date_from: str, date_to: str) -> list[Mission]:
        """`list_missions` over [date_from, date_to] (ISO dates, <= 92 days), following `nextCursor`."""
        missions: dict[str, Mission] = {}
        cursor: str | None = None
        for _ in range(MISSIONS_MAX_PAGES):
            args: dict[str, Any] = {
                "apiaryId": apiary_id,
                "from": date_from,
                "to": date_to,
                "limit": MISSIONS_PAGE_LIMIT,
            }
            if cursor:
                args["cursor"] = cursor
            page = parse_missions_page(await self.async_call_tool("list_missions", args))
            for mission in page.missions:
                missions[mission.id] = mission
            cursor = page.next_cursor
            if not cursor:
                break
        else:
            _LOGGER.debug("Mission list truncated after %s pages", MISSIONS_MAX_PAGES)
        return list(missions.values())
