"""Live match engine.

Polls ESPN's public World Cup scoreboard (no key, cached ~40s) and computes
in-play win probabilities by conditioning each match's pre-game Poisson goal
rates on the current score and clock: remaining goals ~ Poisson(mu * time
remaining), added to the live score.

When a match transitions to full time, a background thread re-runs the
results-ingestion + tournament-simulation pipeline so every probability on
the site updates within a couple of minutes of the final whistle. The same
check runs once at server startup in case matches finished while the server
was down.
"""

import json
import re
import subprocess
import sys
import threading
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import requests

ROOT = Path(__file__).resolve().parents[2]
SCOREBOARD = ("https://site.api.espn.com/apis/site/v2/sports/soccer/"
              "fifa.world/scoreboard")
SUMMARY = ("https://site.api.espn.com/apis/site/v2/sports/soccer/"
           "fifa.world/summary")
FEED = "https://fixturedownload.com/feed/json/fifa-world-cup-2026"

TTL = 40  # seconds between upstream fetches
MAX_GOALS = 10
EFFECTIVE_MINUTES = 94.0  # 90 + typical stoppage

_scoreboard_cache = {"t": 0.0, "data": None}
_summary_cache = {}
_sim_cache = {"mtime": 0.0, "data": None}
_seen_final = set()
_resim_lock = threading.Lock()
resim_state = {"running": False, "last": None}
on_resim_done = None  # set by main.py to clear lru caches

ALIASES = {
    "usa": "United States", "united states": "United States",
    "czechia": "Czech Republic", "korea republic": "South Korea",
    "turkiye": "Turkey", "cote d'ivoire": "Ivory Coast",
    "cabo verde": "Cape Verde", "cape verde islands": "Cape Verde",
    "dr congo": "DR Congo", "congo dr": "DR Congo",
    "democratic republic of the congo": "DR Congo",
    "curacao": "Curaçao", "ir iran": "Iran",
    "bosnia herzegovina": "Bosnia and Herzegovina",
}


def _norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return s.lower().replace("-", " ").strip()


def _sim():
    path = ROOT / "data" / "processed" / "simulation.json"
    mtime = path.stat().st_mtime
    if mtime != _sim_cache["mtime"]:
        with open(path) as f:
            _sim_cache["data"] = json.load(f)
        _sim_cache["mtime"] = mtime
    return _sim_cache["data"]


def _canon(espn_name):
    sim = _sim()
    n = _norm(espn_name)
    if n in ALIASES:
        return ALIASES[n]
    by_norm = {_norm(t): t for t in sim["teams"]}
    return by_norm.get(n)


def _fixture_for(home, away):
    for f in _sim()["fixtures"]:
        if {f["home"], f["away"]} == {home, away}:
            return f
    return None


def _poisson_matrix(mu_h, mu_a):
    g = np.arange(MAX_GOALS + 1)
    log_fact = np.cumsum(np.log(np.maximum(g, 1)))
    ph = np.exp(g * np.log(mu_h) - mu_h - log_fact)
    pa = np.exp(g * np.log(mu_a) - mu_a - log_fact)
    m = np.outer(ph, pa)
    return m / m.sum()


def live_probs(mu_h, mu_a, score_h, score_a, minute):
    """W/D/L for the final score given the current score and clock."""
    frac = max(0.0, (EFFECTIVE_MINUTES - minute) / EFFECTIVE_MINUTES)
    m = _poisson_matrix(max(mu_h * frac, 1e-4), max(mu_a * frac, 1e-4))
    gi, gj = np.meshgrid(np.arange(MAX_GOALS + 1), np.arange(MAX_GOALS + 1),
                         indexing="ij")
    diff = score_h - score_a
    return (
        float(m[gi + diff > gj].sum()),
        float(m[gi + diff == gj].sum()),
        float(m[gi + diff < gj].sum()),
    )


def _minute(status):
    """Parse minutes from displayClock like \"45'\", \"90'+3'\", \"HT\"."""
    name = status.get("type", {}).get("name", "")
    if name == "STATUS_HALFTIME":
        return 45.0
    nums = re.findall(r"\d+", status.get("displayClock", "") or "")
    if nums:
        return float(sum(int(x) for x in nums))
    return 0.0


def _fetch(url, params=None):
    r = requests.get(url, params=params, timeout=15)
    r.raise_for_status()
    return r.json()


def _scoreboard():
    now = time.time()
    if _scoreboard_cache["data"] is None or now - _scoreboard_cache["t"] > TTL:
        _scoreboard_cache["data"] = _fetch(SCOREBOARD)
        _scoreboard_cache["t"] = now
    return _scoreboard_cache["data"]


def _summary_stats(event_id):
    """[{label, home, away}] from the boxscore, when available."""
    now = time.time()
    cached = _summary_cache.get(event_id)
    if cached and now - cached[0] < TTL:
        return cached[1]
    try:
        d = _fetch(SUMMARY, params={"event": event_id})
        teams = d.get("boxscore", {}).get("teams", [])
        if len(teams) != 2:
            raise ValueError("no boxscore")
        sides = []
        for t in teams:
            sides.append({s.get("label") or s.get("name"): s.get("displayValue")
                          for s in t.get("statistics", [])})
        stats = [
            {"label": label, "home": sides[1].get(label),
             "away": sides[0].get(label)}
            if _is_home_second(d) else
            {"label": label, "home": sides[0].get(label),
             "away": sides[1].get(label)}
            for label in sides[0]
        ]
    except Exception:
        stats = []
    _summary_cache[event_id] = (now, stats)
    return stats


def _is_home_second(summary):
    """ESPN boxscore team order varies; detect from homeAway flags."""
    teams = summary.get("boxscore", {}).get("teams", [])
    comps = (summary.get("header", {}).get("competitions") or [{}])[0]
    for c in comps.get("competitors", []):
        if c.get("homeAway") == "home":
            home_id = c.get("id")
            return bool(teams) and teams[0].get("team", {}).get("id") != home_id
    return False


def _maybe_resim(reason):
    with _resim_lock:
        if resim_state["running"]:
            return
        resim_state["running"] = True

    def run():
        try:
            py = sys.executable
            subprocess.run(
                [py, str(ROOT / "backend" / "data" / "update_results.py")],
                check=True, timeout=900, cwd=ROOT)
            subprocess.run(
                [py, str(ROOT / "backend" / "models" / "simulate.py")],
                check=True, timeout=1800, cwd=ROOT)
            resim_state["last"] = datetime.now(timezone.utc).isoformat(
                timespec="seconds")
            if on_resim_done:
                on_resim_done()
        except Exception as e:  # keep serving stale predictions on failure
            print(f"resim failed ({reason}): {e}", flush=True)
        finally:
            resim_state["running"] = False

    threading.Thread(target=run, daemon=True, name="resim").start()


def check_stale_on_startup():
    """If matches finished while the server was down, re-simulate."""
    try:
        feed = _fetch(FEED)
        finished = sum(1 for m in feed if m["HomeTeamScore"] is not None)
        conditioned = _sim()["meta"].get("conditioned_matches", 0)
        if finished > conditioned:
            _maybe_resim(f"startup: {finished} finished vs "
                         f"{conditioned} conditioned")
    except Exception as e:
        print(f"staleness check failed: {e}", flush=True)


def get_live():
    sim = _sim()
    out = []
    for e in _scoreboard().get("events", []):
        comp = e["competitions"][0]
        sides = {c["homeAway"]: c for c in comp["competitors"]}
        home = _canon(sides["home"]["team"]["displayName"])
        away = _canon(sides["away"]["team"]["displayName"])
        if not home or not away:
            continue
        fixture = _fixture_for(home, away)
        state = e["status"]["type"]["state"]  # pre | in | post
        score_h = int(sides["home"].get("score") or 0)
        score_a = int(sides["away"].get("score") or 0)
        minute = _minute(e["status"])

        row = {
            "id": e["id"],
            "state": state,
            "detail": e["status"]["type"].get("shortDetail"),
            "display_clock": e["status"].get("displayClock"),
            "date": e.get("date"),
            "home": home, "away": away,
            "score_home": score_h, "score_away": score_a,
            "match": fixture["match"] if fixture else None,
            "group": fixture.get("group") if fixture else None,
            "pre": {
                "p_home": fixture["p_home"], "p_draw": fixture["p_draw"],
                "p_away": fixture["p_away"],
            } if fixture else None,
            "motm": fixture.get("motm") if fixture else None,
        }
        if state == "in" and fixture:
            ph, pd_, pa = live_probs(fixture["xg_home"], fixture["xg_away"],
                                     score_h, score_a, minute)
            row["live"] = {"p_home": round(ph, 4), "p_draw": round(pd_, 4),
                           "p_away": round(pa, 4), "minute": minute}
        if state in ("in", "post"):
            row["stats"] = _summary_stats(e["id"])
        if state == "post" and e["id"] not in _seen_final:
            _seen_final.add(e["id"])
            _maybe_resim(f"{home} {score_h}-{score_a} {away} went final")
        out.append(row)

    return {
        "matches": out,
        "resim_running": resim_state["running"],
        "resim_last": resim_state["last"],
        "sim_meta": sim["meta"],
    }
