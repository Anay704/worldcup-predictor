"""Train and backtest the match-outcome models.

Two complementary models, evaluated walk-forward (train strictly before each
test window):
  1. Gradient-boosted W/D/L classifier -> headline win/draw/loss probabilities
  2. Gradient-boosted Poisson goals model -> full scoreline matrix (needed by
     the tournament simulator for goal difference, and for top-scorer odds)

Baselines: Elo-only multinomial logistic. A model only earns its keep if it
beats Elo out of sample.

Outputs:
  backend/models/artifacts/{outcome_gbm,goals_gbm}.joblib
  data/processed/backtest_metrics.json
"""

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import (
    HistGradientBoostingClassifier,
    HistGradientBoostingRegressor,
)
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss

ROOT = Path(__file__).resolve().parents[2]
PROC = ROOT / "data" / "processed"
ART = Path(__file__).resolve().parent / "artifacts"
ART.mkdir(exist_ok=True)

FEATURES = [
    "elo_home", "elo_away", "elo_diff_adj",
    "form5_pts_h", "form5_pts_a", "form10_pts_h", "form10_pts_a",
    "gf5_h", "ga5_h", "gf5_a", "ga5_a",
    "rest_h", "rest_a", "neutral",
    "is_friendly", "is_qualifier", "is_major", "is_wc",
    "exp_h", "exp_a",
]

# goals model: one row per team-in-match, attacker vs defender framing
GOAL_FEATURES = [
    "elo_att", "elo_def", "elo_diff_adj_att",
    "form5_att", "gf5_att", "ga5_def", "form5_def",
    "rest_att", "rest_def", "neutral", "is_home",
    "is_friendly", "is_qualifier", "is_major", "is_wc",
]

MAX_GOALS = 10


def brier(y_true, proba):
    onehot = np.eye(3)[y_true]
    return float(np.mean(np.sum((proba - onehot) ** 2, axis=1)))


def metrics(y_true, proba):
    return {
        "log_loss": float(log_loss(y_true, proba, labels=[0, 1, 2])),
        "brier": brier(np.asarray(y_true), proba),
        "accuracy": float(np.mean(np.argmax(proba, axis=1) == np.asarray(y_true))),
        "n": int(len(y_true)),
    }


def make_outcome_model():
    return HistGradientBoostingClassifier(
        max_iter=400, learning_rate=0.05, max_depth=4,
        min_samples_leaf=40, l2_regularization=2.0, random_state=7,
    )


def make_goals_model():
    return HistGradientBoostingRegressor(
        loss="poisson",
        max_iter=400, learning_rate=0.05, max_depth=4,
        min_samples_leaf=40, l2_regularization=2.0, random_state=7,
    )


def to_goal_rows(df):
    """Two attacker-perspective rows per match."""
    home = pd.DataFrame({
        "elo_att": df.elo_home, "elo_def": df.elo_away,
        "elo_diff_adj_att": df.elo_diff_adj,
        "form5_att": df.form5_pts_h, "gf5_att": df.gf5_h,
        "ga5_def": df.ga5_a, "form5_def": df.form5_pts_a,
        "rest_att": df.rest_h, "rest_def": df.rest_a,
        "neutral": df.neutral, "is_home": 1 - df.neutral,
        "is_friendly": df.is_friendly, "is_qualifier": df.is_qualifier,
        "is_major": df.is_major, "is_wc": df.is_wc,
        "goals": df.home_score,
    })
    away = pd.DataFrame({
        "elo_att": df.elo_away, "elo_def": df.elo_home,
        "elo_diff_adj_att": -df.elo_diff_adj,
        "form5_att": df.form5_pts_a, "gf5_att": df.gf5_a,
        "ga5_def": df.ga5_h, "form5_def": df.form5_pts_h,
        "rest_att": df.rest_a, "rest_def": df.rest_h,
        "neutral": df.neutral, "is_home": 0,
        "is_friendly": df.is_friendly, "is_qualifier": df.is_qualifier,
        "is_major": df.is_major, "is_wc": df.is_wc,
        "goals": df.away_score,
    })
    return pd.concat([home, away], ignore_index=True)


def poisson_pmf_matrix(mu_home, mu_away):
    g = np.arange(MAX_GOALS + 1)
    log_fact = np.cumsum(np.log(np.maximum(g, 1)))
    ph = np.exp(g * np.log(mu_home) - mu_home - log_fact)
    pa = np.exp(g * np.log(mu_away) - mu_away - log_fact)
    m = np.outer(ph, pa)
    return m / m.sum()


def poisson_wdl(mu_home, mu_away):
    m = poisson_pmf_matrix(mu_home, mu_away)
    return np.array([np.tril(m, -1).sum(), np.trace(m), np.triu(m, 1).sum()])


def eval_fold(df, train_mask, test_mask, label):
    tr, te = df[train_mask], df[test_mask]
    out = {"label": label, "train_n": len(tr), "test_n": len(te)}

    # Elo-only baseline
    base = LogisticRegression(max_iter=1000)
    base.fit(tr[["elo_diff_adj"]], tr.outcome)
    out["elo_baseline"] = metrics(te.outcome, base.predict_proba(te[["elo_diff_adj"]]))

    # Gradient-boosted classifier
    clf = make_outcome_model()
    clf.fit(tr[FEATURES], tr.outcome)
    proba_clf = clf.predict_proba(te[FEATURES])
    out["gbm_classifier"] = metrics(te.outcome, proba_clf)

    # Poisson goals -> outcome probs
    gtr = to_goal_rows(tr)
    reg = make_goals_model()
    reg.fit(gtr[GOAL_FEATURES], gtr.goals)
    gte = to_goal_rows(te)
    mu = reg.predict(gte[GOAL_FEATURES])
    mu_h, mu_a = mu[: len(te)], mu[len(te):]
    proba_poi = np.array(
        [poisson_wdl(max(h, 0.05), max(a, 0.05)) for h, a in zip(mu_h, mu_a)]
    )
    out["poisson_goals"] = metrics(te.outcome, proba_poi)
    out["goals_mae"] = float(np.mean(np.abs(mu - gte.goals)))

    # 50/50 blend
    out["blend"] = metrics(te.outcome, (proba_clf + proba_poi) / 2)

    # calibration bins for home-win probability (classifier)
    bins = np.linspace(0, 1, 11)
    idx = np.digitize(proba_clf[:, 0], bins) - 1
    calib = []
    for b in range(10):
        sel = idx == b
        if sel.sum() >= 5:
            calib.append({
                "bin": f"{bins[b]:.1f}-{bins[b+1]:.1f}",
                "predicted": float(proba_clf[sel, 0].mean()),
                "actual": float((te.outcome[sel] == 0).mean()),
                "n": int(sel.sum()),
            })
    out["calibration_home_win"] = calib
    return out


def main():
    df = pd.read_csv(PROC / "match_features.csv", parse_dates=["date"])
    df = df[df.date >= "2010-01-01"].reset_index(drop=True)
    print(f"training pool: {len(df)} matches 2010 → {df.date.max().date()}")

    folds = [
        ("WC 2022", df.date < "2022-11-20",
         (df.tournament == "FIFA World Cup") & (df.date.dt.year == 2022)),
        ("Euro+Copa 2024", df.date < "2024-06-14",
         df.tournament.isin(["UEFA Euro", "Copa América"])
         & (df.date.dt.year == 2024)),
        ("Last 12 months", df.date < "2025-06-09", df.date >= "2025-06-09"),
    ]

    results = []
    for label, trm, tem in folds:
        r = eval_fold(df, trm, tem, label)
        results.append(r)
        print(f"\n{label} (n={r['test_n']}):")
        for k in ("elo_baseline", "gbm_classifier", "poisson_goals", "blend"):
            m = r[k]
            print(f"  {k:15s} logloss={m['log_loss']:.4f} brier={m['brier']:.4f} "
                  f"acc={m['accuracy']:.3f}")

    # final models on everything
    clf = make_outcome_model()
    clf.fit(df[FEATURES], df.outcome)
    joblib.dump({"model": clf, "features": FEATURES}, ART / "outcome_gbm.joblib")

    g = to_goal_rows(df)
    reg = make_goals_model()
    reg.fit(g[GOAL_FEATURES], g.goals)
    joblib.dump({"model": reg, "features": GOAL_FEATURES}, ART / "goals_gbm.joblib")

    with open(PROC / "backtest_metrics.json", "w") as f:
        json.dump(results, f, indent=1)
    print("\nSaved artifacts + backtest_metrics.json")


if __name__ == "__main__":
    main()
