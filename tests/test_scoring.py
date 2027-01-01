"""Scoring tests, including a reference day.

The reference-day component values below are the worked example the
forecast shows its users in its 'Why this score' panel: 2.7 ft of tide
movement scores 19/20, a 23 mph wind scores -14 against its /12 scale,
a dry day scores 6/6 on rain, steady pressure (+0.9 hPa) scores 2/6,
and a mid-cycle moon scores 4/10. The components must reproduce those
numbers exactly.
"""

import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fishing_forecast import scoring, solunar, tides  # noqa: E402


def test_reference_tide_movement():
    extremes = [
        tides.TideExtreme(datetime(2026, 12, 28, 4, 56), -0.2, "L"),
        tides.TideExtreme(datetime(2026, 12, 28, 11, 10), 2.4, "H"),
        tides.TideExtreme(datetime(2026, 12, 28, 17, 30), -0.1, "L"),
        tides.TideExtreme(datetime(2026, 12, 28, 23, 38), 2.3, "H"),
    ]
    movement = tides.total_movement_ft(extremes)
    assert abs(movement - 2.6) < 0.01  # range of the rounded heights
    assert scoring.score_tide_movement(2.7).points == 19


def test_reference_wind_rain_pressure():
    assert scoring.score_wind(23).points == -14
    assert scoring.score_wind(3).points == 12
    assert scoring.score_rain(0).points == 6
    assert scoring.score_rain(100).points == 0
    assert scoring.score_pressure(0.9).points == 2


def test_reference_moon_phase():
    # Waning gibbous, ~77% lit: age ~19.3 days into the cycle.
    assert scoring.score_moon_phase(0.77, 19.3).points == 4
    # New and full moons score full marks.
    assert scoring.score_moon_phase(0.0, 0.2).points == 10
    assert scoring.score_moon_phase(1.0, 14.9).points == 10


def test_bite_index_bands_and_clamp():
    comps = [scoring.Component("x", 200, 0, "")]
    assert scoring.bite_index(comps).total == 100
    comps = [scoring.Component("x", -200, 0, "")]
    assert scoring.bite_index(comps).total == 0
    # Reference-day shape: 30 + 19 + 18 + 4 - 14 + 6 + 2 = 65 -> Good.
    comps = [
        scoring.Component("Tide movement", 19, 20, ""),
        scoring.Component("Solunar windows", 18, 18, ""),
        scoring.Component("Moon phase", 4, 10, ""),
        scoring.Component("Wind", -14, 12, ""),
        scoring.Component("Rain", 6, 6, ""),
        scoring.Component("Pressure trend", 2, 6, ""),
    ]
    idx = scoring.bite_index(comps)
    assert idx.total == 65 and idx.rating == "Good"


def test_solunar_illumination_known_dates():
    # Full moon 2026-01-03 (a real, checkable full moon).
    full = solunar.illumination(datetime(2026, 1, 3, 12, 0, tzinfo=__import__("datetime").timezone.utc))
    assert full > 0.95
    day = solunar.solunar_day(date(2026, 1, 3), 28.32, -80.61)
    assert day.transit is not None  # the moon transits every day
    majors = day.major_windows()
    assert majors and all((b - a).total_seconds() == 7200 for a, b in majors)


def test_height_at_midpoints():
    extremes = [
        tides.TideExtreme(datetime(2026, 1, 1, 0, 0), 0.0, "L"),
        tides.TideExtreme(datetime(2026, 1, 1, 6, 0), 2.0, "H"),
    ]
    mid = tides.height_at(extremes, datetime(2026, 1, 1, 3, 0))
    assert abs(mid - 1.0) < 0.01  # cosine easing passes through the midpoint
