"""Ingest real WC 2026 results and refresh model state.

1. Re-downloads the fixture feed (scores fill in as matches finish) and the
   international results/goalscorers datasets.
2. Writes data/results_2026.json: completed matches + knockout pairings whose
   real teams are known.
3. Rebuilds Elo/form state so remaining-match predictions reflect the
   tournament so far.

Run after any matchday — or let the API server trigger it automatically when
it sees a match go final.
"""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_wc2026 import NAME_MAP  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"

FEED = "https://fixturedownload.com/feed/json/fifa-world-cup-2026"
MARTJ42 = "https://raw.githubusercontent.com/martj42/international_results/master"

PLACEHOLDERS = ("To be announced",)


def canon(name, known):
    name = NAME_MAP.get(name, name)
    return name if name in known else None


def main():
    state = json.load(open(ROOT / "data" / "processed" / "current_state.json"))
    known = set(state)

    feed = requests.get(FEED, timeout=30).json()
    with open(RAW / "wc2026_fixtures.json", "w") as f:
        json.dump(feed, f)

    completed, known_knockout = {}, []
    for m in feed:
        home, away = canon(m["HomeTeam"], known), canon(m["AwayTeam"], known)
        if not home or not away:
            continue  # knockout slot codes / placeholders
        if m["RoundNumber"] >= 4:
            known_knockout.append({
                "match": m["MatchNumber"], "home": home, "away": away,
                "date": m["DateUtc"][:10], "venue": m["Location"],
                "round": m["RoundNumber"],
            })
        if m["HomeTeamScore"] is not None and m["AwayTeamScore"] is not None:
            winner = canon(m["Winner"], known) if m.get("Winner") else None
            completed[str(m["MatchNumber"])] = {
                "home": home, "away": away,
                "home_goals": int(m["HomeTeamScore"]),
                "away_goals": int(m["AwayTeamScore"]),
                "winner": winner,
                "group": (m.get("Group") or "").replace("Group ", "") or None,
            }

    out = {
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "completed": completed,
        "known_knockout": known_knockout,
    }
    with open(ROOT / "data" / "results_2026.json", "w") as f:
        json.dump(out, f, indent=1)
    print(f"results_2026.json: {len(completed)} completed, "
          f"{len(known_knockout)} knockout pairings known", flush=True)

    # refresh historical datasets (Elo/form/goalscorer state)
    for fname in ("results.csv", "goalscorers.csv", "shootouts.csv"):
        r = requests.get(f"{MARTJ42}/{fname}", timeout=60)
        r.raise_for_status()
        (RAW / fname).write_bytes(r.content)
    print("refreshed martj42 datasets", flush=True)

    import build_features
    build_features.main()


if __name__ == "__main__":
    main()
