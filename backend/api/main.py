"""FastAPI app serving model outputs to the dashboard.

All predictions are batch-computed JSON artifacts in data/processed; this
layer just shapes them per-route and proxies Google News RSS (no key needed)
for the follow-your-team feed. API-Football endpoints (squads, injuries,
bookmaker odds) plug in once the key is configured via WC_API_FOOTBALL_KEY.
"""

import json
import threading
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path

import pandas as pd
import requests
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from backend.api import live as live_mod

ROOT = Path(__file__).resolve().parents[2]
PROC = ROOT / "data" / "processed"

app = FastAPI(title="WC 2026 Predictor API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def load(name):
    with open(PROC / name) as f:
        return json.load(f)


@lru_cache(maxsize=1)
def sim():
    return load("simulation.json")


@lru_cache(maxsize=1)
def wc():
    with open(ROOT / "data" / "wc2026.json") as f:
        return json.load(f)


@lru_cache(maxsize=1)
def shots_df():
    return pd.read_json(PROC / "shots_international.json")


@lru_cache(maxsize=1)
def squads():
    path = ROOT / "data" / "raw" / "squads.json"
    if not path.exists():
        return {}
    with open(path) as f:
        return json.load(f)


@lru_cache(maxsize=1)
def features_df():
    return pd.read_csv(PROC / "match_features.csv", parse_dates=["date"])


def _clear_caches():
    sim.cache_clear()
    features_df.cache_clear()


live_mod.on_resim_done = _clear_caches


@app.on_event("startup")
def _startup_staleness_check():
    threading.Thread(target=live_mod.check_stale_on_startup,
                     daemon=True).start()


@app.get("/api/live")
def live():
    return live_mod.get_live()


@app.get("/api/teams")
def teams():
    return sim()["teams"]


@app.get("/api/fixtures")
def fixtures():
    return sim()["fixtures"]


@app.get("/api/bracket")
def bracket():
    return {**wc(), "teams": sim()["teams"]}


@app.get("/api/top-scorers")
def top_scorers():
    return sim()["top_scorers"]


@app.get("/api/model/metrics")
def model_metrics():
    return {
        "outcome_backtest": load("backtest_metrics.json"),
        "xg": load("xg_metrics.json"),
        "meta": sim()["meta"],
    }


@app.get("/api/players/finishing")
def finishing():
    return load("player_finishing.json")


@app.get("/api/danger-zones")
def danger_zones():
    return load("danger_zones.json")


@app.get("/api/team/{name}")
def team_detail(name: str):
    s = sim()["teams"].get(name)
    if not s:
        raise HTTPException(404, f"unknown team: {name}")
    df = features_df()
    mine = df[(df.home_team == name) | (df.away_team == name)].copy()
    mine = mine[mine.date >= "2022-01-01"].sort_values("date")
    history = [
        {
            "date": str(r.date.date()),
            "opponent": r.away_team if r.home_team == name else r.home_team,
            "score": f"{int(r.home_score)}-{int(r.away_score)}"
            if r.home_team == name
            else f"{int(r.away_score)}-{int(r.home_score)}",
            "tournament": r.tournament,
            "elo": round(r.elo_home if r.home_team == name else r.elo_away, 1),
            "result": ["W", "D", "L"][
                r.outcome if r.home_team == name else 2 - r.outcome
            ],
        }
        for r in mine.itertuples()
    ]
    team_fixtures = [
        f for f in sim()["fixtures"] if name in (f["home"], f["away"])
    ]
    team_shots = shots_df()
    team_shots = team_shots[team_shots.team == name]
    players = (
        team_shots.groupby("player")
        .agg(shots=("goal", "size"), goals=("goal", "sum"), xg=("xg", "sum"))
        .reset_index()
        .sort_values("xg", ascending=False)
        .round(2)
    )
    squad = squads().get(name, {}).get("players", [])
    return {
        "simulation": s,
        "history": history,
        "fixtures": team_fixtures,
        "shooters": players.to_dict(orient="records"),
        "squad": [
            {
                "name": p["name"], "position": p.get("position"),
                "age": p.get("age"), "number": p.get("number"),
                "photo": f"https://media.api-sports.io/football/players/{p['id']}.png"
                if p.get("id") else None,
            }
            for p in squad
        ],
    }


@app.get("/api/team/{name}/shots")
def team_shots(name: str):
    df = shots_df()
    df = df[df.team == name]
    if df.empty:
        return []
    return json.loads(df.to_json(orient="records"))


def _google_news(query, limit=12):
    url = (
        "https://news.google.com/rss/search?"
        f"q={requests.utils.quote(query)}&hl=en-US&gl=US&ceid=US:en"
    )
    try:
        r = requests.get(url, timeout=10)
        r.raise_for_status()
        root = ET.fromstring(r.content)
        items = []
        for item in root.iter("item"):
            items.append(
                {
                    "title": item.findtext("title"),
                    "link": item.findtext("link"),
                    "published": item.findtext("pubDate"),
                    "source": (item.find("source").text
                               if item.find("source") is not None else None),
                }
            )
            if len(items) >= limit:
                break
        return items
    except (requests.RequestException, ET.ParseError) as e:
        raise HTTPException(502, f"news fetch failed: {e}")


@app.get("/api/team/{name}/news")
def team_news(name: str):
    return _google_news(f'"{name}" world cup 2026')


@app.get("/api/team/{name}/injuries")
def team_injuries(name: str):
    return _google_news(
        f'"{name}" world cup (injury OR injured OR fitness OR doubt)', limit=8)


# ---- static frontend (frontend/dist, built with `npm run build`) ----
# Serving the built app from here means one server, no dev-server file
# watchers (iCloud Drive touches files on Desktop and restarts Vite).
# Registered last so /api routes win; unknown paths fall back to index.html
# for client-side routing.
DIST = ROOT / "frontend" / "dist"

if DIST.exists():
    from fastapi.responses import FileResponse

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        target = (DIST / path).resolve()
        if path and target.is_file() and target.is_relative_to(DIST):
            return FileResponse(target)
        return FileResponse(DIST / "index.html")
