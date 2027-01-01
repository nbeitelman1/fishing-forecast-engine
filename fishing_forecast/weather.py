"""Weather from Open-Meteo — public API, no key required.

Pulls the day's hourly wind, gusts, precipitation probability and surface
pressure, plus sunrise/sunset, and reduces them to the day-level inputs
the bite index scores: max wind, max rain chance, and the pressure trend
across the day.
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"


@dataclass
class DayWeather:
    max_wind_mph: float
    max_gust_mph: float
    max_rain_chance_pct: float
    pressure_start_hpa: float
    pressure_end_hpa: float
    sunrise: datetime | None
    sunset: datetime | None

    @property
    def pressure_trend_hpa(self) -> float:
        return self.pressure_end_hpa - self.pressure_start_hpa


def fetch_weather(latitude: float, longitude: float, day: date, timezone_name: str,
                  timeout: int = 30) -> DayWeather:
    params = {
        "latitude": f"{latitude:.4f}",
        "longitude": f"{longitude:.4f}",
        "hourly": "wind_speed_10m,wind_gusts_10m,precipitation_probability,pressure_msl",
        "daily": "sunrise,sunset",
        "wind_speed_unit": "mph",
        "timezone": timezone_name,
        "start_date": day.isoformat(),
        "end_date": day.isoformat(),
    }
    url = OPEN_METEO_URL + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "fishing-forecast-engine/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.load(resp)

    hourly = payload.get("hourly", {})
    winds = hourly.get("wind_speed_10m") or [0.0]
    gusts = hourly.get("wind_gusts_10m") or [0.0]
    rain = hourly.get("precipitation_probability") or [0.0]
    pressure = hourly.get("pressure_msl") or [1013.0]

    daily = payload.get("daily", {})
    sunrise = sunset = None
    if daily.get("sunrise"):
        sunrise = datetime.fromisoformat(daily["sunrise"][0])
    if daily.get("sunset"):
        sunset = datetime.fromisoformat(daily["sunset"][0])

    return DayWeather(
        max_wind_mph=float(max(winds)),
        max_gust_mph=float(max(gusts)),
        max_rain_chance_pct=float(max(rain)),
        pressure_start_hpa=float(pressure[0]),
        pressure_end_hpa=float(pressure[-1]),
        sunrise=sunrise,
        sunset=sunset,
    )
