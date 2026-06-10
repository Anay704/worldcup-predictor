"""Build point-in-time match features for the outcome model.

Replays all internationals since 1872 chronologically, maintaining
World-Football-Elo-style ratings (K scaled by tournament importance and goal
margin, +100 home advantage when not neutral) and rolling form state. Every
feature is computed strictly *before* the match it describes — no leakage.

Output:
  data/processed/match_features.csv   one row per match from 2009 onward
  data/processed/current_state.json   latest Elo + form per team (for the sim)
"""

import json
from collections import defaultdict, deque
from pathlib import Path

import numpy as np
import pandas as pd

RAW = Path(__file__).resolve().parents[2] / "data" / "raw"
PROC = Path(__file__).resolve().parents[2] / "data" / "processed"
PROC.mkdir(parents=True, exist_ok=True)

FEATURE_START = pd.Timestamp("2009-01-01")

MAJOR_FINALS = (
    "FIFA World Cup",
    "UEFA Euro",
    "Copa América",
    "African Cup of Nations",
    "AFC Asian Cup",
    "Gold Cup",
    "CONCACAF Championship",
    "Confederations Cup",
    "Oceania Nations Cup",
)


def k_factor(tournament):
    t = tournament or ""
    if "qualification" in t:
        return 40
    if t == "FIFA World Cup":
        return 60
    if t in MAJOR_FINALS:
        return 50
    if "Nations League" in t:
        return 40
    if t == "Friendly":
        return 20
    return 30


def margin_multiplier(diff):
    if diff <= 1:
        return 1.0
    if diff == 2:
        return 1.5
    return (11 + diff) / 8


def form_mean(hist, n, idx):
    if len(hist) < 3:
        return np.nan
    vals = [h[idx] for h in list(hist)[-n:]]
    return float(np.mean(vals))


def main():
    df = pd.read_csv(RAW / "results.csv", parse_dates=["date"])
    df = df.dropna(subset=["home_score", "away_score"])
    df = df.sort_values("date").reset_index(drop=True)
    print(f"{len(df)} matches, {df.date.min().date()} → {df.date.max().date()}")

    elo = defaultdict(lambda: 1500.0)
    hist = defaultdict(lambda: deque(maxlen=10))  # (points, gf, ga)
    last_date = {}
    n_matches = defaultdict(int)

    rows = []
    for r in df.itertuples():
        h, a = r.home_team, r.away_team
        hs, as_ = int(r.home_score), int(r.away_score)
        neutral = bool(r.neutral)
        eh, ea = elo[h], elo[a]

        if r.date >= FEATURE_START:
            rest_h = (r.date - last_date[h]).days if h in last_date else np.nan
            rest_a = (r.date - last_date[a]).days if a in last_date else np.nan
            t = r.tournament
            rows.append(
                {
                    "date": r.date.date(),
                    "tournament": t,
                    "home_team": h,
                    "away_team": a,
                    "home_score": hs,
                    "away_score": as_,
                    "outcome": 0 if hs > as_ else (1 if hs == as_ else 2),
                    "neutral": int(neutral),
                    "elo_home": eh,
                    "elo_away": ea,
                    "elo_diff_adj": eh - ea + (0 if neutral else 100),
                    "form5_pts_h": form_mean(hist[h], 5, 0),
                    "form5_pts_a": form_mean(hist[a], 5, 0),
                    "form10_pts_h": form_mean(hist[h], 10, 0),
                    "form10_pts_a": form_mean(hist[a], 10, 0),
                    "gf5_h": form_mean(hist[h], 5, 1),
                    "ga5_h": form_mean(hist[h], 5, 2),
                    "gf5_a": form_mean(hist[a], 5, 1),
                    "ga5_a": form_mean(hist[a], 5, 2),
                    "rest_h": min(rest_h, 365) if not np.isnan(rest_h) else np.nan,
                    "rest_a": min(rest_a, 365) if not np.isnan(rest_a) else np.nan,
                    "is_friendly": int(t == "Friendly"),
                    "is_qualifier": int("qualification" in t),
                    "is_major": int(t in MAJOR_FINALS),
                    "is_wc": int(t == "FIFA World Cup"),
                    "exp_h": n_matches[h],
                    "exp_a": n_matches[a],
                }
            )

        # --- update state (after snapshot) ---
        we = 1.0 / (1.0 + 10 ** (-((eh + (0 if neutral else 100)) - ea) / 400.0))
        res = 1.0 if hs > as_ else (0.5 if hs == as_ else 0.0)
        delta = k_factor(r.tournament) * margin_multiplier(abs(hs - as_)) * (res - we)
        elo[h] = eh + delta
        elo[a] = ea - delta

        pts_h = 3 if hs > as_ else (1 if hs == as_ else 0)
        hist[h].append((pts_h, hs, as_))
        hist[a].append((3 - pts_h if pts_h != 1 else 1, as_, hs))
        last_date[h] = last_date[a] = r.date
        n_matches[h] += 1
        n_matches[a] += 1

    out = pd.DataFrame(rows)
    out.to_csv(PROC / "match_features.csv", index=False)
    print(f"wrote {len(out)} feature rows → match_features.csv")

    state = {
        team: {
            "elo": elo[team],
            "form5_pts": form_mean(hist[team], 5, 0),
            "form10_pts": form_mean(hist[team], 10, 0),
            "gf5": form_mean(hist[team], 5, 1),
            "ga5": form_mean(hist[team], 5, 2),
            "exp": n_matches[team],
            "last_match": str(last_date[team].date()),
        }
        for team in elo
    }
    with open(PROC / "current_state.json", "w") as f:
        json.dump(state, f, indent=1)

    top = sorted(state.items(), key=lambda kv: -kv[1]["elo"])[:15]
    print("\nTop 15 Elo (sanity check):")
    for i, (team, s) in enumerate(top, 1):
        print(f"{i:3d}. {team:20s} {s['elo']:7.1f}  (last: {s['last_match']})")


if __name__ == "__main__":
    main()
