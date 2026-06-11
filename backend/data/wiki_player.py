"""Career statistics from Wikipedia player articles (no key, 24h cache).

Parses the 'Career statistics' wikitable — season, club, total apps/goals —
expanding rowspans/colspans into a full grid first because these tables are
wildly inconsistent. Returns [] whenever a page has no parseable table;
callers treat career data as optional.

Cache: data/processed/player_stats_cache.json
  {"wiki:<article>": {"fetched_at": ts, "career": [...]}}
"""

import json
import re
import threading
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

PROC = Path(__file__).resolve().parents[2] / "data" / "processed"
CACHE_PATH = PROC / "player_stats_cache.json"
TTL_SECONDS = 24 * 3600
HEADERS = {"User-Agent": "wc26-predictor/1.0 (personal project)"}

_lock = threading.Lock()


def _cache_read():
    if CACHE_PATH.exists():
        try:
            return json.load(open(CACHE_PATH))
        except json.JSONDecodeError:
            return {}
    return {}


def _cache_write(key, value):
    with _lock:
        cache = _cache_read()
        cache[key] = value
        with open(CACHE_PATH, "w") as f:
            json.dump(cache, f)


def _expand_grid(table):
    """Expand a wikitable into a rectangular text grid (row/colspans filled)."""
    grid = []
    pending = {}  # col -> (text, remaining_rows)
    for tr in table.find_all("tr"):
        row, col = [], 0
        cells = tr.find_all(["th", "td"])
        ci = 0
        while ci < len(cells) or col in pending:
            if col in pending:
                text, left = pending[col]
                row.append(text)
                pending[col] = (text, left - 1)
                if left - 1 <= 0:
                    del pending[col]
                col += 1
                continue
            if ci >= len(cells):
                break
            c = cells[ci]
            ci += 1
            text = c.get_text(" ", strip=True)
            colspan = int(c.get("colspan", 1) or 1)
            rowspan = int(c.get("rowspan", 1) or 1)
            for k in range(colspan):
                row.append(text)
                if rowspan > 1:
                    pending[col + k] = (text, rowspan - 1)
            col += colspan
        grid.append(row)
    return grid


def parse_career(html):
    soup = BeautifulSoup(html, "lxml")
    heading = None
    for h in soup.find_all(["h2", "h3"]):
        if "Career statistics" in h.get_text():
            heading = h
            break
    if heading is None:
        return []
    table = heading.find_next("table", class_="wikitable")
    if table is None:
        return []

    grid = _expand_grid(table)
    if not grid:
        return []

    def clean(s):
        return re.sub(r"\s*\[.*?\]\s*", "", s).strip()

    # column order varies by article; locate Club/Season from the header row
    header = [clean(c) for c in grid[0]]
    club_i = next((i for i, c in enumerate(header) if c == "Club"), 0)
    season_i = next((i for i, c in enumerate(header) if c == "Season"), 1)

    rows = []
    for row in grid:
        if len(row) <= max(club_i, season_i, 3):
            continue
        season = clean(row[season_i])
        if not re.match(r"^\d{4}([–\-—]|$)", season):
            continue
        club = clean(row[club_i])
        rest = row[max(club_i, season_i) + 1:]
        nums = [c for c in rest if re.fullmatch(r"\d+", c.replace(",", ""))]
        if len(nums) < 2:
            continue
        rows.append({
            "season": season,
            "club": club,
            "apps": int(nums[-2].replace(",", "")),
            "goals": int(nums[-1].replace(",", "")),
        })
    return rows


def get_career(article):
    """Cached career rows for a Wikipedia article title (URL-encoded ok)."""
    key = f"wiki:{article}"
    cache = _cache_read()
    entry = cache.get(key)
    if entry and time.time() - entry["fetched_at"] < TTL_SECONDS:
        return entry["career"]
    career = []
    try:
        r = requests.get(f"https://en.wikipedia.org/wiki/{article}",
                         headers=HEADERS, timeout=25)
        if r.status_code == 200:
            career = parse_career(r.text)
    except requests.RequestException:
        pass
    _cache_write(key, {"fetched_at": time.time(), "career": career})
    return career
