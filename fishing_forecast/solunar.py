"""Solunar calculations: moon phase, illumination, and feeding windows.

Implements the classic solunar model used by the forecast:

- **Major periods** (~2 hours) are centered on moon transit (moon overhead)
  and anti-transit (moon underfoot).
- **Minor periods** (~1 hour) are centered on moonrise and moonset.
- **Illumination** follows the synodic cycle (29.530588853 days) from a
  known new-moon epoch.

Transit / rise / set times are computed with a low-precision lunar model
(mean elements + the largest periodic corrections). Treat window edges as
approximate — that is inherent to solunar forecasting, and the forecast
says so wherever it displays them.

Standard library only.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone

SYNODIC_DAYS = 29.530588853
# New moon: 2000-01-06 18:14 UTC (a well-known reference epoch).
NEW_MOON_EPOCH = datetime(2000, 1, 6, 18, 14, tzinfo=timezone.utc)


def moon_age_days(moment: datetime) -> float:
    """Days since the most recent new moon."""
    delta = (moment - NEW_MOON_EPOCH).total_seconds() / 86400.0
    return delta % SYNODIC_DAYS


def illumination(moment: datetime) -> float:
    """Fraction of the moon's disc lit, 0.0 (new) to 1.0 (full)."""
    age = moon_age_days(moment)
    return (1.0 - math.cos(2.0 * math.pi * age / SYNODIC_DAYS)) / 2.0


def phase_name(moment: datetime) -> str:
    age = moon_age_days(moment)
    illum = illumination(moment)
    names = [
        (1.0, "New Moon"),
        (6.4, "Waxing Crescent"),
        (8.4, "First Quarter"),
        (13.8, "Waxing Gibbous"),
        (15.8, "Full Moon"),
        (22.1, "Waning Gibbous"),
        (23.1, "Last Quarter"),
        (28.5, "Waning Crescent"),
    ]
    for limit, name in names:
        if age < limit:
            return name
    return "New Moon" if illum < 0.5 else "Waning Crescent"


def _julian_day(moment: datetime) -> float:
    return moment.timestamp() / 86400.0 + 2440587.5


def _moon_ra_deg(moment: datetime) -> float:
    """Approximate geocentric right ascension of the moon, in degrees.

    Mean longitude + the two largest periodic terms (evection and the
    variation), projected onto the ecliptic. Good to roughly a degree,
    which is ~4 minutes of transit time — plenty for solunar windows.
    """
    d = _julian_day(moment) - 2451545.0  # days since J2000.0
    mean_long = (218.316 + 13.176396 * d) % 360.0
    mean_anom = (134.963 + 13.064993 * d) % 360.0
    mean_sun_anom = (357.529 + 0.98560028 * d) % 360.0
    lon = (
        mean_long
        + 6.289 * math.sin(math.radians(mean_anom))
        + 1.274 * math.sin(math.radians(2.0 * (mean_long - (357.529 + 0.98560028 * d + 280.466) % 360.0) - mean_anom))
        + 0.658 * math.sin(math.radians(2.0 * (mean_long - (280.466 + 0.98560028 * d) % 360.0)))
        - 0.186 * math.sin(math.radians(mean_sun_anom))
    )
    # Ecliptic longitude -> right ascension (obliquity 23.44 deg, moon's
    # ecliptic latitude ignored at this precision).
    eps = math.radians(23.44)
    lam = math.radians(lon % 360.0)
    ra = math.degrees(math.atan2(math.cos(eps) * math.sin(lam), math.cos(lam))) % 360.0
    return ra


def _gmst_deg(moment: datetime) -> float:
    d = _julian_day(moment) - 2451545.0
    return (280.46061837 + 360.98564736629 * d) % 360.0


def _hour_angle_deg(moment: datetime, longitude_deg: float) -> float:
    return (_gmst_deg(moment) + longitude_deg - _moon_ra_deg(moment) + 180.0) % 360.0 - 180.0


def _find_crossing(day: date, longitude_deg: float, target_ha: float) -> datetime | None:
    """Find when the moon's hour angle crosses target_ha on a UTC day.

    Scans at 5-minute steps and refines by bisection. Returns None if the
    event does not occur that day (possible for moonrise/moonset).
    """
    start = datetime.combine(day, time(0, 0), tzinfo=timezone.utc)
    prev_t = start
    prev_ha = _hour_angle_deg(prev_t, longitude_deg)

    def wrapped_diff(a: float, b: float) -> float:
        return (a - b + 180.0) % 360.0 - 180.0

    for step in range(1, 289):
        t = start + timedelta(minutes=5 * step)
        ha = _hour_angle_deg(t, longitude_deg)
        if wrapped_diff(ha, target_ha) == 0.0:
            return t
        if wrapped_diff(prev_ha, target_ha) < 0 <= wrapped_diff(ha, target_ha) and abs(wrapped_diff(ha, prev_ha)) < 30:
            lo, hi = prev_t, t
            for _ in range(40):
                mid = lo + (hi - lo) / 2
                if wrapped_diff(_hour_angle_deg(mid, longitude_deg), target_ha) < 0:
                    lo = mid
                else:
                    hi = mid
            return hi
        prev_t, prev_ha = t, ha
    return None


@dataclass
class SolunarDay:
    transit: datetime | None        # moon overhead (major period center)
    anti_transit: datetime | None   # moon underfoot (major period center)
    moonrise: datetime | None
    moonset: datetime | None
    illumination: float
    phase: str

    def major_windows(self) -> list[tuple[datetime, datetime]]:
        out = []
        for center in (self.transit, self.anti_transit):
            if center is not None:
                out.append((center - timedelta(hours=1), center + timedelta(hours=1)))
        return sorted(out)

    def minor_windows(self) -> list[tuple[datetime, datetime]]:
        out = []
        for center in (self.moonrise, self.moonset):
            if center is not None:
                out.append((center - timedelta(minutes=30), center + timedelta(minutes=30)))
        return sorted(out)


def solunar_day(day: date, latitude_deg: float, longitude_deg: float) -> SolunarDay:
    """Compute the solunar events for one local date.

    Rise/set use a standard -0.583 degree horizon for the moon's upper
    limb. Events are searched in UTC and returned in UTC; callers convert
    to local time for display.
    """
    midday = datetime.combine(day, time(12, 0), tzinfo=timezone.utc)
    transit = _find_crossing(day, longitude_deg, 0.0)
    anti = _find_crossing(day, longitude_deg, 180.0)

    # Horizon hour angle for rise/set.
    lat = math.radians(latitude_deg)
    horizon = math.radians(-0.583)
    # Declination is roughly constant across the day at this precision;
    # estimate it from the midday ecliptic position.
    d = _julian_day(midday) - 2451545.0
    mean_long = (218.316 + 13.176396 * d) % 360.0
    eps = math.radians(23.44)
    decl = math.asin(math.sin(eps) * math.sin(math.radians(mean_long)))
    cos_ha = (math.sin(horizon) - math.sin(lat) * math.sin(decl)) / (
        math.cos(lat) * math.cos(decl)
    )
    moonrise = moonset = None
    if -1.0 <= cos_ha <= 1.0:
        ha_deg = math.degrees(math.acos(cos_ha))
        moonrise = _find_crossing(day, longitude_deg, -ha_deg)
        moonset = _find_crossing(day, longitude_deg, ha_deg)

    return SolunarDay(
        transit=transit,
        anti_transit=anti,
        moonrise=moonrise,
        moonset=moonset,
        illumination=illumination(midday),
        phase=phase_name(midday),
    )
