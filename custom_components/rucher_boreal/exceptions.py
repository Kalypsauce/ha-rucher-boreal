"""Typed exceptions raised by the Rucher Boréal client (pure Python, no Home Assistant import)."""

from __future__ import annotations


class RucherBorealError(Exception):
    """Base class of every error raised by the client."""


class RucherBorealConnectionError(RucherBorealError):
    """Network failure or timeout."""


class RucherBorealAuthError(RucherBorealError):
    """HTTP 401: the key is invalid, revoked or expired."""

    def __init__(self, message: str = "UNAUTHORIZED", *, expired: bool = False) -> None:
        super().__init__(message)
        self.expired = expired


class RucherBorealAccessDeniedError(RucherBorealError):
    """HTTP 403: AI access switched off (`MCP_NOT_ENABLED`) or no permission row (`NO_PERMISSION`)."""

    def __init__(self, code: str = "NO_PERMISSION") -> None:
        super().__init__(code)
        self.code = code


class RucherBorealRateLimitedError(RucherBorealError):
    """HTTP 429 or tool error `RATE_LIMITED` (60 calls / minute, 2000 / day)."""

    def __init__(self, retry_after: int | None = None) -> None:
        super().__init__("RATE_LIMITED")
        self.retry_after = retry_after


class RucherBorealServiceDisabledError(RucherBorealError):
    """HTTP 503 `MCP_DISABLED`: the kill switch of the server is on."""


class RucherBorealServerError(RucherBorealError):
    """Any other 5xx / unexpected HTTP status."""


class RucherBorealProtocolError(RucherBorealError):
    """The response is not a well-formed JSON-RPC / MCP answer."""


class RucherBorealToolError(RucherBorealError):
    """A tool answered `isError` with a fixed error code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class RucherBorealPlanRequiredError(RucherBorealToolError):
    """`PLAN_REQUIRED`: no apiary owned by a paid plan is reachable with this key."""


class RucherBorealAreaNotAllowedError(RucherBorealToolError):
    """`AREA_NOT_ALLOWED`: the key was not granted the area of this tool."""


class RucherBorealNotFoundError(RucherBorealToolError):
    """`NOT_FOUND`: unknown or no longer accessible id."""
