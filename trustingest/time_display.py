"""Timezone-aware formatting for run timestamps."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from trustingest.config import settings


def parse_utc_timestamp(iso_str: str) -> datetime:
    dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def format_run_time(iso_str: str, timezone: str | None = None) -> str:
    """Format a stored UTC timestamp for display in the configured timezone."""
    tz_name = timezone or settings.display_timezone
    local = parse_utc_timestamp(iso_str).astimezone(ZoneInfo(tz_name))
    return local.strftime("%Y-%m-%d %H:%M:%S %Z")
