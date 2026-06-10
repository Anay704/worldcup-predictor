"""Build data/wc2026.json — canonical WC 2026 tournament structure.

Sources: fixturedownload.com feed (groups, 72 group fixtures, R32 slot codes,
dates, venues) + FIFA bracket progression (R16 → final, hardcoded from the
official schedule). Team names are normalized to match results.csv so model
state lookups never miss.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"

# fixture-feed name -> martj42/results.csv name
NAME_MAP = {
    "USA": "United States",
    "Korea Republic": "South Korea",
    "Côte d'Ivoire": "Ivory Coast",
    "Cote d'Ivoire": "Ivory Coast",
    "Ivory Coast": "Ivory Coast",
    "Türkiye": "Turkey",
    "Curacao": "Curaçao",
    "Congo DR": "DR Congo",
    "DR Congo": "DR Congo",
    "Cabo Verde": "Cape Verde",
    "Czechia": "Czech Republic",
    "IR Iran": "Iran",
    "Bosnia and Herzegovina": "Bosnia and Herzegovina",
    "Republic of Ireland": "Republic of Ireland",
}

# Winner-of-match progression (official FIFA schedule, matches 89-104).
PROGRESSION = {
    89: ("W74", "W77"), 90: ("W73", "W75"), 91: ("W76", "W78"),
    92: ("W79", "W80"), 93: ("W83", "W84"), 94: ("W81", "W82"),
    95: ("W86", "W88"), 96: ("W85", "W87"),
    97: ("W89", "W90"), 98: ("W93", "W94"),
    99: ("W91", "W92"), 100: ("W95", "W96"),
    101: ("W97", "W98"), 102: ("W99", "W100"),
    103: ("L101", "L102"), 104: ("W101", "W102"),
}


def canon(name, known):
    name = NAME_MAP.get(name, name)
    if name not in known:
        raise ValueError(f"team not in historical data: {name!r}")
    return name


def main():
    feed = json.load(open(RAW / "wc2026_fixtures.json"))
    state = json.load(open(PROC / "current_state.json"))
    known = set(state)

    groups, group_fixtures, r32, knockout = {}, [], [], []
    for m in sorted(feed, key=lambda x: x["MatchNumber"]):
        num, rnd = m["MatchNumber"], m["RoundNumber"]
        base = {
            "match": num,
            "date": m["DateUtc"][:10],
            "venue": m["Location"],
        }
        if rnd <= 3:  # group stage
            g = m["Group"].replace("Group ", "")
            home, away = canon(m["HomeTeam"], known), canon(m["AwayTeam"], known)
            groups.setdefault(g, [])
            for t in (home, away):
                if t not in groups[g]:
                    groups[g].append(t)
            group_fixtures.append({**base, "group": g, "home": home, "away": away})
        elif rnd == 4:  # round of 32: slot codes like "1A", "2B", "3ABCDF"
            r32.append({**base, "home_slot": m["HomeTeam"], "away_slot": m["AwayTeam"]})
        else:
            h, a = PROGRESSION[num]
            stage = {5: "R16", 6: "QF", 7: "SF/3rd", 8: "Final/3rd"}[rnd]
            knockout.append({**base, "home_slot": h, "away_slot": a,
                             "third_place": num == 103})

    assert len(groups) == 12 and all(len(t) == 4 for t in groups.values())
    assert len(group_fixtures) == 72 and len(r32) == 16 and len(knockout) == 16

    out = {
        "groups": {g: groups[g] for g in sorted(groups)},
        "group_fixtures": group_fixtures,
        "r32": r32,
        "knockout": knockout,
    }
    with open(ROOT / "data" / "wc2026.json", "w") as f:
        json.dump(out, f, indent=1)

    print("groups:")
    for g, teams in sorted(groups.items()):
        print(f"  {g}: {', '.join(teams)}")
    print("wrote data/wc2026.json")


if __name__ == "__main__":
    main()
