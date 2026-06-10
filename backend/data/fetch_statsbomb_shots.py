"""Download StatsBomb open-data events and extract shot-level data for xG modeling.

Streams per-match event files and keeps only shot events (enriched with the
assisting pass and live score state), so the multi-GB raw event corpus never
hits disk. Output:
  data/raw/shots.jsonl    one line per shot
  data/raw/matches.jsonl  one line per match
"""

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

BASE = "https://raw.githubusercontent.com/statsbomb/open-data/master/data"
RAW_DIR = Path(__file__).resolve().parents[2] / "data" / "raw"
RAW_DIR.mkdir(parents=True, exist_ok=True)

# (competition_id, season_id, label) — men's tournaments + full club seasons
# for shot volume. International tournaments are the modeling target; club
# seasons add unbiased volume (no single-team skew like the La Liga/Barça set).
COMPETITIONS = [
    (43, 3, "World Cup 2018"),
    (43, 106, "World Cup 2022"),
    (55, 43, "Euro 2020"),
    (55, 282, "Euro 2024"),
    (223, 282, "Copa America 2024"),
    (1267, 107, "AFCON 2023"),
    (9, 281, "Bundesliga 2023/24"),
    (7, 235, "Ligue 1 2022/23"),
    (44, 107, "MLS 2023"),
    # Complete Big-5 league seasons (2015/16 full-season open-data release)
    (2, 27, "Premier League 2015/16"),
    (11, 27, "La Liga 2015/16"),
    (9, 27, "Bundesliga 2015/16"),
    (12, 27, "Serie A 2015/16"),
    (7, 27, "Ligue 1 2015/16"),
]

session = requests.Session()


def get_json(url):
    last_err = None
    for attempt in range(4):
        try:
            r = session.get(url, timeout=45)
            if r.status_code == 200:
                return r.json()
            last_err = f"HTTP {r.status_code}"
        except requests.RequestException as e:
            last_err = str(e)
        time.sleep(2**attempt)
    raise RuntimeError(f"failed after retries: {url} ({last_err})")


def extract_match_shots(match, comp_label):
    """Fetch one match's events, return (match_row, [shot_rows])."""
    match_id = match["match_id"]
    events = get_json(f"{BASE}/events/{match_id}.json")

    home = match["home_team"]["home_team_name"]
    away = match["away_team"]["away_team_name"]
    match_row = {
        "match_id": match_id,
        "competition": comp_label,
        "date": match.get("match_date"),
        "stage": (match.get("competition_stage") or {}).get("name"),
        "home_team": home,
        "away_team": away,
        "home_score": match.get("home_score"),
        "away_score": match.get("away_score"),
    }

    passes_by_id = {
        e["id"]: e for e in events if e.get("type", {}).get("name") == "Pass"
    }

    shots = []
    score = {home: 0, away: 0}
    for e in events:
        etype = e.get("type", {}).get("name")
        team = e.get("team", {}).get("name")

        if etype == "Own Goal For":
            score[team] = score.get(team, 0) + 1
            continue
        if etype != "Shot":
            continue

        shot = e.get("shot", {})
        opponent = away if team == home else home
        row = {
            "match_id": match_id,
            "competition": comp_label,
            "date": match.get("match_date"),
            "team": team,
            "opponent": opponent,
            "player": e.get("player", {}).get("name"),
            "player_id": e.get("player", {}).get("id"),
            "position": e.get("position", {}).get("name"),
            "period": e.get("period"),
            "minute": e.get("minute"),
            "second": e.get("second"),
            "play_pattern": e.get("play_pattern", {}).get("name"),
            "location": e.get("location"),
            "under_pressure": bool(e.get("under_pressure")),
            "score_for": score.get(team, 0),
            "score_against": score.get(opponent, 0),
            "outcome": shot.get("outcome", {}).get("name"),
            "body_part": shot.get("body_part", {}).get("name"),
            "technique": shot.get("technique", {}).get("name"),
            "shot_type": shot.get("type", {}).get("name"),
            "first_time": bool(shot.get("first_time")),
            "one_on_one": bool(shot.get("one_on_one")),
            "open_goal": bool(shot.get("open_goal")),
            "aerial_won": bool(shot.get("aerial_won")),
            "follows_dribble": bool(shot.get("follows_dribble")),
            "deflected": bool(shot.get("deflected")),
            "statsbomb_xg": shot.get("statsbomb_xg"),
            "freeze_frame": shot.get("freeze_frame"),
        }

        key_pass = passes_by_id.get(shot.get("key_pass_id"))
        if key_pass:
            p = key_pass.get("pass", {})
            row["assist"] = {
                "height": p.get("height", {}).get("name"),
                "type": p.get("type", {}).get("name"),
                "technique": p.get("technique", {}).get("name"),
                "body_part": p.get("body_part", {}).get("name"),
                "cross": bool(p.get("cross")),
                "cut_back": bool(p.get("cut_back")),
                "switch": bool(p.get("switch")),
                "through_ball": bool(p.get("through_ball")),
                "length": p.get("length"),
            }
        else:
            row["assist"] = None

        if row["outcome"] == "Goal":
            score[team] = score.get(team, 0) + 1
        shots.append(row)

    return match_row, shots


def main():
    all_matches, all_shots, failures = [], [], []

    # Resumable: skip matches already captured in a previous run.
    seen = set()
    matches_path = RAW_DIR / "matches.jsonl"
    if matches_path.exists():
        with open(matches_path) as f:
            seen = {json.loads(line)["match_id"] for line in f if line.strip()}
        print(f"Resuming: {len(seen)} matches already fetched", flush=True)

    for comp_id, season_id, label in COMPETITIONS:
        matches = [
            m
            for m in get_json(f"{BASE}/matches/{comp_id}/{season_id}.json")
            if m["match_id"] not in seen
        ]
        if not matches:
            continue
        print(f"{label}: {len(matches)} matches", flush=True)

        done = 0
        with ThreadPoolExecutor(max_workers=8) as pool:
            futures = {
                pool.submit(extract_match_shots, m, label): m["match_id"]
                for m in matches
            }
            for fut in as_completed(futures):
                try:
                    match_row, shots = fut.result()
                    all_matches.append(match_row)
                    all_shots.extend(shots)
                except Exception as e:
                    failures.append((futures[fut], str(e)))
                done += 1
                if done % 50 == 0:
                    print(f"  {label}: {done}/{len(matches)}", flush=True)

    with open(RAW_DIR / "shots.jsonl", "a") as f:
        for s in all_shots:
            f.write(json.dumps(s) + "\n")
    with open(matches_path, "a") as f:
        for m in all_matches:
            f.write(json.dumps(m) + "\n")

    print(f"\nDone: +{len(all_matches)} matches, +{len(all_shots)} shots", flush=True)
    if failures:
        print(f"FAILED matches ({len(failures)}):", flush=True)
        for mid, err in failures:
            print(f"  {mid}: {err}", flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
