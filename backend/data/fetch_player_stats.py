"""Warm the player-stats caches (Wikipedia career tables + FBref attempt).

The API scrapes on-demand with a 24h cache, so this is optional — run it to
pre-warm a whole squad before a matchday so player pages load instantly.

Usage:
  fetch_player_stats.py --team Argentina
  fetch_player_stats.py --all          # every squad (slow, ~15 min)
"""

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fbref            # noqa: E402
import wiki_player      # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--team")
    ap.add_argument("--all", action="store_true")
    args = ap.parse_args()

    squads = json.load(open(ROOT / "data" / "raw" / "squads.json"))
    teams = list(squads) if args.all else [args.team]
    if not teams or teams == [None]:
        ap.error("pass --team NAME or --all")

    for team in teams:
        players = squads[team]["players"]
        print(f"{team}: {len(players)} players", flush=True)
        for p in players:
            career = wiki_player.get_career(p["wiki"]) if p.get("wiki") else []
            fb = fbref.get_player_stats(p["name"])
            print(f"  {p['name']:30s} career rows: {len(career):2d}  "
                  f"fbref: {'yes' if fb['data'] else 'no'}", flush=True)
            time.sleep(0.3)


if __name__ == "__main__":
    main()
