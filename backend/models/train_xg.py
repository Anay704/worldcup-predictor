"""Train the expected-goals (xG) model and build danger-zone analytics.

Goal/no-goal classifier on 48k StatsBomb open-data shots. Penalties are
excluded and assigned the empirical constant 0.76; shootout-period shots are
dropped. Post-shot information (deflections) is excluded to avoid leakage.

Validation: split by match (no same-game leakage), scored on log loss / AUC /
calibration, and benchmarked against StatsBomb's own xG on the same test set.

Outputs:
  backend/models/artifacts/xg_gbm.joblib
  data/processed/xg_metrics.json
  data/processed/shots_international.json   per-shot records for the UI
  data/processed/danger_zones.json          pitch-grid xG vs conversion
  data/processed/player_finishing.json      goals-minus-xG leaderboards
"""

import json
import math
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import log_loss, roc_auc_score

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"
ART = Path(__file__).resolve().parent / "artifacts"

PENALTY_XG = 0.76
GOAL_X, GOAL_Y = 120.0, 40.0
POST_LOW, POST_HIGH = 36.0, 44.0  # 8-yard goal mouth
INTERNATIONAL = {
    "World Cup 2018", "World Cup 2022", "Euro 2020", "Euro 2024",
    "Copa America 2024", "AFCON 2023",
}


def in_shot_cone(px, py, sx, sy):
    """Is point P inside the triangle (shot location, both posts)?"""
    def sign(ax, ay, bx, by, cx, cy):
        return (ax - cx) * (by - cy) - (bx - cx) * (ay - cy)

    d1 = sign(px, py, sx, sy, GOAL_X, POST_LOW)
    d2 = sign(px, py, GOAL_X, POST_LOW, GOAL_X, POST_HIGH)
    d3 = sign(px, py, GOAL_X, POST_HIGH, sx, sy)
    has_neg = (d1 < 0) or (d2 < 0) or (d3 < 0)
    has_pos = (d1 > 0) or (d2 > 0) or (d3 > 0)
    return not (has_neg and has_pos)


def freeze_frame_features(sx, sy, frame):
    gk_dist = np.nan
    gk_in_cone = 0
    n_opp_cone = 0
    nearest_opp = np.nan
    if frame:
        opp_dists = []
        for p in frame:
            if p.get("teammate"):
                continue
            px, py = p["location"][0], p["location"][1]
            d = math.hypot(px - sx, py - sy)
            is_gk = (p.get("position") or {}).get("name") == "Goalkeeper"
            if is_gk:
                gk_dist = math.hypot(GOAL_X - px, GOAL_Y - py)
                if in_shot_cone(px, py, sx, sy):
                    gk_in_cone = 1
            else:
                opp_dists.append(d)
                if in_shot_cone(px, py, sx, sy):
                    n_opp_cone += 1
        if opp_dists:
            nearest_opp = min(opp_dists)
    return gk_dist, gk_in_cone, n_opp_cone, nearest_opp


def build_frame():
    rows = []
    with open(RAW / "shots.jsonl") as f:
        for line in f:
            s = json.loads(line)
            if s["period"] == 5 or s["shot_type"] == "Penalty":
                continue
            if not s["location"]:
                continue
            sx, sy = s["location"][0], s["location"][1]
            dx, dy = GOAL_X - sx, GOAL_Y - sy
            dist = math.hypot(dx, dy)
            # angle subtended by the goal mouth
            angle = abs(math.atan2(8.0 * dx, dx * dx + dy * dy - 16.0))
            gk_dist, gk_cone, n_cone, near = freeze_frame_features(
                sx, sy, s["freeze_frame"])
            a = s["assist"] or {}
            rows.append({
                "match_id": s["match_id"],
                "competition": s["competition"],
                "team": s["team"], "player": s["player"],
                "x": sx, "y": sy,
                "goal": int(s["outcome"] == "Goal"),
                "statsbomb_xg": s["statsbomb_xg"],
                # geometry
                "dist": dist, "angle": angle,
                # body part / technique
                "is_head": int(s["body_part"] == "Head"),
                "is_other_body": int(s["body_part"] == "Other"),
                "tech_volley": int(s["technique"] in ("Volley", "Half Volley")),
                "tech_lob": int(s["technique"] == "Lob"),
                "tech_overhead": int(s["technique"] == "Overhead Kick"),
                "is_free_kick": int(s["shot_type"] == "Free Kick"),
                # context
                "first_time": int(s["first_time"]),
                "one_on_one": int(s["one_on_one"]),
                "open_goal": int(s["open_goal"]),
                "follows_dribble": int(s["follows_dribble"]),
                "under_pressure": int(s["under_pressure"]),
                "minute": s["minute"],
                "score_diff": s["score_for"] - s["score_against"],
                # play pattern
                "pp_corner": int(s["play_pattern"] == "From Corner"),
                "pp_free_kick": int(s["play_pattern"] == "From Free Kick"),
                "pp_counter": int(s["play_pattern"] == "From Counter"),
                "pp_throw_in": int(s["play_pattern"] == "From Throw In"),
                # assist
                "assisted": int(bool(s["assist"])),
                "a_cross": int(bool(a.get("cross"))),
                "a_cutback": int(bool(a.get("cut_back"))),
                "a_through": int(bool(a.get("through_ball"))),
                "a_high": int(a.get("height") == "High Pass"),
                # defenders
                "gk_dist_goal": gk_dist, "gk_in_cone": gk_cone,
                "n_def_cone": n_cone, "nearest_def": near,
            })
    return pd.DataFrame(rows)


FEATURES = [
    "dist", "angle", "is_head", "is_other_body",
    "tech_volley", "tech_lob", "tech_overhead", "is_free_kick",
    "first_time", "one_on_one", "open_goal", "follows_dribble",
    "under_pressure", "minute", "score_diff",
    "pp_corner", "pp_free_kick", "pp_counter", "pp_throw_in",
    "assisted", "a_cross", "a_cutback", "a_through", "a_high",
    "gk_dist_goal", "gk_in_cone", "n_def_cone", "nearest_def",
]


def main():
    df = build_frame()
    print(f"{len(df)} shots, {df.goal.mean()*100:.1f}% goals")

    rng = np.random.default_rng(7)
    match_ids = df.match_id.unique()
    test_matches = set(rng.choice(match_ids, size=len(match_ids) // 5,
                                  replace=False))
    test = df.match_id.isin(test_matches)
    tr, te = df[~test], df[test]
    print(f"train {len(tr)} / test {len(te)} (split by match)")

    clf = HistGradientBoostingClassifier(
        max_iter=500, learning_rate=0.05, max_depth=5,
        min_samples_leaf=50, l2_regularization=1.0, random_state=7,
    )
    clf.fit(tr[FEATURES], tr.goal)
    p = clf.predict_proba(te[FEATURES])[:, 1]

    has_sb = te.statsbomb_xg.notna()
    metrics = {
        "n_train": len(tr), "n_test": len(te),
        "ours": {
            "log_loss": float(log_loss(te.goal, p)),
            "auc": float(roc_auc_score(te.goal, p)),
        },
        "statsbomb_benchmark": {
            "log_loss": float(log_loss(te.goal[has_sb],
                                       te.statsbomb_xg[has_sb])),
            "auc": float(roc_auc_score(te.goal[has_sb],
                                       te.statsbomb_xg[has_sb])),
        },
        "correlation_with_statsbomb": float(
            np.corrcoef(p[has_sb], te.statsbomb_xg[has_sb])[0, 1]),
    }
    bins = np.linspace(0, 1, 11)
    idx = np.digitize(p, bins) - 1
    metrics["calibration"] = [
        {"bin": f"{bins[b]:.1f}-{bins[b+1]:.1f}",
         "predicted": float(p[idx == b].mean()),
         "actual": float(te.goal[idx == b].mean()),
         "n": int((idx == b).sum())}
        for b in range(10) if (idx == b).sum() >= 30
    ]
    print(json.dumps({k: metrics[k] for k in
                      ("ours", "statsbomb_benchmark",
                       "correlation_with_statsbomb")}, indent=1))

    # refit on everything, score every shot
    clf_full = HistGradientBoostingClassifier(
        max_iter=500, learning_rate=0.05, max_depth=5,
        min_samples_leaf=50, l2_regularization=1.0, random_state=7,
    )
    clf_full.fit(df[FEATURES], df.goal)
    df["xg"] = np.where(
        df.match_id.isin(test_matches),
        clf.predict_proba(df[FEATURES])[:, 1],     # honest OOS where possible
        clf_full.predict_proba(df[FEATURES])[:, 1],
    )
    joblib.dump({"model": clf_full, "features": FEATURES},
                ART / "xg_gbm.joblib")
    with open(PROC / "xg_metrics.json", "w") as f:
        json.dump(metrics, f, indent=1)

    # ---- analytics outputs ----
    intl = df[df.competition.isin(INTERNATIONAL)]
    shots_out = intl[["competition", "team", "player", "x", "y", "goal",
                      "xg", "dist"]].round(3)
    shots_out.to_json(PROC / "shots_international.json", orient="records")

    # danger-zone grid (attacking half, 12x8 cells)
    half = df[df.x >= 60]
    gx = np.clip(((half.x - 60) / 5).astype(int), 0, 11)
    gy = np.clip((half.y / 10).astype(int), 0, 7)
    grid = half.assign(gx=gx, gy=gy).groupby(["gx", "gy"]).agg(
        shots=("goal", "size"), goals=("goal", "sum"), xg=("xg", "mean"),
    ).reset_index()
    grid["conversion"] = grid.goals / grid.shots
    grid.round(4).to_json(PROC / "danger_zones.json", orient="records")

    # finishing skill: goals minus xG (min 30 shots overall, intl flagged)
    by_player = df.groupby(["player", "team"]).agg(
        shots=("goal", "size"), goals=("goal", "sum"), xg=("xg", "sum"),
    ).reset_index()
    by_player["g_minus_xg"] = by_player.goals - by_player.xg
    top = by_player[by_player.shots >= 30].sort_values(
        "g_minus_xg", ascending=False)
    by_team_intl = intl.groupby("team").agg(
        shots=("goal", "size"), goals=("goal", "sum"), xg=("xg", "sum"),
    ).reset_index()
    by_team_intl["g_minus_xg"] = by_team_intl.goals - by_team_intl.xg
    out = {
        "players": top.round(2).to_dict(orient="records"),
        "teams_international": by_team_intl.round(2).sort_values(
            "g_minus_xg", ascending=False).to_dict(orient="records"),
    }
    with open(PROC / "player_finishing.json", "w") as f:
        json.dump(out, f, indent=1)

    print("\nBest finishers (goals - xG, min 30 shots):")
    for r in top.head(8).itertuples():
        print(f"  {r.player:30s} {r.team:18s} "
              f"{r.goals:3.0f} goals vs {r.xg:5.1f} xG  (+{r.g_minus_xg:.1f})")
    print("\nwrote xg artifacts + analytics")


if __name__ == "__main__":
    main()
