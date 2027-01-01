"""The Bite Index — how the forecast scores a fishing day.

The index is a transparent heuristic over real inputs (not a guarantee;
the fish make their own decisions). It starts from a base of 30, adds
six scored components, and clamps the result to 5-98 — never a perfect
100 or an absolute zero, because no day is either.

    Tide movement    +4..20   The day's tidal range, normalized against
                              the location's typical range. More moving
                              water = more feeding current.
    Solunar windows  +4..18   Full marks when a major solunar window
                              stacks on dawn or dusk.
    Moon phase       +0..10   Strongest at new and full moon, weakest
                              at the quarters.
    Wind             -14..+12 Banded. Strong wind goes negative: a day
                              that is dangerous on open water drags the
                              whole index down, not just to zero.
    Rain             -10..+6  Banded. A soaking day goes negative too.
    Pressure trend   -6..+6   Best when pressure eases down gently
                              (fish often feed ahead of a front); steady
                              is fine; a hard drop or a hard post-front
                              climb both hurt.

Ratings: 75+ Excellent, 60+ Good, 45+ Fair, 30+ Slow, below 30 Tough.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

BASE_SCORE = 30


@dataclass
class Component:
    name: str
    points: float
    maximum: float
    detail: str


@dataclass
class BiteIndex:
    total: int
    rating: str
    verdict: str
    components: list[Component] = field(default_factory=list)


VERDICTS = [
    (75, "Excellent", "Go. This is one of the better days on the board."),
    (60, "Good", "Good day — worth the trip."),
    (45, "Fair", "Fishable. Work the windows and the moving water."),
    (30, "Slow", "Slow on paper — go if you just want to be out there."),
    (0, "Tough", "Tough conditions. A dock-and-coffee day for most."),
]


def _clamp(v: float, lo: float, hi: float) -> float:
    return min(hi, max(lo, v))


def score_tide_movement(range_ft: float, typical_range_ft: float) -> Component:
    """Range normalized by the station's typical range: a 2.6 ft day at
    a spot that normally moves 2.4 ft is a strong tide day."""
    ratio = _clamp(range_ft / typical_range_ft, 0.0, 1.2) if typical_range_ft > 0 else 0.0
    points = round(4 + (ratio / 1.2) * 16)
    return Component(
        "Tide movement", points, 20,
        f"{range_ft:.1f} ft of tide movement",
    )


def score_solunar(major_windows, minor_windows, dawn: datetime | None,
                  dusk: datetime | None) -> Component:
    """Dawn/dusk are judged with a ±90-minute band around sunrise/sunset."""

    def hits(window, moment) -> bool:
        if moment is None:
            return False
        return window[0] < moment + timedelta(minutes=90) and moment - timedelta(minutes=90) < window[1]

    def in_daylight(window) -> bool:
        if dawn is None or dusk is None:
            return False
        return window[0] < dusk and dawn < window[1]

    if any(hits(w, dawn) or hits(w, dusk) for w in major_windows):
        points, detail = 18, "A major solunar window stacks on dawn or dusk"
    elif any(in_daylight(w) for w in major_windows):
        points, detail = 12, "A major solunar window falls in daylight"
    elif any(hits(w, dawn) or hits(w, dusk) for w in minor_windows):
        points, detail = 9, "A minor window stacks on dawn or dusk"
    else:
        points, detail = 4, "No major window in daylight"
    return Component("Solunar windows", points, 18, detail)


def score_moon_phase(phase_frac: float) -> Component:
    """phase_frac: 0 = new moon, 0.5 = full moon. Peaks at both ends."""
    dist = min(abs(phase_frac), abs(phase_frac - 0.5), abs(phase_frac - 1.0))
    points = round(_clamp(1.0 - dist / 0.25, 0.0, 1.0) * 10)
    if dist < 0.06:
        detail = "Right on a new/full moon — strongest solunar pull"
    elif dist < 0.15:
        detail = "A few days off a new/full moon"
    else:
        detail = "Mid-cycle moon — weaker solunar pull"
    return Component("Moon phase", points, 10, detail)


def score_wind(max_wind_mph: float) -> Component:
    w = max_wind_mph
    if w <= 8:
        points, detail = 12, f"Light wind, max {w:.0f} mph"
    elif w <= 12:
        points, detail = 8, f"Moderate wind, max {w:.0f} mph"
    elif w <= 16:
        points, detail = 3, f"Breezy, max {w:.0f} mph — workable inshore"
    elif w <= 20:
        points, detail = -6, f"Stiff wind, max {w:.0f} mph — tough casting"
    else:
        points, detail = -14, f"Blowing {w:.0f} mph — a day to stay off open water"
    return Component("Wind", points, 12, detail)


def score_rain(max_rain_chance_pct: float) -> Component:
    r = max_rain_chance_pct
    if r <= 10:
        points, detail = 6, f"Rain chance {r:.0f}% — dry day"
    elif r <= 30:
        points, detail = 2, f"Rain chance {r:.0f}%"
    elif r <= 50:
        points, detail = -4, f"Rain chance {r:.0f}% — expect interruptions"
    else:
        points, detail = -10, f"Rain chance {r:.0f}% — wet day"
    return Component("Rain", points, 6, detail)


def score_pressure(trend_hpa: float) -> Component:
    """Trend across the fishing day (evening minus morning pressure)."""
    t = trend_hpa
    if t < -5:
        points, detail = -6, f"Pressure dropping hard ({t:+.1f} hPa) — front moving through"
    elif t <= -0.5:
        points, detail = 6, f"Pressure easing down ({t:+.1f} hPa) — fish often feed ahead of a front"
    elif t <= 1.5:
        points, detail = 2, f"Pressure steady ({t:+.1f} hPa)"
    elif t <= 3:
        points, detail = 0, f"Pressure rising ({t:+.1f} hPa)"
    else:
        points, detail = -5, f"Pressure climbing hard ({t:+.1f} hPa) — post-front lockjaw is common"
    return Component("Pressure trend", points, 6, detail)


def bite_index(components: list[Component]) -> BiteIndex:
    total = int(round(BASE_SCORE + sum(c.points for c in components)))
    total = int(_clamp(total, 5, 98))
    for threshold, rating, verdict in VERDICTS:
        if total >= threshold:
            return BiteIndex(total=total, rating=rating, verdict=verdict, components=components)
    return BiteIndex(total=total, rating="Tough", verdict=VERDICTS[-1][2], components=components)


def rank_windows(tide_windows, major_windows, minor_windows,
                 dawn: datetime | None, dusk: datetime | None) -> list[dict]:
    """Rank the day's fishing windows the way the forecast does: majors
    start at 40, tide turns and minors at 25, dawn/dusk windows at 15,
    with bonuses for stacking (+20 over a major, +15 over a tide turn or
    a dawn/dusk window). The top three non-overlapping windows win and
    are presented chronologically."""
    cands: list[dict] = []
    for start, end in major_windows:
        cands.append({"start": start, "end": end, "label": "Major solunar window",
                      "note": "Moon overhead or underfoot — peak solunar activity", "score": 40.0})
    for start, end in minor_windows:
        cands.append({"start": start, "end": end, "label": "Minor solunar window",
                      "note": "Moonrise or moonset — a shorter feeding bump", "score": 25.0})
    for start, end, label in tide_windows:
        note = ("Current starts falling after the high — bait gets pushed off the flats"
                if "High" in label else
                "Current starts flooding after the low — fish move up to feed")
        cands.append({"start": start, "end": end, "label": label, "note": note, "score": 25.0})
    if dawn is not None:
        cands.append({"start": dawn - timedelta(minutes=30), "end": dawn + timedelta(hours=2),
                      "label": "Dawn window", "note": "First light, low light on the water", "score": 15.0})
    if dusk is not None:
        cands.append({"start": dusk - timedelta(hours=2), "end": dusk + timedelta(minutes=30),
                      "label": "Dusk window", "note": "Last light — a classic topwater hour", "score": 15.0})

    def overlaps(a, b) -> bool:
        return a["start"] < b["end"] and b["start"] < a["end"]

    for cand in cands:
        for other in cands:
            if other is cand or not overlaps(cand, other):
                continue
            if "Major" in other["label"]:
                cand["score"] += 20
            elif "tide turn" in other["label"] or other["label"] in ("Dawn window", "Dusk window"):
                cand["score"] += 15

    picked: list[dict] = []
    for cand in sorted(cands, key=lambda c: -c["score"]):
        if len(picked) >= 3:
            break
        if any(overlaps(cand, p) for p in picked):
            continue
        picked.append(cand)
    return sorted(picked, key=lambda c: c["start"])
