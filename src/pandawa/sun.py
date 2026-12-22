"""Sun, golden hour and blue hour times with no third-party dependencies.

Uses the NOAA solar position approximation (accurate to about a minute for
latitudes below ~65 degrees). Golden hour follows the PhotoPills definition,
also used by the `astral` library: the sun between -4 and +6 degrees elevation.
Blue hour is the sun between -6 and -4 degrees.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone, tzinfo
from typing import Optional, Tuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

Window = Optional[Tuple[datetime, datetime]]

SUNRISE_ELEVATION = -0.833
GOLDEN_TOP = 6.0
GOLDEN_BOTTOM = -4.0
BLUE_BOTTOM = -6.0

_FIXED = {"WIB": 7, "WITA": 8, "WIT": 9}
# Indonesia has no daylight saving, so these work even where the system has no timezone database (Windows).
_INDONESIA_FALLBACK = {"ASIA/JAKARTA": "WIB", "ASIA/PONTIANAK": "WIB", "ASIA/MAKASSAR": "WITA", "ASIA/JAYAPURA": "WIT"}
_OFFSET = re.compile(r"^(?:UTC|GMT)?\s*([+-])(\d{1,2})(?::?(\d{2}))?$", re.IGNORECASE)


def get_tz(name: str) -> tzinfo:
    """Accept an IANA name (Asia/Jakarta), WIB/WITA/WIT, or an offset like +07:00."""
    cleaned = name.strip()
    if cleaned.upper() in _FIXED:
        return timezone(timedelta(hours=_FIXED[cleaned.upper()]), cleaned.upper())
    match = _OFFSET.match(cleaned)
    if match:
        sign = 1 if match.group(1) == "+" else -1
        hours, minutes = int(match.group(2)), int(match.group(3) or 0)
        if hours > 14 or minutes > 59:
            raise ValueError(f"timezone offset {name!r} is out of range (-14:00 to +14:00)")
        delta = timedelta(hours=hours, minutes=minutes)
        return timezone(sign * delta)
    try:
        return ZoneInfo(cleaned)
    except (ZoneInfoNotFoundError, ValueError):
        alias = _INDONESIA_FALLBACK.get(cleaned.upper())
        if alias:
            return get_tz(alias)
        raise ValueError(f"unknown timezone {name!r} (try Asia/Jakarta, WIB, or +07:00)") from None


def _eqtime_decl(day: date) -> Tuple[float, float]:
    """Equation of time (minutes) and solar declination (radians) at local noon."""
    g = 2 * math.pi / 365 * (day.timetuple().tm_yday - 1)
    eqtime = 229.18 * (
        0.000075
        + 0.001868 * math.cos(g)
        - 0.032077 * math.sin(g)
        - 0.014615 * math.cos(2 * g)
        - 0.040849 * math.sin(2 * g)
    )
    decl = (
        0.006918
        - 0.399912 * math.cos(g)
        + 0.070257 * math.sin(g)
        - 0.006758 * math.cos(2 * g)
        + 0.000907 * math.sin(2 * g)
        - 0.002697 * math.cos(3 * g)
        + 0.00148 * math.sin(3 * g)
    )
    return eqtime, decl


def _midnight_utc(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=timezone.utc)


def solar_noon(day: date, lon: float) -> datetime:
    eqtime, _ = _eqtime_decl(day)
    return _midnight_utc(day) + timedelta(minutes=720 - 4 * lon - eqtime)


def time_at_elevation(day: date, lat: float, lon: float, elevation: float, rising: bool) -> Optional[datetime]:
    """UTC time the sun crosses `elevation` degrees, or None if it never does that day."""
    eqtime, decl = _eqtime_decl(day)
    lat_r = math.radians(lat)
    cos_h = (math.sin(math.radians(elevation)) - math.sin(lat_r) * math.sin(decl)) / (
        math.cos(lat_r) * math.cos(decl)
    )
    if cos_h < -1 or cos_h > 1:
        return None
    hour_angle = math.degrees(math.acos(cos_h))
    offset = -hour_angle if rising else hour_angle
    return _midnight_utc(day) + timedelta(minutes=720 - 4 * (lon - offset) - eqtime)


@dataclass
class SunTimes:
    day: date
    tz: tzinfo
    sunrise: Optional[datetime]
    solar_noon: datetime
    sunset: Optional[datetime]
    blue_morning: Window
    golden_morning: Window
    golden_evening: Window
    blue_evening: Window


def _local(moment: Optional[datetime], tz: tzinfo) -> Optional[datetime]:
    return moment.astimezone(tz) if moment else None


def _window(day: date, lat: float, lon: float, start_elev: float, end_elev: float, rising: bool, tz: tzinfo) -> Window:
    start = time_at_elevation(day, lat, lon, start_elev, rising)
    end = time_at_elevation(day, lat, lon, end_elev, rising)
    if start is None or end is None:
        return None
    return start.astimezone(tz), end.astimezone(tz)


def compute(day: date, lat: float, lon: float, tz: tzinfo) -> SunTimes:
    if not -90 <= lat <= 90 or not -180 <= lon <= 180:
        raise ValueError("latitude must be -90..90 and longitude -180..180")
    return SunTimes(
        day=day,
        tz=tz,
        sunrise=_local(time_at_elevation(day, lat, lon, SUNRISE_ELEVATION, True), tz),
        solar_noon=solar_noon(day, lon).astimezone(tz),
        sunset=_local(time_at_elevation(day, lat, lon, SUNRISE_ELEVATION, False), tz),
        blue_morning=_window(day, lat, lon, BLUE_BOTTOM, GOLDEN_BOTTOM, True, tz),
        golden_morning=_window(day, lat, lon, GOLDEN_BOTTOM, GOLDEN_TOP, True, tz),
        golden_evening=_window(day, lat, lon, GOLDEN_TOP, GOLDEN_BOTTOM, False, tz),
        blue_evening=_window(day, lat, lon, GOLDEN_BOTTOM, BLUE_BOTTOM, False, tz),
    )
