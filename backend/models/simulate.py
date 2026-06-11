"""Monte Carlo simulation of the 2026 World Cup.

Per-match probabilities are the backtested 50/50 blend of the W/D/L classifier
and the Poisson goals model. Scorelines are sampled from the Poisson score
matrix *conditional* on the sampled W/D/L outcome, so headline probabilities
match the blend exactly. Knockout draws go to ET/pens with the favorite's
edge shrunk toward a coin flip.

Top-scorer odds: each simulated team-goal tally is distributed across the
team's recent national-team scorers (multinomial on 3-year goal shares, with
an "other squad players" bucket). Refined once real squads arrive via API.

Output: data/processed/simulation.json
"""

import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
PROC = ROOT / "data" / "processed"
ART = Path(__file__).resolve().parent / "artifacts"

N_SIMS = 10_000
MAX_GOALS = 10
HOSTS = {"Mexico", "Canada", "United States"}
TOURNAMENT_REST = 5.0
SHOOTOUT_SHRINK = 0.6  # pull ET/pens win prob toward 0.5
rng = np.random.default_rng(7)

state = json.load(open(PROC / "current_state.json"))
wc = json.load(open(ROOT / "data" / "wc2026.json"))
clf_pack = joblib.load(ART / "outcome_gbm.joblib")
reg_pack = joblib.load(ART / "goals_gbm.joblib")

# real tournament results: completed matches are taken as fact, only the
# remainder is simulated
_results_path = ROOT / "data" / "results_2026.json"
if _results_path.exists():
    _res = json.load(open(_results_path))
    COMPLETED = {int(k): v for k, v in _res["completed"].items()}
    KNOWN_KNOCKOUT = _res["known_knockout"]
else:
    COMPLETED, KNOWN_KNOCKOUT = {}, []

TEAMS = sorted({t for g in wc["groups"].values() for t in g})
GROUP_OF = {t: g for g, teams in wc["groups"].items() for t in teams}


def team_feats(t):
    s = state[t]
    return {
        "elo": s["elo"], "form5": s["form5_pts"], "form10": s["form10_pts"],
        "gf5": s["gf5"], "ga5": s["ga5"], "exp": s["exp"],
    }


def match_row(home, away, neutral):
    h, a = team_feats(home), team_feats(away)
    adv = 0 if neutral else 100
    clf_row = [
        h["elo"], a["elo"], h["elo"] - a["elo"] + adv,
        h["form5"], a["form5"], h["form10"], a["form10"],
        h["gf5"], h["ga5"], a["gf5"], a["ga5"],
        TOURNAMENT_REST, TOURNAMENT_REST, int(neutral),
        0, 0, 1, 1, h["exp"], a["exp"],
    ]
    goal_rows = [
        [h["elo"], a["elo"], h["elo"] - a["elo"] + adv,
         h["form5"], h["gf5"], a["ga5"], a["form5"],
         TOURNAMENT_REST, TOURNAMENT_REST, int(neutral), int(not neutral),
         0, 0, 1, 1],
        [a["elo"], h["elo"], a["elo"] - h["elo"] - adv,
         a["form5"], a["gf5"], h["ga5"], h["form5"],
         TOURNAMENT_REST, TOURNAMENT_REST, int(neutral), 0,
         0, 0, 1, 1],
    ]
    return clf_row, goal_rows


def poisson_matrix(mu_h, mu_a):
    g = np.arange(MAX_GOALS + 1)
    log_fact = np.cumsum(np.log(np.maximum(g, 1)))
    ph = np.exp(g * np.log(mu_h) - mu_h - log_fact)
    pa = np.exp(g * np.log(mu_a) - mu_a - log_fact)
    m = np.outer(ph, pa)
    return m / m.sum()


class PairCache:
    """Precomputed probabilities + conditional score samplers per pairing."""

    def __init__(self):
        self.cache = {}

    def get(self, home, away, neutral=True):
        key = (home, away, neutral)
        if key in self.cache:
            return self.cache[key]
        clf_row, goal_rows = match_row(home, away, neutral)
        proba_clf = clf_pack["model"].predict_proba(
            pd.DataFrame([clf_row], columns=clf_pack["features"]))[0]
        mu = reg_pack["model"].predict(
            pd.DataFrame(goal_rows, columns=reg_pack["features"]))
        mu_h, mu_a = max(mu[0], 0.05), max(mu[1], 0.05)
        m = poisson_matrix(mu_h, mu_a)
        proba_poi = np.array(
            [np.tril(m, -1).sum(), np.trace(m), np.triu(m, 1).sum()])
        blend = (proba_clf + proba_poi) / 2

        flat = m.flatten()
        gi, gj = np.meshgrid(np.arange(MAX_GOALS + 1),
                             np.arange(MAX_GOALS + 1), indexing="ij")
        regions = [(gi > gj).flatten(), (gi == gj).flatten(),
                   (gi < gj).flatten()]
        samplers = []
        for reg_mask in regions:
            w = flat * reg_mask
            samplers.append((np.cumsum(w / w.sum()), None))
        entry = {
            "blend": blend, "mu": (mu_h, mu_a), "matrix": m,
            "samplers": samplers,
        }
        self.cache[key] = entry
        return entry

    def sample_score(self, entry):
        outcome = int(rng.choice(3, p=entry["blend"]))
        cum, _ = entry["samplers"][outcome]
        idx = int(np.searchsorted(cum, rng.random()))
        return outcome, idx // (MAX_GOALS + 1), idx % (MAX_GOALS + 1)


pairs = PairCache()


def knockout_winner(home, away):
    e = pairs.get(home, away, neutral=True)
    outcome, gh, ga = pairs.sample_score(e)
    goals = (home, gh), (away, ga)
    if outcome == 0:
        return home, goals
    if outcome == 2:
        return away, goals
    p_win, p_loss = e["blend"][0], e["blend"][2]
    p_h = p_win / (p_win + p_loss)
    p_h = 0.5 + (p_h - 0.5) * SHOOTOUT_SHRINK
    return (home if rng.random() < p_h else away), goals


def rank_group(teams, results):
    """FIFA-style: points, GD, GF, head-to-head (2-way), then random."""
    stats = {t: [0, 0, 0, rng.random()] for t in teams}  # pts, gd, gf, salt
    for (h, a), (gh, ga) in results.items():
        stats[h][1] += gh - ga; stats[a][1] += ga - gh
        stats[h][2] += gh; stats[a][2] += ga
        if gh > ga:
            stats[h][0] += 3
        elif gh < ga:
            stats[a][0] += 3
        else:
            stats[h][0] += 1; stats[a][0] += 1
    order = sorted(teams, key=lambda t: tuple(stats[t]), reverse=True)
    for i in range(len(order) - 1):  # 2-way head-to-head correction
        t1, t2 = order[i], order[i + 1]
        if stats[t1][:3] == stats[t2][:3]:
            res = results.get((t1, t2)) or tuple(
                reversed(results.get((t2, t1), ())))
            if res and res[0] < res[1]:
                order[i], order[i + 1] = t2, t1
    return order, stats


def allocate_thirds(qualified_groups, slots):
    """Backtracking match of 8 third-placed groups to constrained R32 slots."""
    slots = sorted(slots, key=lambda s: len(set(s["allowed"])
                                            & set(qualified_groups)))
    assignment = {}

    def solve(i, used):
        if i == len(slots):
            return True
        for g in slots[i]["allowed"]:
            if g in qualified_groups and g not in used:
                assignment[slots[i]["match"]] = g
                if solve(i + 1, used | {g}):
                    return True
                del assignment[slots[i]["match"]]
        return False

    solve(0, set())
    return assignment


import unicodedata


def _norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return s.lower().replace("-", " ").strip()


POSITION_PRIOR = {
    "Attacker": 0.45, "Midfielder": 0.18, "Defender": 0.05, "Goalkeeper": 0.005,
}


def _match_keys(squad):
    """Lookup keys per squad player: full name, 'f. surname', surname."""
    keys = {}
    for p in squad:
        n = _norm(p["name"])
        parts = n.replace(".", "").split()
        keys.setdefault(n, []).append(p)
        if len(parts) >= 2:
            keys.setdefault(f"{parts[0][0]} {parts[-1]}", []).append(p)
            keys.setdefault(parts[-1], []).append(p)
    return keys


def _match_player(keys, scorer):
    sn = _norm(scorer)
    parts = sn.split()
    cands = (keys.get(sn)
             or (keys.get(f"{parts[0][0]} {parts[-1]}") if parts else None)
             or (keys.get(parts[-1]) if parts else None))
    if not cands:
        return None
    return max(cands, key=lambda p: POSITION_PRIOR.get(p.get("position"), 0.1))


def load_actual_goals(keymaps):
    """Per-player goals already scored at this World Cup (squad-name keyed)."""
    gs = pd.read_csv(ROOT / "data" / "raw" / "goalscorers.csv",
                     parse_dates=["date"])
    # tournament window, WC participants on both sides (no column for
    # tournament in this dataset)
    wc_teams = set(TEAMS)
    gs = gs[(gs.date >= "2026-06-11") & (gs.own_goal != True)  # noqa: E712
            & gs.home_team.isin(wc_teams) & gs.away_team.isin(wc_teams)]
    by_player, by_team = defaultdict(float), defaultdict(float)
    for r in gs.itertuples():
        if r.team not in keymaps:
            continue
        p = _match_player(keymaps[r.team], r.scorer)
        name = p["name"] if p else r.scorer
        by_player[(name, r.team)] += 1
        by_team[r.team] += 1
    return by_player, by_team


def load_scorer_shares():
    """Goal shares over the actual 26-man squads.

    Each squad player gets (matched NT goals since mid-2023) + a
    position-based prior, so named depth players carry realistic mass and
    retired/unselected scorers are excluded entirely. Falls back to the
    history-only method for any team missing squad data.
    """
    gs = pd.read_csv(ROOT / "data" / "raw" / "goalscorers.csv",
                     parse_dates=["date"])
    gs = gs[(gs.date >= "2023-06-01") & (gs.own_goal != True)]  # noqa: E712
    squads_path = ROOT / "data" / "raw" / "squads.json"
    squads = json.load(open(squads_path)) if squads_path.exists() else {}
    photos_path = PROC / "player_photos.json"
    photo_map = json.load(open(photos_path)) if photos_path.exists() else {}

    shares, photos, keymaps = {}, {}, {}
    for team in TEAMS:
        counts = gs[gs.team == team].scorer.value_counts()
        squad = squads.get(team, {}).get("players", [])
        if not squad:
            total = counts.sum()
            if total == 0:
                shares[team] = (["(squad)"], np.array([1.0]))
                continue
            names = list(counts.index[:12]) + ["(squad)"]
            vals = np.append(counts.values[:12].astype(float), 0.0) + 0.5
            shares[team] = (names, vals / vals.sum())
            continue

        keys = _match_keys(squad)
        keymaps[team] = keys

        goals = {p["name"]: 0.0 for p in squad}
        for scorer, n_goals in counts.items():
            best = _match_player(keys, scorer)
            if best:
                goals[best["name"]] += float(n_goals)

        names, vals = [], []
        for p in squad:
            names.append(p["name"])
            vals.append(goals[p["name"]]
                        + POSITION_PRIOR.get(p.get("position"), 0.1))
            photo = photo_map.get(f"{team}|{p['name']}")
            if photo:
                photos[(p["name"], team)] = photo
        vals = np.array(vals)
        shares[team] = (names, vals / vals.sum())
    return shares, photos, keymaps


def main():
    print("precomputing pairings...", flush=True)
    group_entries = {}
    for f in wc["group_fixtures"]:
        neutral = f["home"] not in HOSTS
        group_entries[f["match"]] = (f, pairs.get(f["home"], f["away"],
                                                  neutral))

    r32_slots_thirds = [
        {"match": m["match"], "allowed": list(m["away_slot"][1:])}
        for m in wc["r32"] if m["away_slot"].startswith("3")
    ]

    shares, photos, keymaps = load_scorer_shares()
    actual_player, actual_team = load_actual_goals(keymaps)
    counters = {t: defaultdict(int) for t in TEAMS}
    exp_pts = defaultdict(float)
    player_goals = defaultdict(list)  # (player, team) -> per-sim totals
    champion_count = defaultdict(int)

    print(f"running {N_SIMS} simulations...", flush=True)
    for sim in range(N_SIMS):
        team_goals = defaultdict(int)

        # --- group stage (played matches fixed to actual scores) ---
        results_by_group = defaultdict(dict)
        for f, entry in group_entries.values():
            res = COMPLETED.get(f["match"])
            if res:
                gh, ga = res["home_goals"], res["away_goals"]
            else:
                _, gh, ga = pairs.sample_score(entry)
            results_by_group[f["group"]][(f["home"], f["away"])] = (gh, ga)
            team_goals[f["home"]] += gh
            team_goals[f["away"]] += ga

        standings = {}
        thirds = {}
        for g, teams in wc["groups"].items():
            order, stats = rank_group(teams, results_by_group[g])
            standings[g] = order
            thirds[g] = order[2]
            for pos, t in enumerate(order):
                exp_pts[t] += stats[t][0] / N_SIMS
                if pos <= 1:
                    counters[t]["group_top2"] += 1
                if pos == 0:
                    counters[t]["group_win"] += 1

        third_stats = {
            g: rank_group(wc["groups"][g],
                          results_by_group[g])[1][thirds[g]]
            for g in wc["groups"]
        }
        best8 = sorted(third_stats, key=lambda g: tuple(third_stats[g]),
                       reverse=True)[:8]
        third_assign = allocate_thirds(best8, r32_slots_thirds)

        # --- knockout ---
        slot_team = {}
        for g, order in standings.items():
            slot_team[f"1{g}"] = order[0]
            slot_team[f"2{g}"] = order[1]
        winners, losers = {}, {}

        def resolve(code, match_num):
            if code.startswith("W"):
                return winners[int(code[1:])]
            if code.startswith("L"):
                return losers[int(code[1:])]
            if code.startswith("3"):
                return standings[third_assign[match_num]][2]
            return slot_team[code]

        for m in wc["r32"] + wc["knockout"]:
            res = COMPLETED.get(m["match"])
            if res:
                # real knockout result: teams and winner are facts
                home, away = res["home"], res["away"]
                gh, ga = res["home_goals"], res["away_goals"]
                team_goals[home] += gh
                team_goals[away] += ga
                w = res["winner"] or (home if gh > ga else
                                      away if ga > gh else None)
                if w is None:  # drawn, shootout winner not in feed yet
                    w, _ = knockout_winner(home, away)
            else:
                home = resolve(m["home_slot"], m["match"])
                away = resolve(m["away_slot"], m["match"])
                w, goals = knockout_winner(home, away)
                for t, gl in goals:
                    team_goals[t] += gl
            winners[m["match"]] = w
            losers[m["match"]] = home if w == away else away

        # stage counters
        for t in {winners[m["match"]] for m in wc["r32"]}:
            counters[t]["r16"] += 1
        for n in (89, 90, 91, 92, 93, 94, 95, 96):
            counters[winners[n]]["qf"] += 1
        for n in (97, 98, 99, 100):
            counters[winners[n]]["sf"] += 1
        for n in (101, 102):
            counters[winners[n]]["final"] += 1
        champ = winners[104]
        counters[champ]["champion"] += 1
        champion_count[champ] += 1
        for g, order in standings.items():
            for t in order[:2]:
                counters[t]["r32"] += 1
        for g in best8:
            counters[standings[g][2]]["r32"] += 1

        # --- top scorer: actual goals are fixed, allocate only the rest ---
        for t, total in team_goals.items():
            remaining = int(total - actual_team.get(t, 0))
            if remaining <= 0:
                continue
            names, p = shares[t]
            alloc = rng.multinomial(remaining, p)
            for name, k in zip(names, alloc):
                if k and name != "(squad)":
                    player_goals[(name, t)].append((sim, k))

    # aggregate
    teams_out = {}
    for t in TEAMS:
        c = counters[t]
        teams_out[t] = {
            "group": GROUP_OF[t],
            "elo": round(state[t]["elo"], 1),
            "exp_points": round(exp_pts[t], 2),
            "p_group_win": c["group_win"] / N_SIMS,
            "p_r32": c["r32"] / N_SIMS,
            "p_r16": c["r16"] / N_SIMS,
            "p_qf": c["qf"] / N_SIMS,
            "p_sf": c["sf"] / N_SIMS,
            "p_final": c["final"] / N_SIMS,
            "p_champion": c["champion"] / N_SIMS,
        }

    def motm_pick(f, blend):
        fav, p_fav = ((f["home"], blend[0]) if blend[0] >= blend[2]
                      else (f["away"], blend[2]))
        names, p = shares[fav]
        i = int(np.argmax(p))
        return {"player": names[i], "team": fav,
                "confidence": round(float(p_fav * p[i]), 3),
                "photo": photos.get((names[i], fav))}

    fixtures_out = []
    knockout_pairs = [
        {**k, "group": None}
        for k in KNOWN_KNOCKOUT
        if k["home"] in state and k["away"] in state
    ]
    all_fixture_rows = (
        [f for f, _ in sorted(group_entries.values(),
                              key=lambda x: x[0]["match"])]
        + sorted(knockout_pairs, key=lambda k: k["match"])
    )
    for f in all_fixture_rows:
        entry = (group_entries[f["match"]][1] if f["match"] in group_entries
                 else pairs.get(f["home"], f["away"], neutral=True))
        b = entry["blend"]
        m = entry["matrix"]
        top_idx = np.argsort(m.flatten())[::-1][:3]
        row = {
            "motm": motm_pick(f, b),
            **{k: f.get(k) for k in ("match", "date", "group", "home", "away",
                                     "venue")},
            "knockout": f["match"] not in group_entries,
            "p_home": round(float(b[0]), 4),
            "p_draw": round(float(b[1]), 4),
            "p_away": round(float(b[2]), 4),
            "odds_home": round(1 / b[0], 2),
            "odds_draw": round(1 / b[1], 2),
            "odds_away": round(1 / b[2], 2),
            "xg_home": round(entry["mu"][0], 2),
            "xg_away": round(entry["mu"][1], 2),
            "top_scores": [
                {"score": f"{i // (MAX_GOALS+1)}-{i % (MAX_GOALS+1)}",
                 "p": round(float(m.flatten()[i]), 4)}
                for i in top_idx
            ],
        }
        res = COMPLETED.get(f["match"])
        if res:
            row["final"] = True
            row["score"] = f"{res['home_goals']}-{res['away_goals']}"
        fixtures_out.append(row)

    # top scorer table: P(outright top scorer) needs per-sim max
    sim_max = np.zeros(N_SIMS, dtype=int)
    per_player = {}
    for key in set(player_goals) | set(actual_player):
        arr = np.zeros(N_SIMS, dtype=int)
        for s, k in player_goals.get(key, ()):
            arr[s] = k
        arr += int(actual_player.get(key, 0))
        per_player[key] = arr
        sim_max = np.maximum(sim_max, arr)
    scorers = []
    for (name, team), arr in per_player.items():
        exp_g = float(arr.mean())
        if exp_g < 0.4:
            continue
        p_top = float(np.mean((arr == sim_max) & (arr > 0)))
        scorers.append({"player": name, "team": team,
                        "exp_goals": round(exp_g, 2),
                        "p_top_scorer": round(p_top, 4),
                        "goals_so_far": int(actual_player.get((name, team), 0)),
                        "photo": photos.get((name, team))})
    scorers.sort(key=lambda s: -s["p_top_scorer"])

    out = {
        "meta": {"n_sims": N_SIMS,
                 "generated": datetime.now(timezone.utc).isoformat(
                     timespec="seconds"),
                 "conditioned_matches": len(COMPLETED),
                 "model": "blend(gbm_classifier, poisson_goals)",
                 "note": "played matches fixed to actual results; "
                         "scorer odds over confirmed 26-man squads; "
                         "MOTM is a goal-involvement heuristic"},
        "teams": teams_out,
        "fixtures": fixtures_out,
        "top_scorers": scorers[:50],
    }
    with open(PROC / "simulation.json", "w") as fh:
        json.dump(out, fh, indent=1)

    top = sorted(teams_out.items(), key=lambda kv: -kv[1]["p_champion"])[:12]
    print("\nChampion odds (top 12):")
    for t, s in top:
        print(f"  {t:15s} {s['p_champion']*100:5.1f}%  "
              f"(final {s['p_final']*100:4.1f}%, Elo {s['elo']})")
    print("\nTop scorer favorites:")
    for s in scorers[:8]:
        print(f"  {s['player']:30s} {s['team']:12s} "
              f"E[goals]={s['exp_goals']:.2f} p_top={s['p_top_scorer']*100:.1f}%")
    print("\nwrote simulation.json")


if __name__ == "__main__":
    main()
