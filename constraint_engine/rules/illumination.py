"""Coarse lunar day/night windows for a spherical-Moon demonstration.

This is intentionally *not* an ephemeris or flight-safety calculation. The
subsolar longitude advances uniformly over a mean synodic month, anchored to
the NASA-published new moon of 2000-01-06 18:15 UT. Solar declination,
libration, eclipses, local terrain shadows, and atmospheric effects are absent.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from math import asin, cos, degrees, radians, sin

from constraint_engine.common import Window


REFERENCE_NEW_MOON = datetime(2000, 1, 6, 18, 15, tzinfo=timezone.utc)
SYNODIC_DAYS = 29.53059


def sunlit_seconds(windows: list[Window], start: datetime, end: datetime) -> float:
    if end <= start:
        return 0.0
    segments = sorted(
        (max(start, window.start), min(end, window.end))
        for window in windows if window.end > start and window.start < end
    )
    total = 0.0
    last = start
    for left, right in segments:
        left = max(left, last)
        if right > left:
            total += (right - left).total_seconds()
            last = right
    return total


def merge_windows(windows: list[Window]) -> list[Window]:
    merged = []
    for window in windows:
        if merged and window.start <= merged[-1].end:
            merged[-1] = Window(merged[-1].start, max(merged[-1].end, window.end))
        else:
            merged.append(window)
    return merged


def intersect_windows(left: list[Window], right: list[Window]) -> list[Window]:
    common = []
    for a in left:
        for b in right:
            start, end = max(a.start, b.start), min(a.end, b.end)
            if end > start:
                common.append(Window(start, end))
    return sorted(common, key=lambda item: item.start)


def approximate_sun_altitude_deg(moment: datetime, latitude_deg: float, longitude_deg: float) -> float:
    if moment.tzinfo is None:
        raise ValueError("moment must include a timezone")
    if not -90 <= latitude_deg <= 90 or not -180 <= longitude_deg <= 180:
        raise ValueError("latitude/longitude outside degree range")
    elapsed = (moment.astimezone(timezone.utc) - REFERENCE_NEW_MOON).total_seconds()
    phase = (elapsed / (SYNODIC_DAYS * 86400)) % 1.0
    # At new moon the Earth-facing reference longitude (0°) is dark; the
    # approximate subsolar point is on the far side (180°).
    subsolar_longitude = 180 + 360 * phase
    cosine_zenith = cos(radians(latitude_deg)) * cos(radians(longitude_deg - subsolar_longitude))
    return degrees(asin(max(-1.0, min(1.0, cosine_zenith))))


def approximate_daylight_windows(
    start: datetime, end: datetime, latitude_deg: float, longitude_deg: float,
    min_sun_altitude_deg: float = 10.0, step_seconds: int = 600,
) -> list[tuple[datetime, datetime]]:
    if start.tzinfo is None or end.tzinfo is None or end <= start:
        raise ValueError("start/end must be ordered timezone-aware timestamps")
    if end - start > timedelta(days=60):
        raise ValueError("Demo lighting horizon is limited to 60 days")
    if not -90 <= min_sun_altitude_deg <= 90 or not 60 <= step_seconds <= 3600:
        raise ValueError("Invalid lighting threshold or sampling step")

    def lit(at: datetime) -> bool:
        return approximate_sun_altitude_deg(at, latitude_deg, longitude_deg) >= min_sun_altitude_deg

    def crossing(left: datetime, right: datetime, left_lit: bool) -> datetime:
        # Refine a sampled transition until the boundary is sub-second.
        for _ in range(20):
            middle = left + (right - left) / 2
            if lit(middle) == left_lit:
                left = middle
            else:
                right = middle
        return right

    windows = []
    cursor = start
    active = lit(cursor)
    opened = start if active else None
    step = timedelta(seconds=step_seconds)
    while cursor < end:
        following = min(cursor + step, end)
        next_active = lit(following)
        if next_active != active:
            edge = crossing(cursor, following, active)
            if active:
                windows.append((opened, edge))
                opened = None
            else:
                opened = edge
            active = next_active
        cursor = following
    if active and opened is not None:
        windows.append((opened, end))
    return windows
