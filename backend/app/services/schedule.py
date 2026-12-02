"""Posting slots. Profiles hold days and times in the user's local time; slots are stored as UTC instants."""
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def format_slot(slot: datetime, tz: str) -> str:
    """Format a UTC slot instant in the user's local time zone, e.g. 'Tue 1 Dec, 10:30'."""
    try:
        zone = ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError):
        zone = ZoneInfo("UTC")
    local = slot.astimezone(zone)
    return f"{local:%a} {local.day} {local:%b}, {local:%H:%M}"


def check_schedule(days: list, times: list, draft_hours_ahead: int) -> str | None:
    """An error message, or None if the schedule is usable."""
    if not days or any(d not in DAYS for d in days):
        return f"Pick at least one posting day from {', '.join(DAYS)}"
    if not times:
        return "Add at least one posting time like 09:00"
    for t in times:
        try:
            datetime.strptime(t, "%H:%M")
        except (TypeError, ValueError):
            return f"Times must look like 09:00, not {t!r}"
    if not 1 <= draft_hours_ahead <= 168:
        return "Draft ahead must be 1 to 168 hours"
    return None


def upcoming_slots(days: list, times: list, tz: str, now: datetime | None = None, horizon_days: int = 14) -> list[datetime]:
    """Future slots as UTC datetimes, soonest first. Local wall-clock times, so 10:30 stays 10:30 across DST changes."""
    zone = ZoneInfo(tz)
    now = now or datetime.now(UTC)
    local_today = now.astimezone(zone).date()
    out = []
    for d in range(horizon_days + 1):
        day = local_today + timedelta(days=d)
        if DAYS[day.weekday()] in days:
            for t in times:
                slot = datetime.combine(day, time.fromisoformat(t), tzinfo=zone).astimezone(UTC)
                if slot > now:
                    out.append(slot)
    return sorted(out)
