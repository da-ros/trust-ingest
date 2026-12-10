"""Tests for timezone display helpers."""

from trustingest.time_display import format_run_time


def test_format_run_time_converts_utc_to_new_york():
    # 20:06 UTC on June 5, 2026 = 16:06 EDT (UTC-4)
    formatted = format_run_time(
        "2026-06-05T20:06:27.614319+00:00",
        timezone="America/New_York",
    )
    assert formatted == "2026-06-05 16:06:27 EDT"
