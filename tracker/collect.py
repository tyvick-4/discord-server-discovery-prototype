#!/usr/bin/env python3
"""Roblox trend tracker: collect one snapshot.

Sources (no API keys, no scraping of HTML pages):
  - Roblox explore sorts (Top Playing Now, Top Trending, Up-and-Coming)
  - Roblox games API (live players, visits, favorites, last-updated time)
  - YouTube channel RSS feeds for Roblox creators
  - Discord invite API (approximate member and online counts)

Writes:
  data/games.json             game metadata, keyed by universe id
  data/snapshots/YYYY-MM.jsonl one compact line per run
  data/videos.json            creator videos seen, de-duplicated, with matched games

Standard library only. Run: python3 tracker/collect.py
"""
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
UA = "roblox-trend-tracker/0.1 (+github.com)"
VIDEO_KEEP_DAYS = 120


def log(*a):
    print(*a, file=sys.stderr)


def get(url, as_json=True, retries=3, headers=None):
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en", **(headers or {})})
            with urllib.request.urlopen(req, timeout=25) as r:
                body = r.read()
            return json.loads(body) if as_json else body
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (400, 404, 401, 403):
                break
            time.sleep(2 * (attempt + 1) + (5 if e.code == 429 else 0))
        except Exception as e:  # network hiccup
            last = e
            time.sleep(2 * (attempt + 1))
    log(f"  ! {url[:90]} -> {last}")
    return None


def load(path, default):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return default


# ---------- name matching ----------

def clean_name(name):
    """'Fisch🎄[FISCHMAS]' -> 'fisch'; '[UPD] Anime Adventures' -> 'anime adventures'."""
    s = re.sub(r"[\[\(【].*?[\]\)】]", " ", name)
    s = "".join(ch if (unicodedata.category(ch)[0] in "LN" or ch in " '&-") else " " for ch in s)
    s = re.sub(r"\b(update|upd|new|release|event|christmas|xmas|beta|alpha)\b", " ", s, flags=re.I)
    return re.sub(r"\s+", " ", s).strip().lower()


def build_matchers(games_meta, config_games, ignore=()):
    """Return list of (universeId, compiled regex) used to tag videos."""
    ignore = {t.lower() for t in ignore}
    terms = {}
    for uid, g in games_meta.items():
        n = clean_name(g["name"])
        if n not in ignore and (len(n) >= 5 or " " in n):
            terms.setdefault(uid, set()).add(n)
    for cg in config_games:
        uid = str(cg["universeId"])
        for a in cg.get("aliases", []) + cg.get("topics", []):
            terms.setdefault(uid, set()).add(a.lower())
    out = []
    for uid, ts in terms.items():
        pat = "|".join(re.escape(t) for t in sorted(ts, key=len, reverse=True))
        out.append((uid, re.compile(r"(?<![a-z0-9])(?:" + pat + r")(?![a-z0-9])", re.I)))
    return out


# ---------- collectors ----------

def collect_sorts(sort_ids):
    d = get("https://apis.roblox.com/explore-api/v1/get-sorts?sessionId=trend-tracker&device=computer&country=all")
    sorts, seen = {}, {}
    for s in (d or {}).get("sorts", []):
        if s.get("sortId") in sort_ids:
            games = s.get("games") or []
            sorts[s["sortId"]] = [g["universeId"] for g in games]
            for g in games:
                seen[g["universeId"]] = g
    return sorts, seen


def collect_games(uids):
    out = {}
    uids = list(dict.fromkeys(uids))
    for i in range(0, len(uids), 50):
        chunk = ",".join(str(u) for u in uids[i:i + 50])
        d = get(f"https://games.roblox.com/v1/games?universeIds={chunk}")
        for g in (d or {}).get("data", []):
            out[g["id"]] = g
        time.sleep(0.5)
    return out


def collect_discord(invites):
    out = {}
    for inv in invites:
        code = inv["code"]
        d = get(f"https://discord.com/api/v10/invites/{code}?with_counts=true")
        if d and d.get("guild"):
            out[code] = [d.get("approximate_member_count"), d.get("approximate_presence_count"),
                         d["guild"].get("id"), d["guild"].get("name")]
        else:
            out[code] = None  # expired / invalid invite is itself a signal
        time.sleep(1.0)
    return out


def collect_videos(creators):
    ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
          "media": "http://search.yahoo.com/mrss/"}
    vids = []
    for c in creators:
        body = get(f"https://www.youtube.com/feeds/videos.xml?channel_id={c['channelId']}", as_json=False)
        if not body:
            continue
        try:
            root = ET.fromstring(body)
        except ET.ParseError:
            continue
        for e in root.findall("a:entry", ns):
            mg = e.find("media:group", ns)
            desc = mg.findtext("media:description", "", ns) if mg is not None else ""
            stats = mg.find("media:community/media:statistics", ns) if mg is not None else None
            vids.append({
                "id": e.findtext("yt:videoId", "", ns),
                "creator": c["name"],
                "title": e.findtext("a:title", "", ns),
                "published": e.findtext("a:published", "", ns),
                "views": int(stats.get("views")) if stats is not None and stats.get("views") else None,
                "desc": desc[:1500],
            })
        time.sleep(0.5)
    return vids


def tag_video(v, matchers, place_to_uid):
    text = f"{v['title']}\n{v['desc']}"
    hits = set()
    for uid, rx in matchers:
        if rx.search(text):
            hits.add(uid)
    for pid in re.findall(r"roblox\.com/games/(\d+)", text):
        if pid in place_to_uid:
            hits.add(place_to_uid[pid])
    return sorted(hits)


# ---------- YouTube Data API (optional) ----------
# Set YOUTUBE_API_KEY to enable. The key travels in the X-Goog-Api-Key header, never in a URL.
# Quota: the free tier is 10,000 units a day. search.list costs 100 units, videos/channels.list 1.
YT_API = "https://www.googleapis.com/youtube/v3/"
YT_SEARCH_EVERY_H = 20      # run game searches at most about once a day
YT_SEARCH_GAMES = 15        # top Top-Playing games searched, plus the watchlist


def yt(path, **params):
    key = os.environ.get("YOUTUBE_API_KEY")
    if not key:
        return None
    q = urllib.parse.urlencode(params)
    return get(f"{YT_API}{path}?{q}", headers={"X-Goog-Api-Key": key}, retries=2)


def yt_search_games(cfg, sorts, games_meta, now, ts):
    """For each top game, count YouTube uploads about it from any channel in the last 48 hours."""
    state = load(DATA / "youtube_state.json", {})
    last = state.get("lastSearch")
    if last and (now - datetime.fromisoformat(last.replace("Z", "+00:00"))) < timedelta(hours=YT_SEARCH_EVERY_H):
        return None
    uids = [str(u) for u in sorts.get("top-playing-now", [])[:YT_SEARCH_GAMES]]
    uids += [str(g["universeId"]) for g in cfg["games"] if str(g["universeId"]) not in uids]
    after = (now - timedelta(hours=48)).isoformat().replace("+00:00", "Z")
    results = {}
    from_cfg = {str(g["universeId"]): g for g in cfg["games"]}
    for uid in uids:
        name = from_cfg.get(uid, {}).get("aliases", [None])[0] or clean_name(games_meta.get(uid, {}).get("name", "")) or ""
        if not name:
            continue
        d = yt("search", part="snippet", type="video", q=f'"{name}" roblox', publishedAfter=after,
               order="viewCount", maxResults=50, relevanceLanguage="en")
        if d is None:
            log("  ! YouTube search failed; stopping searches this run")
            break
        items = [i for i in d.get("items", []) if i.get("id", {}).get("videoId")]
        results[uid] = {"q": name, "count": len(items), "estimate": d.get("pageInfo", {}).get("totalResults"),
                        "videos": [[i["id"]["videoId"], i["snippet"]["channelId"], i["snippet"]["channelTitle"],
                                    i["snippet"]["title"], i["snippet"]["publishedAt"]] for i in items]}
        time.sleep(0.3)
    if not results:
        return None
    # views for the found videos: 1 unit per 50
    ids = list({v[0] for r in results.values() for v in r["videos"]})
    views = {}
    for i in range(0, len(ids), 50):
        d = yt("videos", part="statistics", id=",".join(ids[i:i + 50])) or {}
        for it in d.get("items", []):
            views[it["id"]] = int(it["statistics"].get("viewCount", 0))
    for r in results.values():
        for v in r["videos"]:
            v.append(views.get(v[0]))
    with open(DATA / "youtube_search.jsonl", "a") as f:
        f.write(json.dumps({"ts": ts, "games": results}, separators=(",", ":")) + "\n")
    state["lastSearch"] = ts
    (DATA / "youtube_state.json").write_text(json.dumps(state, indent=1))
    return results


def yt_enrich(videos, creators):
    """Likes, comments and views for stored videos; subscriber counts for tracked creators."""
    stats = {}
    ids = [v["id"] for v in videos][:400]
    for i in range(0, len(ids), 50):
        d = yt("videos", part="statistics", id=",".join(ids[i:i + 50]))
        if d is None:
            return None
        for it in d.get("items", []):
            st = it.get("statistics", {})
            stats[it["id"]] = {k: int(st[k]) for k in ("viewCount", "likeCount", "commentCount") if k in st}
    for v in videos:
        if v["id"] in stats:
            v["stats"] = stats[v["id"]]
    chans = {}
    cids = [c["channelId"] for c in creators]
    for i in range(0, len(cids), 50):
        d = yt("channels", part="statistics", id=",".join(cids[i:i + 50])) or {}
        for it in d.get("items", []):
            st = it.get("statistics", {})
            chans[it["id"]] = {"subscribers": int(st.get("subscriberCount", 0) or 0),
                               "views": int(st.get("viewCount", 0) or 0), "videos": int(st.get("videoCount", 0) or 0)}
    if chans:
        (DATA / "creators.json").write_text(json.dumps(
            {c["name"]: chans.get(c["channelId"]) for c in creators}, indent=1))
    return len(stats)


def main():
    cfg = json.loads((ROOT / "config.json").read_text())
    now = datetime.now(timezone.utc).replace(microsecond=0)
    ts = now.isoformat().replace("+00:00", "Z")
    log(f"Snapshot {ts}")

    log("Roblox sorts…")
    sorts, sort_games = collect_sorts(cfg["sorts"])
    watch_uids = [g["universeId"] for g in cfg["games"]]
    all_uids = watch_uids + [u for ids in sorts.values() for u in ids]

    log(f"Roblox game details for {len(set(all_uids))} games…")
    details = collect_games(all_uids)

    games_meta = load(DATA / "games.json", {})
    snap_games = {}
    for uid, g in details.items():
        k = str(uid)
        m = games_meta.get(k, {})
        m.update({
            "name": g.get("name"),
            "rootPlaceId": g.get("rootPlaceId"),
            "creator": (g.get("creator") or {}).get("name"),
            "creatorType": (g.get("creator") or {}).get("type"),
            "created": g.get("created"),
            "genre": g.get("genre_l1") or g.get("genre"),
        })
        m.setdefault("firstSeen", ts)
        games_meta[k] = m
        # [playing, visits, favorites, updated]
        snap_games[k] = [g.get("playing"), g.get("visits"), g.get("favoritedCount"), g.get("updated")]
    for uid, g in sort_games.items():  # fall back to sort payload if details failed
        k = str(uid)
        if k not in snap_games:
            snap_games[k] = [g.get("playerCount"), None, None, None]
            games_meta.setdefault(k, {"name": g.get("name"), "firstSeen": ts})

    log("Discord invites…")
    invites = [d for g in cfg["games"] for d in g.get("discord", [])]
    discord = collect_discord(invites)

    log("YouTube creator feeds…")
    vids = collect_videos(cfg["creators"])
    matchers = build_matchers(games_meta, cfg["games"], cfg.get("ignoreTerms", []))
    place_to_uid = {str(m.get("rootPlaceId")): k for k, m in games_meta.items() if m.get("rootPlaceId")}

    store = {v["id"]: v for v in load(DATA / "videos.json", [])}
    for v in vids:
        v["games"] = tag_video(v, matchers, place_to_uid)
        old = store.get(v["id"], {})
        v["firstSeen"] = old.get("firstSeen", ts)
        hist = old.get("viewHistory", [])
        if v["views"] is not None:
            hist.append([ts, v["views"]])
        v["viewHistory"] = hist[-40:]
        store[v["id"]] = v
    cutoff = (now - timedelta(days=VIDEO_KEEP_DAYS)).isoformat()
    videos = sorted((v for v in store.values() if v["published"] >= cutoff),
                    key=lambda v: v["published"], reverse=True)

    yt_note = "off (set YOUTUBE_API_KEY)"
    if os.environ.get("YOUTUBE_API_KEY"):
        log("YouTube Data API…")
        n = yt_enrich(videos, cfg["creators"])
        found = yt_search_games(cfg, sorts, games_meta, now, ts)
        yt_note = f"stats for {n} videos" if n is not None else "API calls failed"
        yt_note += f", searched {len(found)} games" if found else ", game search skipped (ran in the last day)"

    snapshot = {"ts": ts, "sorts": sorts, "games": snap_games, "discord": discord}
    (DATA / "snapshots").mkdir(parents=True, exist_ok=True)
    with open(DATA / "snapshots" / f"{now:%Y-%m}.jsonl", "a") as f:
        f.write(json.dumps(snapshot, separators=(",", ":")) + "\n")
    (DATA / "games.json").write_text(json.dumps(games_meta, indent=1, sort_keys=True))
    (DATA / "videos.json").write_text(json.dumps(videos, indent=1))

    ok_discord = sum(1 for v in discord.values() if v)
    tagged = sum(1 for v in vids if v["games"])
    log(f"Done: {len(snap_games)} games, sorts={ {k: len(v) for k, v in sorts.items()} }, "
        f"discord {ok_discord}/{len(discord)}, videos {len(vids)} ({tagged} matched to a game), YouTube API: {yt_note}")
    if not snap_games:
        sys.exit("No Roblox data collected")


if __name__ == "__main__":
    main()
