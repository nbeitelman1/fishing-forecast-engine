"""Scoring tests, including the forecast's reference day.

The reference day is the worked example the forecast shows its users in
its 'Why this score' panel: 2.7 ft of tide movement at a spot whose
typical range is 2.4 ft (+19/20), a major solunar window stacked on
dawn (+18/18), a mid-cycle moon (+4/10), 23 mph wind (-14 against its
/12 scale), a dry day (+6/6), steady pressure (+0.9 hPa, +2/6) — base
30 + 35 = a Bite Index of 65, 'Good'. The tests pin every component so
the model can't drift silently.
"""

import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fishing_forecast import scoring, solunar, tides  # noqa: E402


def test_reference_tide_movement():
    # ratio 2.7/2.4 = 1.125 -> round(4 + (1.125/1.2)*16) = 19
    assert scoring.score_tide_movement(2.7, 2.4).points == 19
    # A dead-flat day still gets the floor of 4; a huge range caps at 20.
    assert scoring.score_tide_movement(0.0, 2.4).points == 4
    assert scoring.score_tide_movement(9.9, 2.4).points == 20


def test_reference_wind_bands():
    assert scoring.score_wind(8).points == 12
    assert scoring.score_wind(12).points == 8
    assert scoring.score_wind(16).points == 3
    assert scoring.score_wind(20).points == -6
    assert scoring.score_wind(23).points == -14  # the reference day


def test_reference_rain_bands():
    assert scoring.score_rain(0).points == 6  # the reference day
    assert scoring.score_rain(30).points == 2
    assert scoring.score_rain(50).points == -4
    assert scoring.score_rain(80).points == -10


def test_reference_pressure_bands():
    assert scoring.score_pressure(0.9).points == 2  # the reference day: steady
    assert scoring.score_pressure(-2.0).points == 6  # easing down: best
    assert scoring.score_pressure(-6.0).points == -6  # dropping hard
    assert scoring.score_pressure(2.0).points == 0
    assert scoring.score_pressure(4.0).points == -5  # post-front climb


def test_reference_moon_phase():
    # Waning gibbous, ~77% lit: phase fraction ~0.65 -> distance 0.15
    # from full -> round((1 - 0.15/0.25) * 10) = 4.
    assert scoring.score_moon_phase(0.65).points == 4
    assert scoring.score_moon_phase(0.0).points == 10  # new
    assert scoring.score_moon_phase(0.5).points == 10  # full
    assert scoring.score_moon_phase(0.25).points == 0  # quarter


def test_reference_day_total():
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
    assert idx.verdict == "Good day — worth the trip."


def test_clamp_and_verdict_bands():
    assert scoring.bite_index([scoring.Component("x", 500, 0, "")]).total == 98
    assert scoring.bite_index([scoring.Component("x", -500, 0, "")]).total == 5
    assert scoring.bite_index([scoring.Component("x", 45, 0, "")]).rating == "Excellent"  # 75
    assert scoring.bite_index([scoring.Component("x", 30, 0, "")]).rating == "Good"  # 60
    assert scoring.bite_index([scoring.Component("x", 15, 0, "")]).rating == "Fair"  # 45
    assert scoring.bite_index([scoring.Component("x", 0, 0, "")]).rating == "Slow"  # 30
    assert scoring.bite_index([scoring.Component("x", -1, 0, "")]).rating == "Tough"  # 29


def test_solunar_illumination_known_dates():
    # Full moon 2026-01-03 (a real, checkable full moon).
    full = solunar.illumination(datetime(2026, 1, 3, 12, 0, tzinfo=timezone.utc))
    assert full > 0.95
    day = solunar.solunar_day(date(2026, 1, 3), 28.32, -80.61)
    assert day.transit is not None  # the moon transits every day
    majors = day.major_windows()
    assert majors and all((b - a).total_seconds() == 7200 for a, b in majors)


def test_tide_range_and_curve():
    extremes = [
        tides.TideExtreme(datetime(2026, 12, 28, 4, 56), -0.2, "L"),
        tides.TideExtreme(datetime(2026, 12, 28, 11, 10), 2.4, "H"),
        tides.TideExtreme(datetime(2026, 12, 28, 17, 30), -0.1, "L"),
        tides.TideExtreme(datetime(2026, 12, 28, 23, 38), 2.3, "H"),
    ]
    assert abs(tides.total_movement_ft(extremes) - 2.6) < 0.01
    mid = tides.height_at(extremes[:2], datetime(2026, 12, 28, 8, 3))
    assert mid is not None and abs(mid - 1.1) < 0.05  # cosine midpoint
