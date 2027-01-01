# Fishing Forecast Engine

**Should you go fishing today?** This engine answers with a number.

It pulls the day's real tide predictions and weather, computes the moon's
solunar feeding windows from scratch, and scores the day into a single
**Bite Index** from 0 to 100 — with a full breakdown of exactly why the
score is what it is. No black box: every point is accounted for.

## Quick start

No dependencies — Python 3.9+ standard library only. No API keys: tides
come from NOAA's public CO-OPS API and weather from Open-Meteo, both
keyless.

```bash
# Live forecast for the configured location
python -m fishing_forecast.forecast --config config.example.json

# Offline demo on the bundled synthetic sample day
python -m fishing_forecast.forecast --sample data/sample_day.json

# Machine-readable output
python -m fishing_forecast.forecast --config config.example.json --json
```

Copy `config.example.json` to `config.json` and point it at your water:
any NOAA tide station ID, latitude/longitude, and timezone. Every value
can also come from environment variables — see `.env.example`.

## How the Bite Index works

The index starts from a base of **30** and adds six scored components,
then clamps to 0–100:

| Component | Range | What it measures |
|---|---|---|
| Tide movement | +0…20 | The day's tidal range in feet (×7, capped). More moving water means stronger feeding currents. |
| Solunar windows | +0…18 | Full marks when a **major** solunar window stacks on dawn or dusk; less for mid-day majors or minor-only days. |
| Moon phase | +0…10 | Peaks at new and full moon, fades to zero near the quarter moons. |
| Wind | −15…+12 | Scored out of 12, but strong wind goes *negative* — a day that's dangerous on open water drags the whole index down. |
| Rain | +0…6 | Scales down linearly with the day's max rain chance. |
| Pressure trend | +0…6 | Steady or gently rising pressure scores best; a sharp fall (front arriving) scores zero. |

Ratings: **80+ Excellent · 65+ Good · 45+ Fair · 25+ Slow · below 25 Poor.**

A worked example — 2.7 ft of tide movement (+19), a major solunar window
on dawn (+18), a mid-cycle moon (+4), 23 mph wind (−14), no rain (+6),
steady pressure (+2), plus the base 30 — lands on **65, "Good."** The
test suite (`tests/test_scoring.py`) pins every one of those component
values so the model can't drift silently.

### Best windows

The forecast also ranks the day's fishing windows:

- **Tide turns** — one hour before each high/low through two hours after,
  while the new current gets moving.
- **Major solunar periods** — two hours centered on moon transit
  (overhead) and anti-transit (underfoot).
- **Minor solunar periods** — one hour centered on moonrise and moonset.

Windows that stack on dawn, dusk, or each other rank higher.

### Tides

High/low extrema come from NOAA CO-OPS predictions. The smooth curve
between extrema is cosine interpolation — flat at the turns, steepest
mid-leg, the classic rule-of-twelfths shape.

### Solunar

Moon illumination follows the synodic cycle (29.530588853 days). Transit,
anti-transit, moonrise and moonset are computed with a low-precision
lunar model (mean elements plus the largest periodic terms) — good to a
few minutes, which is all a two-hour window needs. Treat window edges as
approximate; the forecast says so wherever it shows them.

## Layout

```
fishing_forecast/
  tides.py     NOAA CO-OPS fetch, tide range, cosine curve, turn windows
  weather.py   Open-Meteo fetch, day-level wind/rain/pressure reduction
  solunar.py   Moon phase, illumination, transit/rise/set, major/minor windows
  scoring.py   The Bite Index: six components, ratings, window ranking
  forecast.py  Assembly + CLI (live and --sample modes)
data/
  sample_day.json   SAMPLE data — synthetic, invented for the demo
tests/
  test_scoring.py   Component tests incl. the worked reference day
```

## Data sources

- Tides: [NOAA CO-OPS](https://tidesandcurrents.noaa.gov) predictions
- Weather & pressure: [Open-Meteo](https://open-meteo.com)
- Moon & solunar: computed locally, no feed required

The bite index is a heuristic over those real inputs, not a guarantee —
the fish make their own decisions.

## License

MIT — see `LICENSE`.
