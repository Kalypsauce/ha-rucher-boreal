"""Payloads shaped like the structuredContent of list_apiaries / list_devices / list_missions (server tools)."""

from __future__ import annotations

APIARY_ID = "11111111-1111-4111-8111-111111111111"
GATEWAY_ID = "22222222-2222-4222-8222-222222222222"
NODE_A = "33333333-3333-4333-8333-333333333331"
NODE_B = "33333333-3333-4333-8333-333333333332"
NODE_OUT = "33333333-3333-4333-8333-333333333333"
NODE_UNUSED = "33333333-3333-4333-8333-333333333334"
TP_NODE = "33333333-3333-4333-8333-333333333335"
HIVE_1 = "44444444-4444-4444-8444-444444444441"
HIVE_2 = "44444444-4444-4444-8444-444444444442"
MISSION_1 = "55555555-5555-4555-8555-555555555551"
API_KEY = "rb_live_" + "A" * 43

APIARIES = {
    "apiaries": [
        {
            "id": APIARY_ID,
            "role": "owner",
            "hiveCount": 2,
            "timezone": "America/Toronto",
            "countryCode": "CA",
            "untrusted": {"name": {"text": "Rucher du lac", "truncated": False}},
        }
    ]
}


def reading(temp: float, hum: float, recorded_at: str, age: int = 5) -> dict:
    return {"temperatureC": temp, "humidityPct": hum, "recordedAt": recorded_at, "ageMinutes": age}


def devices(now_iso: str) -> dict:
    return {
        "gateways": [
            {
                "id": GATEWAY_ID,
                "status": "online",
                "transport": "wifi",
                "lastSeenAt": now_iso,
                "lastSeenMinutesAgo": 3,
                "uploadIntervalMin": 30,
                "poweredOffAt": None,
                "firmwareVersion": "1.4.2",
                "batteryVoltage": 4.05,
                "signal": {"kind": "wifi_rssi_dbm", "value": -61},
                "nodesHeard": 3,
                "untrusted": {"name": {"text": "Passerelle …A1B2", "truncated": False}},
            }
        ],
        "nodes": [
            {
                "id": NODE_A,
                "kind": "ble",
                "usage": "inhive",
                "hive": {"id": HIVE_1, "untrusted": {"name": {"text": "Ruche 1", "truncated": False}}},
                "batteryVoltage": 3.1,
                "lastSeenAt": now_iso,
                "link": "alive",
                "lastRssiDbm": -70,
                "firmwareVersion": "2.0.0",
                "latest": reading(34.5, 60, now_iso),
                "untrusted": {"name": {"text": "Sonde A", "truncated": False}},
            },
            {
                "id": NODE_B,
                "kind": "ble",
                "usage": "inhive",
                "hive": {"id": HIVE_1, "untrusted": {"name": {"text": "Ruche 1", "truncated": False}}},
                "batteryVoltage": 3.0,
                "lastSeenAt": now_iso,
                "link": "alive",
                "lastRssiDbm": -75,
                "latest": reading(33.5, 70, now_iso),
                "untrusted": {"name": {"text": "Sonde B", "truncated": False}},
            },
            {
                "id": NODE_OUT,
                "kind": "ble",
                "usage": "outdoor",
                "hive": None,
                "batteryVoltage": 3.2,
                "lastSeenAt": now_iso,
                "link": "alive",
                "latest": reading(12.0, 80, now_iso),
                "untrusted": {"name": {"text": "Sonde ext", "truncated": False}},
            },
            {
                "id": NODE_UNUSED,
                "kind": "ble",
                "usage": "unused",
                "hive": None,
                "batteryVoltage": 3.2,
                "lastSeenAt": None,
                "link": "absent",
                "latest": None,
                "untrusted": {"name": {"text": "Libre", "truncated": False}},
            },
            {
                "id": TP_NODE,
                "kind": "thirdparty",
                "usage": "inhive",
                "hive": {"id": HIVE_2, "untrusted": {"name": {"text": "Ruche 2", "truncated": False}}},
                "batteryPercent": 88,
                "lastSeenAt": now_iso,
                "link": "alive",
                "lastRssiDbm": -80,
                "latest": None,
                "untrusted": {
                    "name": {"text": "Tiers", "truncated": False},
                    "vendor": {"text": "Acme", "truncated": False},
                },
            },
        ],
        "units": {"temperature": "°C", "humidity": "% RH"},
        "_notice": "ignored",
    }


def missions_page(starts_at: str, next_cursor: str | None = None) -> dict:
    return {
        "missions": [
            {
                "id": MISSION_1,
                "kind": "inspection",
                "status": "todo",
                "priority": "high",
                "startsAt": starts_at,
                "dueAt": None,
                "completedAt": None,
                "estimateMinutes": 90,
                "hiveCount": 2,
                "assigneeCount": 1,
                "assignedToYou": True,
                "untrusted": {"title": {"text": "Visite de printemps", "truncated": False}},
            }
        ],
        "nextCursor": next_cursor,
    }
