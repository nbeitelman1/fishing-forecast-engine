"""Tide predictions from NOAA CO-OPS, plus curve smoothing.

NOAA's CO-OPS API (api.tidesandcurrents.noaa.gov) is public and needs no
key. We fetch the day's predicted high/low extrema and smooth the curve
between them with cosine interpolation — the standard way to render a
plausible tide curve from extrema alone, and what the forecast displays.

All heights are in feet (the API is asked for english units).
"""

from __future__ import annotations

import json
import math
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta

NOAA_URL = "https://api.tidesandcurrents.noaa.gov/api/prod/datagetter"


@dataclass
class TideExtreme:
    when: datetime  # naive local time
    height_ft: float
    kind: str  # "H" or "L"


def fetch_tide_extremes(station_id: str, day: date, timeout: int = 30) -> list[TideExtreme]:
    """Fetch predicted high/low tides for one day from NOAA CO-OPS."""
    params = {
        "product": "predictions",
        "application": "fishing-forecast-engine",
        "begin_date": day.strftime("%Y%m%d"),
        "end_date": day.strftime("%Y%m%d"),
        "datum": "MLLW",
        "station": station_id,
        "time_zone": "lst_ldt",
        "units": "english",
        "interval": "hilo",
        "format": "json",
    }
    url = NOAA_URL + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "fishing-forecast-engine/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.load(resp)
    extremes = []
    for row in payload.get("predictions", []):
        extremes.append(
            TideExtreme(
                when=datetime.strptime(row["t"], "%Y-%m-%d %H:%M"),
                height_ft=float(row["v"]),
                kind=row["type"],
            )
        )
    return sorted(extremes, key=lambda e: e.when)


def total_movement_ft(extremes: list[TideExtreme]) -> float:
    """The day's total tide movement: the vertical range between the
    day's highest high and lowest low (the forecast's 'total movement
    today'). Bigger range = stronger currents pushing water — and bait —
    around."""
    if len(extremes) < 2:
        return 0.0
    heights = [e.height_ft for e in extremes]
    return max(heights) - min(heights)


def height_at(extremes: list[TideExtreme], moment: datetime) -> float | None:
    """Smoothed tide height at a moment, cosine-interpolated between the
    bracketing extrema. None when the moment is outside the extrema."""
    if len(extremes) < 2:
        return None
    for a, b in zip(extremes, extremes[1:]):
        if a.when <= moment <= b.when:
            span = (b.when - a.when).total_seconds()
            if span <= 0:
                return a.height_ft
            frac = (moment - a.when).total_seconds() / span
            # Cosine easing: flat at the extrema, steepest mid-leg — the
            # classic rule-of-twelfths shape.
            eased = (1.0 - math.cos(math.pi * frac)) / 2.0
            return a.height_ft + (b.height_ft - a.height_ft) * eased
    return None


def tide_turn_windows(extremes: list[TideExtreme]) -> list[tuple[datetime, datetime, str]]:
    """Fishing windows around each tide turn: an hour before the turn
    through two hours after it, while the new current gets moving."""
    out = []
    for ex in extremes:
        label = "low tide turn" if ex.kind == "L" else "high tide turn"
        out.append((ex.when - timedelta(hours=1), ex.when + timedelta(hours=2), label))
    return out
