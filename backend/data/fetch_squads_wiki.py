"""Confirmed WC 2026 squads + player photos from Wikipedia (no API key).

Replaces the API-Football squad fetch. Scrapes the squads page tables
(name, position, shirt number, DOB/age, caps, goals, club, article link),
then resolves each player's photo through the Wikipedia REST summary API.

Outputs (same squads.json schema the simulator/API already use):
  data/raw/squads.json
  data/processed/player_photos.json   {"Team|Player Name": thumbnail_url}

Both respect a 24h cache unless --force is passed.
"""

import json
import re
import sys
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"

SQUADS_URL = "https://en.wikipedia.org/wiki/2026_FIFA_World_Cup_squads"
SUMMARY_URL = "https://en.wikipedia.org/api/rest_v1/page/summary/"
HEADERS = {"User-Agent": "wc26-predictor/1.0 (personal project)"}
TTL_SECONDS = 24 * 3600

POSITION_MAP = {"GK": "Goalkeeper", "DF": "Defender",
                "MF": "Midfielder", "FW": "Attacker"}

# Wikipedia heading -> results.csv canonical name
TEAM_ALIASES = {"Czechia": "Czech Republic", "Türkiye": "Turkey",
                "IR Iran": "Iran", "Korea Republic": "South Korea"}


def fresh(path):
    return path.exists() and time.time() - path.stat().st_mtime < TTL_SECONDS


def parse_squads(known_teams):
    r = requests.get(SQUADS_URL, headers=HEADERS, timeout=30)
    r.raise_for_status()
    soup = BeautifulSoup(r.content, "lxml")

    squads, current_team = {}, None
    for el in soup.find_all(["h3", "table"]):
        if el.name == "h3":
            name = TEAM_ALIASES.get(el.get_text(strip=True),
                                    el.get_text(strip=True))
            current_team = name if name in known_teams else None
            continue
        if current_team is None or "sortable" not in (el.get("class") or []):
            continue
        if current_team in squads:  # only the first table after the heading
            continue

        players = []
        for row in el.select("tr")[1:]:
            cells = row.select("th, td")
            if len(cells) < 7:
                continue
            text = [c.get_text(" ", strip=True) for c in cells]
            link = cells[2].find("a")
            name = re.sub(r"\s*\((captain|c)\)\s*", "",
                          link.get_text(strip=True) if link else text[2])
            dob = re.search(r"(\d{4}-\d{2}-\d{2})", text[3])
            age = re.search(r"aged\s+(\d+)", text[3])
            pos = re.search(r"\b(GK|DF|MF|FW)\b", text[1])
            club_links = cells[6].find_all("a")
            club = (club_links[-1].get_text(strip=True)
                    if club_links else text[6])
            players.append({
                "name": name,
                "position": POSITION_MAP.get(pos.group(1)) if pos else None,
                "number": int(text[0]) if text[0].isdigit() else None,
                "dob": dob.group(1) if dob else None,
                "age": int(age.group(1)) if age else None,
                "caps": int(text[4]) if text[4].isdigit() else 0,
                "goals": int(text[5]) if text[5].isdigit() else 0,
                "club": club,
                "wiki": (link.get("href") or "").removeprefix("/wiki/")
                if link else None,
            })
        if players:
            squads[current_team] = {"players": players}
    return squads


def fetch_photos(squads):
    """Batched pageimages lookup (pilicense=any catches non-free images
    the REST summary endpoint omits)."""
    from urllib.parse import unquote

    out_path = PROC / "player_photos.json"
    photos = json.load(open(out_path)) if out_path.exists() else {}
    entries = []  # (key, decoded_title) — only unresolved players
    for team, sq in squads.items():
        for p in sq["players"]:
            key = f"{team}|{p['name']}"
            if p.get("wiki") and not photos.get(key):
                entries.append((key, unquote(p["wiki"]).replace("_", " ")))
    print(f"{len(entries)} photos to resolve", flush=True)

    session = requests.Session()
    for i in range(0, len(entries), 50):
        batch = entries[i:i + 50]
        try:
            for attempt in range(4):
                r = session.get(
                    "https://en.wikipedia.org/w/api.php",
                    params={"action": "query", "prop": "pageimages",
                            "pilicense": "any", "pithumbsize": 400,
                            "pilimit": 50,
                            "titles": "|".join(t for _, t in batch),
                            "format": "json", "redirects": 1},
                    headers=HEADERS, timeout=30)
                if r.status_code != 429:
                    break
                wait = int(r.headers.get("Retry-After", 30))
                print(f"  429 rate-limited, waiting {wait}s", flush=True)
                time.sleep(wait)
            data = r.json()["query"]
            # map redirected/normalized titles back to requested ones
            remap = {}
            for kind in ("normalized", "redirects"):
                for m in data.get(kind, []):
                    remap[m["to"]] = remap.get(m["from"], m["from"])
                    remap.setdefault(m["from"], m["from"])
            by_title = {}
            for page in data["pages"].values():
                title = page["title"]
                orig = remap.get(title, title)
                by_title[orig] = (page.get("thumbnail") or {}).get("source")
            for key, title in batch:
                photos[key] = by_title.get(title)
        except (requests.RequestException, KeyError, json.JSONDecodeError):
            for key, _ in batch:
                photos.setdefault(key, None)
        print(f"  photos {min(i + 50, len(entries))}/{len(entries)}",
              flush=True)
        time.sleep(1.5)

    with open(out_path, "w") as f:
        json.dump(photos, f)
    n = sum(1 for v in photos.values() if v)
    print(f"player_photos.json: {n}/{len(photos)} have photos", flush=True)


def main():
    force = "--force" in sys.argv
    state = json.load(open(PROC / "current_state.json"))
    wc = json.load(open(ROOT / "data" / "wc2026.json"))
    known = {t for g in wc["groups"].values() for t in g} & set(state)

    squads_path = RAW / "squads.json"
    if force or not fresh(squads_path):
        squads = parse_squads(known)
        missing = known - set(squads)
        for team, sq in sorted(squads.items()):
            print(f"{team}: {len(sq['players'])} players", flush=True)
        if missing:
            print(f"MISSING TEAMS: {sorted(missing)}", flush=True)
        with open(squads_path, "w") as f:
            json.dump(squads, f, indent=1)
        if missing:
            sys.exit(1)
    else:
        squads = json.load(open(squads_path))
        print("squads.json fresh (<24h), skipping scrape", flush=True)

    fetch_photos(squads)


if __name__ == "__main__":
    main()
