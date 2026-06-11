# WC26 — World Cup 2026 Prediction Engine

A self-updating analytics site for the 2026 FIFA World Cup: machine-learned
match odds, a 10,000-run tournament simulation, an expected-goals (xG) model
benchmarked against the industry standard, and live in-play probabilities —
served through a dark, broadcast-style React dashboard.

**Stack:** Python (scikit-learn, pandas, FastAPI) · React + Vite · recharts ·
custom SVG data-viz

---

## What it does

- **Match outcome odds** — win/draw/loss probabilities and fair odds for all
  104 matches, from a gradient-boosted classifier blended with a Poisson
  goals model. Trained on ~16,000 internationals (2010–2026) with
  self-computed World-Football-Elo ratings, rolling form, rest days, and
  host advantage.
- **Tournament simulation** — 10,000 Monte Carlo runs of the real bracket
  (12 groups, best-thirds advancement via constraint matching, Round of 32
  → final): champion odds, per-team stage probabilities, Golden Boot odds
  over the confirmed 26-man squads, and man-of-the-match picks.
- **Expected goals (xG)** — shot-level goal probability model trained on
  48,504 StatsBomb open-data shots with freeze-frame defender pressure,
  assist type, body part, technique, and game state. Interactive shot maps
  and danger-zone heatmaps per team and player.
- **Live mode** — during matches, in-play win probabilities recomputed from
  the current scoreline and clock, with live stats (shots, on target,
  possession, corners). After every final whistle the server re-ingests
  results and re-runs the full tournament simulation automatically, so all
  odds on the site stay current through the whole World Cup.
- **Team pages** — Elo history charts, recent form, confirmed squads with
  player photos, fixtures with odds, live news and injury-watch feeds.
- **Player profiles** — every squad member has a page: photo, bio, season
  comparison, career table, last-5 national-team form, and a real action
  heatmap built from StatsBomb event data (2,279 players), with honest
  position-based estimates when no event data exists.
- **Model transparency** — a dedicated page showing walk-forward backtests,
  calibration curves, and honest caveats. Nothing is evaluated in-sample.

## Does it actually predict well?

All numbers are strictly out-of-sample (models trained only on data before
each test window). Log loss, lower is better:

| Test window | n | Elo baseline | GBM | Poisson | **Blend (live)** |
|---|---|---|---|---|---|
| World Cup 2022 | 64 | 1.081 | 1.080 | **1.060** | 1.066 |
| Euro + Copa América 2024 | 83 | **0.961** | 0.972 | 0.964 | 0.967 |
| Last 12 months | 984 | 0.836 | **0.827** | 0.836 | 0.829 |

Published bookmaker log loss at WC 2022 was ≈1.02–1.04 — a no-market-data
model in the 1.06 range is credible territory.

The xG model is benchmarked head-to-head against StatsBomb's professional
xG on the same held-out matches (9,429 shots):

| | Log loss | AUC |
|---|---|---|
| This model | 0.2554 | 0.818 |
| StatsBomb xG | 0.2542 | 0.820 |

Correlation with StatsBomb xG: **0.92**.

## Architecture

```
worldcup-predictor/
├── data/
│   ├── raw/              # source downloads (gitignored; squads.json kept)
│   ├── processed/        # features, model outputs, simulation results
│   ├── wc2026.json       # groups, fixtures, official bracket structure
│   └── results_2026.json # real results, ingested as the tournament runs
├── backend/
│   ├── data/             # acquisition + feature pipelines
│   │   ├── fetch_statsbomb_shots.py   # 48k shots from open event data
│   │   ├── build_features.py          # Elo + point-in-time match features
│   │   ├── build_wc2026.py            # tournament structure
│   │   ├── fetch_squads_wiki.py       # squads + photos (Wikipedia)
│   │   ├── fetch_player_heatmaps.py   # per-player action grids
│   │   ├── wiki_player.py / fbref.py  # career stats (cached, on-demand)
│   │   └── update_results.py          # results ingestion (live mode)
│   ├── models/
│   │   ├── train_outcome.py           # W/D/L + Poisson models, backtests
│   │   ├── train_xg.py                # xG model + danger-zone analytics
│   │   └── simulate.py                # 10k-run conditioned tournament sim
│   └── api/
│       ├── main.py                    # FastAPI: predictions, teams, news,
│       │                              #   serves the built frontend (SPA)
│       └── live.py                    # in-play engine + auto re-simulation
└── frontend/             # React dashboard (Vite)
```

## Data sources (all free)

| Source | What | Key |
|---|---|---|
| [martj42/international_results](https://github.com/martj42/international_results) | ~49k internationals since 1872 + per-goal scorer records | – |
| [StatsBomb open data](https://github.com/statsbomb/open-data) | Full event data: WC 2018/22, Euro 2020/24, Copa América 2024, AFCON 2023, Big-5 leagues 2015/16 | – |
| [fixturedownload.com](https://fixturedownload.com) | WC 2026 schedule + results feed | – |
| ESPN public scoreboard | Live scores, clock, in-match stats | – |
| Google News RSS | Team news + injury watch | – |
| Wikipedia | Confirmed 26-man squads, player photos, career stats | – |

## Running it

Trained models and processed predictions are committed, so the app runs
straight from a clone:

```bash
# one-time setup
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
cd frontend && npm install && npm run build && cd ..

# one server runs everything (API + site + live updates)
.venv/bin/uvicorn backend.api.main:app --port 8000
# → http://localhost:8000
```

Keep the server running during matches — it polls the live feed, and when a
match goes final it re-simulates the tournament automatically (watch the
"N results baked into the model" chip update).

For frontend development with hot reload: `cd frontend && npm run dev`
(note: iCloud-synced folders like `~/Desktop` cause spurious Vite watcher
restarts, which is why production mode serves the built bundle instead).

## Rebuilding data + models from scratch

Fully keyless — squads, photos and career stats come from Wikipedia,
heatmaps from StatsBomb open data:

```bash
.venv/bin/python backend/data/fetch_statsbomb_shots.py   # streams ~10 GB, keeps shots
.venv/bin/python backend/data/build_features.py
.venv/bin/python backend/data/build_wc2026.py
.venv/bin/python backend/data/fetch_squads_wiki.py       # squads + photos (Wikipedia)
.venv/bin/python backend/data/fetch_player_heatmaps.py   # per-player action grids
.venv/bin/python backend/models/train_outcome.py
.venv/bin/python backend/models/train_xg.py
.venv/bin/python backend/models/simulate.py
```

## Honest caveats

- Man-of-the-match has no labeled training data anywhere; picks are a
  goal-involvement heuristic and labeled as such in the UI.
- Best-third bracket assignment uses constraint matching, which can differ
  from FIFA's exact allocation table in edge cases.
- Team form is frozen at the latest data inside a single simulation run
  (it refreshes between runs as results are ingested).
- In-play probabilities use time-scaled Poisson rates; they don't yet model
  red cards or momentum.
