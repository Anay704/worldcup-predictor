"""FBref player-stats scraping (no key) with a 24h on-disk cache.

Polite by design: a module-wide throttle keeps requests ≥3.5s apart
(sports-reference asks for ≤20/min), a browser-like UA is sent, and every
result — including misses — is cached so a player costs at most two
requests per day (search + player page; the player page already contains
season stats, the hidden passing table, and the Last 5 Matches table).

All functions return None/empty on any failure; callers must treat FBref
data as optional.
"""

import json
import re
import threading
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup, Comment

PROC = Path(__file__).resolve().parents[2] / "data" / "processed"
CACHE_PATH = PROC / "player_stats_cache.json"
TTL_SECONDS = 24 * 3600
RATE_SECONDS = 3.5

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/126.0.0.0 Safari/537.36"),
    "Accept-Language": "en-US,en;q=0.9",
}

_lock = threading.Lock()
_last_request = [0.0]


def _get(url, params=None):
    with _lock:
        wait = RATE_SECONDS - (time.time() - _last_request[0])
        if wait > 0:
            time.sleep(wait)
        _last_request[0] = time.time()
    return requests.get(url, params=params, headers=HEADERS, timeout=25)


def _load_cache():
    if CACHE_PATH.exists():
        try:
            return json.load(open(CACHE_PATH))
        except json.JSONDecodeError:
            return {}
    return {}


def _save_cache(cache):
    with open(CACHE_PATH, "w") as f:
        json.dump(cache, f)


def _expand_comments(soup):
    """FBref hides secondary tables inside HTML comments."""
    for c in soup.find_all(string=lambda t: isinstance(t, Comment)):
        if "table" in c:
            soup.append(BeautifulSoup(c, "lxml"))
    return soup


def _row_dict(row):
    d = {}
    for cell in row.select("th, td"):
        stat = cell.get("data-stat")
        if stat:
            d[stat] = cell.get_text(" ", strip=True)
    return d


def _num(v, default=None):
    if v in (None, ""):
        return default
    try:
        return float(v.replace(",", "")) if "." in v else int(v.replace(",", ""))
    except ValueError:
        return default


def _search(name):
    r = _get("https://fbref.com/en/search/search.fcgi",
             params={"search": name})
    if r.status_code != 200:
        return None, r.status_code
    if "/en/players/" in r.url:
        return r.url, 200
    soup = BeautifulSoup(r.content, "lxml")
    a = soup.select_one("a[href*='/en/players/']")
    return ("https://fbref.com" + a["href"] if a else None), 200


def _parse_player_page(html):
    soup = _expand_comments(BeautifulSoup(html, "lxml"))

    # season-by-season standard stats
    table = soup.find("table", id=re.compile(r"^stats_standard"))
    seasons = []
    if table:
        for row in table.select("tbody tr"):
            d = _row_dict(row)
            if not d.get("year_id") or d.get("comp_level") in ("", None):
                continue
            seasons.append({
                "season": d.get("year_id"),
                "squad": d.get("team") or d.get("squad"),
                "comp": d.get("comp"),
                "games": _num(d.get("games")),
                "minutes": _num(d.get("minutes")),
                "goals": _num(d.get("goals")),
                "assists": _num(d.get("assists")),
                "xg": _num(d.get("xg")),
                "xg_assist": _num(d.get("xg_assist")),
                "progressive_carries": _num(d.get("progressive_carries")),
            })

    # key passes live in the (hidden) passing table
    kp = {}
    ptable = soup.find("table", id=re.compile(r"^stats_passing"))
    if ptable:
        for row in ptable.select("tbody tr"):
            d = _row_dict(row)
            key = (d.get("year_id"), d.get("team") or d.get("squad"))
            kp[key] = _num(d.get("assisted_shots"))
    for s in seasons:
        s["key_passes"] = kp.get((s["season"], s["squad"]))

    # last 5 matches table (already on the page)
    last5 = []
    ltable = soup.find("table", id="last_5_matchlogs")
    if ltable is None:
        ltable = soup.find("table", id="last_5_matches")
    if ltable:
        for row in ltable.select("tbody tr"):
            d = _row_dict(row)
            if not d.get("date"):
                continue
            last5.append({
                "date": d.get("date"),
                "comp": d.get("comp"),
                "opponent": d.get("opponent"),
                "result": d.get("result"),
                "minutes": _num(d.get("minutes")),
                "goals": _num(d.get("goals"), 0),
                "assists": _num(d.get("assists"), 0),
            })

    pos = soup.select_one("div#meta p")
    position = None
    if pos and "Position" in pos.get_text():
        m = re.search(r"Position:\s*([^▪\n]+)", pos.get_text(" ", strip=True))
        position = m.group(1).strip() if m else None

    return {"seasons": seasons, "last5": last5[-5:], "position": position}


def get_player_stats(name):
    """Cached FBref stats for a player, or {'data': None} on any failure.

    Circuit breaker: FBref currently serves a Cloudflare challenge (403) to
    programmatic clients. After one blocked response we stop contacting the
    site for 24h instead of hammering it — callers fall back to other
    sources.
    """
    cache = _load_cache()
    status = cache.get("__fbref_status__", {})
    if time.time() < status.get("blocked_until", 0):
        return {"fetched_at": time.time(), "url": None, "data": None}

    entry = cache.get(f"fbref:{name.lower()}")
    if entry and time.time() - entry["fetched_at"] < TTL_SECONDS:
        return entry

    data, url = None, None
    try:
        url, code = _search(name)
        if code == 403:
            cache["__fbref_status__"] = {"blocked_until": time.time() + TTL_SECONDS}
        elif url:
            r = _get(url)
            if r.status_code == 403:
                cache["__fbref_status__"] = {
                    "blocked_until": time.time() + TTL_SECONDS}
            elif r.status_code == 200:
                parsed = _parse_player_page(r.text)
                if parsed["seasons"]:
                    data = parsed
    except requests.RequestException:
        pass

    entry = {"fetched_at": time.time(), "url": url, "data": data}
    cache[f"fbref:{name.lower()}"] = entry
    _save_cache(cache)
    return entry
