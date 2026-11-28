"""Pure JSON-RPC / MCP response handling (no Home Assistant or aiohttp import, unit-tested).

Server behaviour (apps/web/src/app/api/mcp/route.ts): HTTP 401 `{"error": "UNAUTHORIZED" | "ACCESS_EXPIRED"}`,
403 `{"error": "NO_PERMISSION" | "MCP_NOT_ENABLED"}`, 429 JSON-RPC error `RATE_LIMITED` (+ `Retry-After`),
503 `{"error": "MCP_DISABLED"}`. Tool failures are HTTP 200 results with `isError` and
`structuredContent.error` set to a fixed code.
"""

from __future__ import annotations

import json
import re
from typing import Any

from .exceptions import (
    RucherBorealAccessDeniedError,
    RucherBorealAreaNotAllowedError,
    RucherBorealAuthError,
    RucherBorealError,
    RucherBorealNotFoundError,
    RucherBorealPlanRequiredError,
    RucherBorealProtocolError,
    RucherBorealRateLimitedError,
    RucherBorealServerError,
    RucherBorealServiceDisabledError,
    RucherBorealToolError,
)


def _json_body(text: str) -> dict[str, Any]:
    try:
        parsed = json.loads(text)
    except (ValueError, TypeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


_CODE_RE = re.compile(r"[A-Z][A-Z0-9_]{0,39}")


def _error_code(body: dict[str, Any]) -> str | None:
    """Server error code, only when it looks like a fixed code (never free text echoed from the server)."""
    err = body.get("error")
    return err if isinstance(err, str) and _CODE_RE.fullmatch(err) else None


def classify_http_error(status: int, body_text: str, retry_after: str | None = None) -> RucherBorealError | None:
    """Map a non-2xx HTTP answer to a typed exception (None for 2xx)."""
    if 200 <= status < 300:
        return None
    body = _json_body(body_text)
    code = _error_code(body)
    if status == 401:
        return RucherBorealAuthError(code or "UNAUTHORIZED", expired=code == "ACCESS_EXPIRED")
    if status == 403:
        return RucherBorealAccessDeniedError(code or "NO_PERMISSION")
    if status == 429:
        try:
            seconds = int(retry_after) if retry_after is not None else None
        except ValueError:
            seconds = None
        return RucherBorealRateLimitedError(seconds)
    if 300 <= status < 400:
        # Redirects are never followed (the Authorization header must not be re-sent elsewhere).
        return RucherBorealServerError("unexpected redirect")
    if status == 503 and code == "MCP_DISABLED":
        return RucherBorealServiceDisabledError("MCP_DISABLED")
    return RucherBorealServerError(f"HTTP {status}")


def parse_payload(text: str, content_type: str | None) -> dict[str, Any]:
    """Parse a JSON body, or the last `data:` event of an SSE body, into a JSON-RPC message."""
    if content_type and "text/event-stream" in content_type.lower():
        data_lines = [line[5:].strip() for line in text.splitlines() if line.startswith("data:")]
        for candidate in reversed(data_lines):
            body = _json_body(candidate)
            if body:
                return body
        raise RucherBorealProtocolError("empty event stream")
    body = _json_body(text)
    if not body:
        raise RucherBorealProtocolError("response is not a JSON object")
    return body


def extract_result(payload: dict[str, Any]) -> dict[str, Any]:
    """Return `result` of a JSON-RPC message or raise on a JSON-RPC `error`."""
    error = payload.get("error")
    if isinstance(error, dict):
        if error.get("message") == "RATE_LIMITED":
            raise RucherBorealRateLimitedError()
        raise RucherBorealProtocolError("rpc error")  # fixed text: never echo the server message
    result = payload.get("result")
    if not isinstance(result, dict):
        raise RucherBorealProtocolError("missing result")
    return result


_TOOL_ERRORS: dict[str, type[RucherBorealToolError]] = {
    "PLAN_REQUIRED": RucherBorealPlanRequiredError,
    "AREA_NOT_ALLOWED": RucherBorealAreaNotAllowedError,
    "NOT_FOUND": RucherBorealNotFoundError,
}


def structured_content(result: dict[str, Any]) -> dict[str, Any]:
    """Return `structuredContent` of a `tools/call` result (without `_notice`) or raise the tool error."""
    structured = result.get("structuredContent")
    if result.get("isError"):
        code = _error_code(structured) if isinstance(structured, dict) else None
        code = code or "INTERNAL"
        if code == "RATE_LIMITED":
            raise RucherBorealRateLimitedError()
        if code == "MCP_NOT_ENABLED":
            raise RucherBorealAccessDeniedError("MCP_NOT_ENABLED")
        raise _TOOL_ERRORS.get(code, RucherBorealToolError)(code)
    if not isinstance(structured, dict):
        raise RucherBorealProtocolError("missing structuredContent")
    return {k: v for k, v in structured.items() if k != "_notice"}
