"""Forecast assembly + command line.

Live mode pulls NOAA tides and Open-Meteo weather for the configured
location and computes solunar windows locally. Sample mode
(`--sample data/sample_day.json`) runs the exact same scoring pipeline
on a bundled synthetic day so the engine can be tried offline.

Usage:
    python -m fishing_forecast.forecast [--config config.json] [--date YYYY-MM-DD]
    python -m fishing_forecast.forecast --sample data/sample_day.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import scoring, solunar, tides, weather


def load_config(path: str | None) -> dict:
    cfg = {
        "location_name": os.environ.get("FORECAST_LOCATION_NAME", "Cocoa Beach, FL"),
        "latitude": float(os.environ.get("FORECAST_LATITUDE", "28.32")),
        "longitude": float(os.environ.get("FORECAST_LONGITUDE", "-80.61")),
        "noaa_station": os.environ.get("NOAA_STATION_ID", "8721604"),
        "typical_range_ft": float(os.environ.get("FORECAST_TYPICAL_RANGE_FT", "2.5")),
        "timezone": os.environ.get("FORECAST_TIMEZONE", "America/New_York"),
    }
    if path:
        with open(path) as fh:
            cfg.update(json.load(fh))
    return cfg


def _fmt(dt: datetime | None) -> str:
    return dt.strftime("%-I:%M %p") if dt else "—"


def build_forecast(cfg: dict, day: date, sample: dict | None = None) -> dict:
    tz = ZoneInfo(cfg["timezone"])
    lat, lon = float(cfg["latitude"]), float(cfg["longitude"])

    if sample:
        extremes = [
            tides.TideExtreme(
                when=datetime.combine(day, time.fromisoformat(e["time"])),
                height_ft=float(e["height_ft"]),
                kind=e["kind"],
            )
            for e in sample["tides"]
        ]
        day_weather = weather.DayWeather(
            max_wind_mph=float(sample["weather"]["max_wind_mph"]),
            max_gust_mph=float(sample["weather"].get("max_gust_mph", sample["weather"]["max_wind_mph"])),
            max_rain_chance_pct=float(sample["weather"]["max_rain_chance_pct"]),
            pressure_start_hpa=float(sample["weather"]["pressure_start_hpa"]),
            pressure_end_hpa=float(sample["weather"]["pressure_end_hpa"]),
            sunrise=datetime.combine(day, time.fromisoformat(sample["weather"]["sunrise"])),
            sunset=datetime.combine(day, time.fromisoformat(sample["weather"]["sunset"])),
        )
    else:
        extremes = tides.fetch_tide_extremes(cfg["noaa_station"], day)
        day_weather = weather.fetch_weather(lat, lon, day, cfg["timezone"])

    sol = solunar.solunar_day(day, lat, lon)

    def to_local(dt: datetime | None) -> datetime | None:
        if dt is None:
            return None
        return dt.astimezone(tz).replace(tzinfo=None)

    major = [(to_local(a), to_local(b)) for a, b in sol.major_windows()]
    minor = [(to_local(a), to_local(b)) for a, b in sol.minor_windows()]
    major = [(a, b) for a, b in major if a.date() == day or b.date() == day]
    minor = [(a, b) for a, b in minor if a.date() == day or b.date() == day]

    dawn = day_weather.sunrise.replace(tzinfo=None) if day_weather.sunrise else None
    dusk = day_weather.sunset.replace(tzinfo=None) if day_weather.sunset else None

    movement = tides.total_movement_ft(extremes)
    midday_utc = datetime.combine(day, time(12, 0), tzinfo=timezone.utc)
    phase_frac = solunar.moon_age_days(midday_utc) / solunar.SYNODIC_DAYS
    components = [
        scoring.score_tide_movement(movement, float(cfg.get("typical_range_ft", 2.5))),
        scoring.score_solunar(major, minor, dawn, dusk),
        scoring.score_moon_phase(phase_frac),
        scoring.score_wind(day_weather.max_wind_mph),
        scoring.score_rain(day_weather.max_rain_chance_pct),
        scoring.score_pressure(day_weather.pressure_trend_hpa),
    ]
    index = scoring.bite_index(components)
    windows = scoring.rank_windows(tides.tide_turn_windows(extremes), major, minor, dawn, dusk)

    return {
        "location": cfg["location_name"],
        "date": day.isoformat(),
        "bite_index": index.total,
        "rating": index.rating,
        "verdict": index.verdict,
        "components": [
            {"name": c.name, "points": c.points, "max": c.maximum, "detail": c.detail}
            for c in components
        ],
        "tides": [
            {"time": e.when.isoformat(), "height_ft": e.height_ft, "kind": e.kind}
            for e in extremes
        ],
        "tide_movement_ft": round(movement, 1),
        "moon": {
            "phase": sol.phase,
            "illumination_pct": round(sol.illumination * 100),
            "moonrise": _fmt(to_local(sol.moonrise)),
            "moonset": _fmt(to_local(sol.moonset)),
        },
        "weather": {
            "max_wind_mph": day_weather.max_wind_mph,
            "max_rain_chance_pct": day_weather.max_rain_chance_pct,
            "pressure_trend_hpa": round(day_weather.pressure_trend_hpa, 1),
            "sunrise": _fmt(dawn),
            "sunset": _fmt(dusk),
        },
        "best_windows": [
            {
                "start": w["start"].isoformat(),
                "end": w["end"].isoformat(),
                "label": w["label"],
                "note": w.get("note", ""),
            }
            for w in windows[:3]
        ],
    }


def render_text(fc: dict) -> str:
    lines = [
        f"{fc['location']} — {fc['date']}",
        f"BITE INDEX {fc['bite_index']} · {fc['rating']}",
        fc["verdict"],
        "",
        "Best windows:",
    ]
    for i, w in enumerate(fc["best_windows"], 1):
        start = datetime.fromisoformat(w["start"]).strftime("%-I:%M %p")
        end = datetime.fromisoformat(w["end"]).strftime("%-I:%M %p")
        lines.append(f"  #{i} {start} – {end} · {w['label']}")
        if w["note"]:
            lines.append(f"      {w['note']}")
    lines += ["", "Why this score:"]
    for c in fc["components"]:
        sign = "+" if c["points"] >= 0 else ""
        lines.append(f"  {c['name']:<16} {sign}{c['points']:.0f} / {c['max']:.0f}  {c['detail']}")
    m = fc["moon"]
    lines += [
        "",
        f"Moon: {m['phase']} · {m['illumination_pct']}% lit · rise {m['moonrise']} · set {m['moonset']}",
        f"Tide movement today: {fc['tide_movement_ft']} ft · "
        f"Wind max {fc['weather']['max_wind_mph']:.0f} mph · Rain {fc['weather']['max_rain_chance_pct']:.0f}%",
        "",
        "Tides: NOAA CO-OPS predictions. Weather: Open-Meteo. Moon and solunar",
        "windows are computed estimates; the bite index is a heuristic over",
        "those real inputs, not a guarantee — the fish make their own decisions.",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="fishing-forecast", description=__doc__)
    parser.add_argument("--config", help="Path to a config JSON file")
    parser.add_argument("--date", help="Forecast date, YYYY-MM-DD (default: today)")
    parser.add_argument("--sample", help="Run on a bundled sample day JSON instead of live APIs")
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of text")
    args = parser.parse_args(argv)

    cfg = load_config(args.config)
    day = date.fromisoformat(args.date) if args.date else datetime.now(ZoneInfo(cfg["timezone"])).date()

    sample = None
    if args.sample:
        with open(args.sample) as fh:
            sample = json.load(fh)
        if sample.get("date"):
            day = date.fromisoformat(sample["date"])

    fc = build_forecast(cfg, day, sample=sample)
    print(json.dumps(fc, indent=2) if args.json else render_text(fc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
