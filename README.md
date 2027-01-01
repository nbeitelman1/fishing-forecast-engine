# Fishing Forecast Engine

**Should you go fishing today?** This engine answers with a number.

It pulls the day's real tide predictions and weather, computes the moon's
solunar feeding windows from scratch, and scores the day into a single
**Bite Index** out of 100 — with a full breakdown of exactly why the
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
then clamps to **5–98** — never a perfect 100 or an absolute zero,
because no day is either:

| Component | Range | What it measures |
|---|---|---|
| Tide movement | +4…20 | The day's tidal range normalized against the location's *typical* range (config: `typical_range_ft`). A 2.6 ft day where 2.4 ft is typical is a strong tide day. |
| Solunar windows | +4…18 | 18 when a **major** window stacks on dawn or dusk (±90 min), 12 for a major in daylight, 9 for a minor on dawn/dusk, 4 otherwise. |
| Moon phase | +0…10 | Peaks at new and full moon, fades to zero at the quarter moons. |
| Wind | −14…+12 | Banded: ≤8 mph +12 · ≤12 +8 · ≤16 +3 · ≤20 −6 · over 20 **−14**. Strong wind goes *negative* — a dangerous day on open water drags the whole index down. |
| Rain | −10…+6 | Banded by max rain chance: ≤10% +6 · ≤30% +2 · ≤50% −4 · over 50% −10. |
| Pressure trend | −6…+6 | Evening-minus-morning pressure. Best (+6) when pressure *eases down* gently — fish often feed ahead of a front. Steady +2, rising 0, climbing hard −5, dropping hard −6. |

Ratings: **75+ Excellent · 60+ Good · 45+ Fair · 30+ Slow · below 30 Tough.**

A worked example — 2.7 ft of tide movement at a 2.4 ft-typical spot
(+19), a major solunar window on dawn (+18), a mid-cycle moon (+4),
23 mph wind (−14), no rain (+6), steady pressure (+2), plus the base
30 — lands on **65, "Good."** The test suite (`tests/test_scoring.py`)
pins every one of those component values, and every scoring band, so
the model can't drift silently.

### Best windows

The forecast also ranks the day's fishing windows. Candidates start
with a base score — major solunar periods 40, tide turns and minor
solunar periods 25, dawn/dusk windows 15 — and gain stacking bonuses
(+20 over a major window, +15 over a tide turn or a dawn/dusk window).
The top three *non-overlapping* windows win, presented chronologically:

- **Tide turns** — one hour before each high/low through two hours after,
  while the new current gets moving.
- **Major solunar periods** — two hours centered on moon transit
  (overhead) and anti-transit (underfoot).
- **Minor solunar periods** — one hour centered on moonrise and moonset.
- **Dawn / dusk windows** — around first and last light.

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
