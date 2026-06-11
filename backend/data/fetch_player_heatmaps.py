"""Per-player action heatmaps from StatsBomb open event data.

Streams the same international tournaments used elsewhere (WC 2018/22,
Euro 2020/24, Copa América 2024, AFCON 2023) and aggregates every located
action a player takes — passes, ball receipts, carries, dribbles, shots —
into a 12x8 full-pitch grid (attacking left → right, StatsBomb 120x80).

Output: data/processed/player_heatmaps.json
  {player: {"grid": [96 ints, row-major x-cell*8 + y-cell],
            "events": n, "matches": n, "team": most-frequent-team}}
"""

import json
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

BASE = "https://raw.githubusercontent.com/statsbomb/open-data/master/data"
PROC = Path(__file__).resolve().parents[2] / "data" / "processed"

COMPETITIONS = [
    (43, 3), (43, 106),      # World Cup 2018, 2022
    (55, 43), (55, 282),     # Euro 2020, 2024
    (223, 282),              # Copa América 2024
    (1267, 107),             # AFCON 2023
]
ACTION_TYPES = {"Pass", "Ball Receipt*", "Carry", "Dribble", "Shot"}

session = requests.Session()


def get(url):
    for attempt in range(4):
        try:
            r = session.get(url, timeout=45)
            if r.status_code == 200:
                return r.json()
        except requests.RequestException:
            pass
        time.sleep(2 ** attempt)
    raise RuntimeError(f"failed: {url}")


def match_grids(match_id):
    grids = defaultdict(lambda: [0] * 96)
    teams = {}
    for e in get(f"{BASE}/events/{match_id}.json"):
        if e.get("type", {}).get("name") not in ACTION_TYPES:
            continue
        loc = e.get("location")
        player = e.get("player", {}).get("name")
        if not loc or not player:
            continue
        gx = min(int(loc[0] // 10), 11)
        gy = min(int(loc[1] // 10), 7)
        grids[player][gx * 8 + gy] += 1
        teams[player] = e.get("team", {}).get("name")
    return grids, teams


def main():
    matches = []
    for comp_id, season_id in COMPETITIONS:
        matches += [m["match_id"]
                    for m in get(f"{BASE}/matches/{comp_id}/{season_id}.json")]
    print(f"{len(matches)} matches", flush=True)

    totals = defaultdict(lambda: [0] * 96)
    match_counts = Counter()
    team_votes = defaultdict(Counter)
    done = 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(match_grids, mid): mid for mid in matches}
        for fut in as_completed(futures):
            grids, teams = fut.result()
            for player, grid in grids.items():
                t = totals[player]
                for i, v in enumerate(grid):
                    t[i] += v
                match_counts[player] += 1
                team_votes[player][teams[player]] += 1
            done += 1
            if done % 50 == 0:
                print(f"  {done}/{len(matches)}", flush=True)

    out = {
        player: {
            "grid": grid,
            "events": sum(grid),
            "matches": match_counts[player],
            "team": team_votes[player].most_common(1)[0][0],
        }
        for player, grid in totals.items()
    }
    with open(PROC / "player_heatmaps.json", "w") as f:
        json.dump(out, f)
    print(f"wrote heatmaps for {len(out)} players", flush=True)


if __name__ == "__main__":
    main()
