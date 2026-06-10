"""Fetch current 26-man squads for all 48 WC 2026 teams from API-Football.

The free plan blocks season-2026 league queries but the (season-less)
players/squads endpoint returns *current* national-team squads. Team IDs are
resolved from tournament rosters in allowed seasons, with name-search
fallback. Paced at ~7s/request to respect the 10 req/min free-tier limit.

Output: data/raw/squads.json  {our_team_name: {team_id, players: [...]}}
"""

import json
import os
import time
import unicodedata
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"

key = None
for line in open(ROOT / ".env"):
    if line.startswith("API_FOOTBALL_KEY="):
        key = line.strip().split("=", 1)[1]
assert key, "API_FOOTBALL_KEY missing from .env"

API = "https://v3.football.api-sports.io"
HEADERS = {"x-apisports-key": key}

# (league_id, season) pairs the free plan can read, ordered to maximize
# coverage of the 48 qualified nations.
ID_SOURCES = [
    (1, 2022),    # World Cup 2022
    (5, 2024),    # UEFA Nations League 24/25 (all UEFA teams)
    (6, 2023),    # AFCON 2023
    (7, 2023),    # Asian Cup 2023
    (9, 2024),    # Copa América 2024
    (22, 2023),   # Gold Cup 2023
    (536, 2023),  # CONCACAF Nations League
]

# our name -> API-Football spelling hints for search fallback
SEARCH_HINTS = {
    "United States": "USA",
    "South Korea": "South Korea",
    "Ivory Coast": "Ivory Coast",
    "Cape Verde": "Cape Verde Islands",
    "DR Congo": "Congo DR",
    "Curaçao": "Curacao",
}


def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return s.lower().replace("-", " ").strip()


# normalized API name -> our canonical name
ALIASES = {
    "usa": "United States",
    "korea republic": "South Korea",
    "south korea": "South Korea",
    "turkiye": "Turkey",
    "czechia": "Czech Republic",
    "cape verde islands": "Cape Verde",
    "congo dr": "DR Congo",
    "cote d'ivoire": "Ivory Coast",
    "curacao": "Curaçao",
    "ir iran": "Iran",
    "bosnia & herzegovina": "Bosnia and Herzegovina",
}


def get(path, **params):
    for attempt in range(3):
        r = requests.get(f"{API}/{path}", headers=HEADERS, params=params,
                         timeout=30)
        d = r.json()
        if not d.get("errors"):
            time.sleep(7)  # free tier: 10 req/min
            return d["response"]
        if "rateLimit" in str(d["errors"]) or "request" in str(d["errors"]):
            time.sleep(65)
            continue
        raise RuntimeError(f"{path} {params}: {d['errors']}")
    raise RuntimeError(f"{path}: rate-limited after retries")


def main():
    wc = json.load(open(ROOT / "data" / "wc2026.json"))
    targets = sorted({t for g in wc["groups"].values() for t in g})
    want = {norm(t): t for t in targets}
    for alias, ours in ALIASES.items():
        if ours in targets:
            want[alias] = ours

    ids = {}
    for league, season in ID_SOURCES:
        if len(ids) == 48:
            break
        for row in get("teams", league=league, season=season):
            name, tid = row["team"]["name"], row["team"]["id"]
            ours = want.get(norm(name))
            if ours and ours not in ids:
                ids[ours] = tid
        print(f"league {league}/{season}: {len(ids)}/48 resolved", flush=True)

    for t in targets:
        if t in ids:
            continue
        hint = SEARCH_HINTS.get(t, t)
        for row in get("teams", search=hint):
            if row["team"].get("national"):
                ids[t] = row["team"]["id"]
                print(f"search fallback: {t} -> {row['team']['name']} "
                      f"({row['team']['id']})", flush=True)
                break

    missing = [t for t in targets if t not in ids]
    if missing:
        print("UNRESOLVED:", missing, flush=True)

    squads = {}
    for i, t in enumerate(sorted(ids), 1):
        resp = get("players/squads", team=ids[t])
        players = resp[0]["players"] if resp else []
        squads[t] = {"team_id": ids[t], "players": players}
        print(f"[{i}/{len(ids)}] {t}: {len(players)} players", flush=True)

    with open(RAW / "squads.json", "w") as f:
        json.dump(squads, f, indent=1)
    print(f"\nwrote squads.json ({len(squads)} teams)", flush=True)
    if missing:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
