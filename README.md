# World Cup 2026 Predictor

Match-outcome, bracket, top-scorer, and Man-of-the-Match predictions for the
2026 FIFA World Cup, plus a shot-level expected-goals (xG) model — served
through a React dashboard.

## Architecture

```
worldcup-predictor/
├── data/raw/            # downloaded source data (not committed)
├── backend/
│   ├── data/            # data acquisition + feature engineering
│   ├── models/          # model training, validation, simulation
│   └── api/             # FastAPI app serving predictions
└── frontend/            # React (Vite) dashboard
```

## Data sources

| Source | What | Key needed |
|---|---|---|
| [martj42/international_results](https://github.com/martj42/international_results) | All ~49k international matches since 1872 + per-goal scorer records | No |
| [StatsBomb open data](https://github.com/statsbomb/open-data) | Full event data (every shot incl. freeze frames) for WC 2018/2022, Euro 2020/2024, Copa América 2024, AFCON 2023 + club seasons | No |
| [API-Football](https://www.api-football.com/) | WC 2026 squads, fixtures, group draw, injuries, player club stats, bookmaker odds | Yes (free tier) |

## Models

1. **Match outcome** — gradient-boosted classifier + bivariate Poisson goals
   model trained on internationals 2010–2026. Features: self-computed Elo,
   rolling form, goal rates, host/home advantage, rest days, tournament stage.
   Outputs win/draw/loss probabilities and fair odds. Validated by walk-forward
   backtest on WC 2022 / Euro 2024 (log loss, Brier, calibration curves).
2. **Expected goals (xG)** — shot-level goal/no-goal classifier. Features:
   distance, angle, body part, technique, assist type, defender pressure
   (freeze frames), game situation (play pattern, score state, minute).
   Benchmarked against StatsBomb's own xG values.
3. **Tournament simulation** — Monte Carlo over the full 104-match WC 2026
   format (12 groups, best-thirds advancement, Round of 32 → final) giving
   champion odds, per-team stage probabilities, and top-scorer odds.

## Live mode

The site is self-updating while the API server runs:

- **In-play odds** — the `/live` page polls ESPN's public scoreboard (~40s
  cache) and conditions each match's pre-game Poisson goal rates on the
  current score and clock, showing live win probabilities, their movement
  vs pre-match, and in-game stats (shots, shots on target, possession,
  corners).
- **After every final whistle** — the server detects the match going final
  and automatically re-runs results ingestion + the full 10,000-run
  tournament simulation, so champion odds, bracket paths, Golden Boot odds
  (actual goals credited) and remaining match predictions all update within
  minutes. The same staleness check runs at server startup.

## Running it

Trained models and processed predictions are committed, so the app runs
straight from a clone:

```bash
# one-time setup
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
cd frontend && npm install && cd ..

# build the UI once, then one server runs everything
cd frontend && npm run build && cd ..
.venv/bin/uvicorn backend.api.main:app --port 8000
# open http://localhost:8000

# (dev mode with hot reload, only while changing frontend code:
#  cd frontend && npm run dev — note: iCloud-synced folders like Desktop
#  cause spurious Vite restarts, which is why production mode is default)
```

## Rebuilding the data + models from scratch

Requires a free [API-Football](https://www.api-football.com/) key in `.env`
(`API_FOOTBALL_KEY=...`) for the squads step; everything else is keyless.

```bash
.venv/bin/python backend/data/fetch_statsbomb_shots.py   # ~10 GB streamed, shots kept
.venv/bin/python backend/data/build_features.py          # Elo + match features
.venv/bin/python backend/data/build_wc2026.py            # tournament structure
.venv/bin/python backend/data/fetch_squads.py            # 26-man squads (API key)
.venv/bin/python backend/models/train_outcome.py         # outcome models + backtests
.venv/bin/python backend/models/train_xg.py              # xG model + analytics
.venv/bin/python backend/models/simulate.py              # 10k tournament sims
```
