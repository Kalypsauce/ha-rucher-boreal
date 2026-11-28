"""Calendar: the missions of each apiary (today - 7 days .. today + 60 days), read from the coordinator cache."""

from __future__ import annotations

from datetime import date, datetime, tzinfo

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import RucherBorealConfigEntry, RucherBorealCoordinator
from .entity import ApiaryEntity, async_setup_dynamic
from .logic import apiary_tz, format_mission_description, mission_event_times
from .models import Mission

PARALLEL_UPDATES = 0


def _as_datetime(value: date | datetime) -> datetime:
    """Comparable datetime of an event bound (all-day events carry plain dates)."""
    if isinstance(value, datetime):
        return value
    return dt_util.start_of_local_day(value)


class MissionsCalendar(ApiaryEntity, CalendarEntity):
    """Missions of one apiary as calendar events (cancelled missions excluded)."""

    _attr_translation_key = "missions"
    _attr_icon = "mdi:calendar-check"

    def __init__(self, coordinator: RucherBorealCoordinator, apiary_id: str) -> None:
        super().__init__(coordinator, apiary_id)
        self._attr_unique_id = f"{apiary_id}_missions_calendar"

    def _events(self) -> list[CalendarEvent]:
        apiary = self._apiary
        if apiary is None:
            return []
        tz = apiary_tz(apiary.info.timezone)
        language = self.hass.config.language if self.hass else "fr"
        events: list[CalendarEvent] = []
        for mission in apiary.missions:
            event = self._to_event(mission, tz, language)
            if event is not None:
                events.append(event)
        events.sort(key=lambda e: _as_datetime(e.start))
        return events

    @staticmethod
    def _to_event(mission: Mission, tz: tzinfo, language: str) -> CalendarEvent | None:
        if mission.status == "cancelled":
            return None
        times = mission_event_times(mission, tz)
        if times is None:
            return None
        return CalendarEvent(
            start=times.start,
            end=times.end,
            summary=mission.title,
            description=format_mission_description(mission, language),
            uid=mission.id,
        )

    @property
    def event(self) -> CalendarEvent | None:
        """Current or next mission."""
        now = dt_util.now()
        for event in self._events():
            if _as_datetime(event.end) > now:
                return event
        return None

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Events overlapping [start_date, end_date) among the cached window (no extra API call)."""
        return [
            event
            for event in self._events()
            if _as_datetime(event.start) < end_date and _as_datetime(event.end) > start_date
        ]


def _build(coordinator: RucherBorealCoordinator) -> list[Entity]:
    data = coordinator.data
    if data is None:
        return []
    return [MissionsCalendar(coordinator, apiary_id) for apiary_id, a in data.apiaries.items() if a.missions_enabled]


async def async_setup_entry(
    hass: HomeAssistant, entry: RucherBorealConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Set up one missions calendar per apiary."""
    async_setup_dynamic(entry, async_add_entities, _build)
