"""FastAPI app serving model outputs to the dashboard.

All predictions are batch-computed JSON artifacts in data/processed; this
layer just shapes them per-route. Squads, photos and career stats come from
Wikipedia (see backend/data/fetch_squads_wiki.py and wiki_player.py); live
scores from ESPN; team news and injury feeds proxy Google News RSS. No data
source requires an API key.
"""

import json
import math
import threading
import unicodedata
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path

import pandas as pd
import requests
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from backend.api import live as live_mod
from backend.data import fbref, wiki_player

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


@lru_cache(maxsize=1)
def photos():
    path = PROC / "player_photos.json"
    return json.load(open(path)) if path.exists() else {}


@lru_cache(maxsize=1)
def heatmaps():
    path = PROC / "player_heatmaps.json"
    return json.load(open(path)) if path.exists() else {}


@lru_cache(maxsize=1)
def goalscorers_df():
    return pd.read_csv(ROOT / "data" / "raw" / "goalscorers.csv",
                       parse_dates=["date"])


def _norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return s.lower().replace("-", " ").replace(".", "").strip()


def _tokens(s):
    return set(_norm(s).split())


def _find_squad_player(name, team=None):
    sq = squads()
    teams = [team] if team in sq else list(sq)
    for t in teams:
        for p in sq[t]["players"]:
            if p["name"] == name:
                return t, p
    n = _norm(name)
    for t in teams:
        for p in sq[t]["players"]:
            if _norm(p["name"]) == n:
                return t, p
    return None, None


def _fuzzy_lookup(name, candidates):
    """Squad names are short ('Lionel Messi'); StatsBomb names are long
    ('Lionel Andrés Messi Cuccittini') — match by token subset, surname."""
    n = _norm(name)
    if n in candidates:
        return candidates[n]
    want = _tokens(name)
    subset = [v for k, v in candidates.items() if want <= _tokens(k)]
    if len(subset) == 1:
        return subset[0]
    surname = _norm(name).split()[-1] if _norm(name) else ""
    by_surname = [v for k, v in candidates.items()
                  if surname and _norm(k).split()[-1:] == [surname]]
    return by_surname[0] if len(by_surname) == 1 else None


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
                "club": p.get("club"), "caps": p.get("caps"),
                "goals": p.get("goals"),
                "photo": photos().get(f"{name}|{p['name']}"),
            }
            for p in squad
        ],
    }


# position-template heatmaps for players without StatsBomb event data
HEAT_TEMPLATES = {
    "Goalkeeper": [(0.5, 4.0, 1.2, 2.5, 1.0), (2.0, 4.0, 2.0, 3.0, 0.25)],
    "Defender": [(2.5, 4.0, 2.4, 6.0, 1.0), (5.5, 4.0, 3.0, 6.0, 0.45)],
    "Midfielder": [(5.5, 4.0, 3.2, 5.5, 1.0), (8.5, 4.0, 2.8, 5.0, 0.7)],
    "Attacker": [(8.5, 4.0, 2.6, 4.5, 1.0), (10.5, 4.0, 1.8, 3.0, 0.9)],
}


def _synthetic_grid(position):
    bumps = HEAT_TEMPLATES.get(position, HEAT_TEMPLATES["Midfielder"])
    grid = []
    for gx in range(12):
        for gy in range(8):
            v = 0.0
            for mx, my, sx, sy, w in bumps:
                v += w * math.exp(-(((gx - mx) ** 2) / (2 * sx ** 2)
                                    + ((gy - my) ** 2) / (2 * sy ** 2)))
            grid.append(round(v * 100))
    return grid


@app.get("/api/players/{name}/heatmap")
def player_heatmap(name: str, team: str = None):
    hm = heatmaps()
    candidates = {k: k for k in hm}
    key = _fuzzy_lookup(name, candidates)
    if key and hm[key]["events"] >= 50:
        h = hm[key]
        return {"grid": h["grid"], "events": h["events"],
                "matches": h["matches"], "source": "statsbomb",
                "source_note": f"{h['events']} actions across "
                               f"{h['matches']} tournament matches"}
    t, p = _find_squad_player(name, team)
    position = (p or {}).get("position") or "Midfielder"
    return {"grid": _synthetic_grid(position), "events": 0, "matches": 0,
            "source": "synthetic", "position": position,
            "source_note": f"estimated from typical {position.lower()} "
                           "zones — no tournament event data yet"}


@app.get("/api/players/{name}/stats")
def player_stats(name: str, team: str = None):
    t, p = _find_squad_player(name, team)
    if p is None:
        raise HTTPException(404, f"unknown player: {name}")

    career = wiki_player.get_career(p["wiki"]) if p.get("wiki") else []

    fb = fbref.get_player_stats(p["name"])
    fb_data = fb.get("data")

    # our own tournament shot/xG numbers (StatsBomb names are long → fuzzy)
    df = shots_df()
    mine = df[df.team == t]
    tournament = None
    sb_names = {n: n for n in mine.player.unique()}
    sb_name = _fuzzy_lookup(p["name"], sb_names)
    if sb_name:
        rows = mine[mine.player == sb_name]
        tournament = {
            "shots": int(len(rows)),
            "goals": int(rows.goal.sum()),
            "xg": round(float(rows.xg.sum()), 2),
        }

    # last 5 national-team matches, flagged if this player scored
    feats = features_df()
    recent = feats[(feats.home_team == t) | (feats.away_team == t)]
    recent = recent.sort_values("date").tail(5)
    gs = goalscorers_df()
    form = []
    for r in recent.itertuples():
        is_home = r.home_team == t
        scorers = gs[(gs.date == r.date) & (gs.team == t)]
        scored = bool(len(scorers)) and _fuzzy_lookup(
            p["name"], {s: s for s in scorers.scorer.dropna()}) is not None
        form.append({
            "date": str(r.date.date()),
            "opponent": r.away_team if is_home else r.home_team,
            "score": f"{int(r.home_score)}-{int(r.away_score)}" if is_home
            else f"{int(r.away_score)}-{int(r.home_score)}",
            "result": ["W", "D", "L"][r.outcome if is_home else 2 - r.outcome],
            "scored": bool(scored),
        })

    return {
        "name": p["name"], "team": t,
        "position": p.get("position"), "number": p.get("number"),
        "age": p.get("age"), "dob": p.get("dob"), "club": p.get("club"),
        "caps": p.get("caps"), "nt_goals": p.get("goals"),
        "photo": photos().get(f"{t}|{p['name']}"),
        "career": career,
        "tournament": tournament,
        "recent_team_matches": form,
        "fbref": fb_data,
        "sources": {
            "career": "wikipedia" if career else None,
            "fbref": bool(fb_data),
        },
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
