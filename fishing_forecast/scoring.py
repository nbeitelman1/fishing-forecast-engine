"""The Bite Index — how the forecast scores a fishing day.

The index is a heuristic over real inputs (it is not a guarantee; the
fish make their own decisions). It starts from a base of 30 and adds six
scored components, then clamps to 0-100:

    Tide movement    +0..20   Total vertical tide movement for the day.
                              More moving water = more feeding current.
    Solunar windows  +0..18   Best when a major solunar window stacks
                              on dawn or dusk.
    Moon phase       +0..10   Strongest near new and full moons, weakest
                              near the quarters.
    Wind             -15..+12 Scored out of 12, but strong wind subtracts:
                              a day that is dangerous on open water should
                              drag the whole index down, not just score 0.
    Rain             +0..6    Dry days score full marks.
    Pressure trend   +0..6    Steady or gently rising pressure scores
                              best; a sharp fall (front arriving) scores 0.

Ratings: 80+ Excellent, 65+ Good, 45+ Fair, 25+ Slow, below 25 Poor.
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
    (80, "Excellent", "Excellent day — drop everything and go."),
    (65, "Good", "Good day — worth the trip."),
    (45, "Fair", "Fair day — fishable, pick your window carefully."),
    (25, "Slow", "Slow day — the odds are against you."),
    (0, "Poor", "Poor day — a good day to rig tackle instead."),
]


def score_tide_movement(movement_ft: float) -> Component:
    points = round(min(20.0, movement_ft * 7.0))
    return Component(
        "Tide movement", points, 20,
        f"{movement_ft:.1f} ft of tide movement",
    )


def score_solunar(major_windows, minor_windows, dawn: datetime | None,
                  dusk: datetime | None) -> Component:
    """Full marks when a major window overlaps dawn or dusk twilight."""

    def overlaps(window, moment, pad=timedelta(hours=1)) -> bool:
        if moment is None:
            return False
        return window[0] - pad <= moment <= window[1] + pad

    major_prime = any(overlaps(w, dawn) or overlaps(w, dusk) for w in major_windows)
    minor_prime = any(overlaps(w, dawn) or overlaps(w, dusk) for w in minor_windows)
    if major_prime:
        points = 18
        detail = "A major solunar window stacks on dawn or dusk"
    elif major_windows:
        points = 12
        detail = "Major solunar windows fall mid-day"
    elif minor_prime:
        points = 10
        detail = "A minor solunar window stacks on dawn or dusk"
    elif minor_windows:
        points = 6
        detail = "Only minor solunar windows today"
    else:
        points = 3
        detail = "No usable solunar windows today"
    return Component("Solunar windows", points, 18, detail)


def score_moon_phase(illumination: float, age_days: float) -> Component:
    """Peaks at new and full moon; the quarters are the dead spots."""
    from .solunar import SYNODIC_DAYS

    dist = min(age_days, abs(age_days - SYNODIC_DAYS / 2.0), SYNODIC_DAYS - age_days)
    points = round(10.0 * max(0.0, 1.0 - dist / (SYNODIC_DAYS / 4.0)))
    if dist < 1.5:
        detail = "Near new or full moon — strongest solunar pull"
    elif dist > 5.5:
        detail = "Near the quarter moon — weakest solunar pull"
    else:
        detail = "Mid-cycle moon — weaker solunar pull"
    return Component("Moon phase", points, 10, detail)


def score_wind(max_wind_mph: float) -> Component:
    points = max(-15, min(12, round(12.0 - max(0.0, max_wind_mph - 4.0) * 1.35)))
    if max_wind_mph >= 20:
        detail = f"Blowing {max_wind_mph:.0f} mph — a day to stay off open water"
    elif max_wind_mph >= 12:
        detail = f"Wind {max_wind_mph:.0f} mph — choppy, fish protected water"
    else:
        detail = f"Wind {max_wind_mph:.0f} mph — comfortable on the water"
    return Component("Wind", points, 12, detail)


def score_rain(max_rain_chance_pct: float) -> Component:
    points = round(6.0 * (1.0 - max_rain_chance_pct / 100.0))
    return Component(
        "Rain", points, 6,
        f"Rain chance {max_rain_chance_pct:.0f}%" + (" — dry day" if max_rain_chance_pct < 10 else ""),
    )


def score_pressure(trend_hpa: float) -> Component:
    if trend_hpa < -5.0:
        points, label = 0, "falling fast"
    elif trend_hpa < -1.0:
        points, label = 3, "falling"
    elif trend_hpa <= 1.0:
        points, label = 2, "steady"
    elif trend_hpa <= 3.0:
        points, label = 4, "rising gently"
    else:
        points, label = 5, "rising"
    return Component(
        "Pressure trend", points, 6,
        f"Pressure {label} ({trend_hpa:+.1f} hPa)",
    )


def bite_index(components: list[Component]) -> BiteIndex:
    total = int(round(BASE_SCORE + sum(c.points for c in components)))
    total = max(0, min(100, total))
    for threshold, rating, verdict in VERDICTS:
        if total >= threshold:
            return BiteIndex(total=total, rating=rating, verdict=verdict, components=components)
    return BiteIndex(total=total, rating="Poor", verdict=VERDICTS[-1][2], components=components)


def rank_windows(tide_windows, major_windows, minor_windows,
                 dawn: datetime | None, dusk: datetime | None) -> list[dict]:
    """Rank the day's fishing windows: tide turns and solunar periods,
    boosted when they stack on each other or on dawn/dusk."""
    candidates = []
    for start, end, label in tide_windows:
        candidates.append({"start": start, "end": end, "label": label, "kind": "tide", "score": 3.0})
    for start, end in major_windows:
        candidates.append({"start": start, "end": end, "label": "Major solunar window",
                           "kind": "major", "score": 3.0,
                           "note": "Moon overhead or underfoot — peak solunar activity"})
    for start, end in minor_windows:
        candidates.append({"start": start, "end": end, "label": "Minor solunar window",
                           "kind": "minor", "score": 2.0,
                           "note": "Moonrise or moonset — a shorter feeding bump"})
    for cand in candidates:
        for moment, name in ((dawn, "dawn"), (dusk, "dusk")):
            if moment is not None and cand["start"] <= moment <= cand["end"]:
                cand["score"] += 2.0
                cand["note"] = cand.get("note", "") + f" Stacks on {name}."
        for other in candidates:
            if other is not cand and other["start"] < cand["end"] and cand["start"] < other["end"]:
                cand["score"] += 0.5  # stacking with another window type
        if cand["kind"] == "tide" and "note" not in cand:
            cand["note"] = "Current starts moving after the turn — fish move up to feed"
    candidates.sort(key=lambda c: (-c["score"], c["start"]))
    return candidates
