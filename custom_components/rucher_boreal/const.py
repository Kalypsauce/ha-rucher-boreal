"""Constants for the Rucher Boréal integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "rucher_boreal"
INTEGRATION_VERSION: Final = "0.1.2"

CONF_API_KEY: Final = "api_key"
CONF_APIARY_IDS: Final = "apiary_ids"
CONF_SCAN_INTERVAL: Final = "scan_interval"

# The endpoint is a constant on purpose: the API key is only ever sent to this HTTPS URL (never configurable, so a
# crafted config entry cannot redirect the key to another host or to cleartext HTTP).
MCP_ENDPOINT: Final = "https://rucherboreal.com/api/mcp"
MAX_RESPONSE_BYTES: Final = 1024 * 1024  # hard cap on any response body (1 MiB)
MAX_TEXT_LENGTH: Final = 100  # cap on server-provided display text (names, titles, firmware)

# Highest protocol version supported by the SDK used by the Rucher Boréal server
# (@modelcontextprotocol/sdk LATEST_PROTOCOL_VERSION).
MCP_PROTOCOL_VERSION: Final = "2025-11-25"
CLIENT_NAME: Final = "Home Assistant"
REQUEST_TIMEOUT: Final = 30  # seconds (server tool timeout is 10 s)

API_KEY_PREFIX: Final = "rb_live_"
API_KEY_REGEX: Final = r"^rb_live_[A-Za-z0-9_-]{43}$"

# Polling cadence and call budget (server limits: 60 calls / minute, 2000 calls / day per key).
DEFAULT_SCAN_INTERVAL_MIN: Final = 10
MIN_SCAN_INTERVAL_MIN: Final = 5
MAX_SCAN_INTERVAL_MIN: Final = 120
DAILY_CALL_BUDGET: Final = 1500  # stay below the 2000 / day hard limit with margin
APIARIES_REFRESH: Final = timedelta(hours=1)
MISSIONS_REFRESH: Final = timedelta(minutes=30)

# Readings older than this are not used for averages and make the sensor unavailable.
READING_MAX_AGE_MIN: Final = 360
# A coordinator that failed for longer than this stops serving its last data.
STALE_DATA_MAX_AGE: Final = timedelta(hours=6)

# Mission calendar window around today (list_missions accepts at most 92 days).
MISSIONS_PAST_DAYS: Final = 7
MISSIONS_FUTURE_DAYS: Final = 60
MISSIONS_PAGE_LIMIT: Final = 50  # list_missions MAX_LIMIT
MISSIONS_MAX_PAGES: Final = 6
OPEN_MISSION_STATUSES: Final = frozenset({"todo", "in_progress", "blocked", "review"})
DEFAULT_EVENT_MINUTES: Final = 60

OUTDOOR_NAME: Final = "Extérieur"

ISSUE_PLAN_REQUIRED: Final = "plan_required"
