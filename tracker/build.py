#!/usr/bin/env python3
"""Build the dashboard data from collected snapshots.

Writes:
  dashboard/data.js          window.TRACKER_DATA = {...}; loaded by dashboard/index.html
  dist/roblox-trends.html    one self-contained file (dashboard + data inlined) to share or publish
"""
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
WINDOW_DAYS = 30
# Words too generic to make two games "the same format"
FAMILY_STOP = set("""the a an of and in to for into with my your rp game games simulator obby x vs
one don't new your our but get every per kill up
hyper realistic real super mega ultra ultimate best big little fun life upd beta""".split())


def family_words(name):
    from collect import clean_name  # same folder
    return {w for w in clean_name(name).split() if w not in FAMILY_STOP and len(w) > 2 and not w.isdigit()}


def parse(ts):
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def load_snapshots():
    snaps = []
    for f in sorted((DATA / "snapshots").glob("*.jsonl")):
        for line in f.read_text().splitlines():
            if line.strip():
                snaps.append(json.loads(line))
    snaps.sort(key=lambda s: s["ts"])
    return snaps


def nearest_before(snaps, target, min_age_h, now):
    """Latest snapshot at or before `target` that is at least min_age_h old."""
    best = None
    for s in snaps:
        t = parse(s["ts"])
        if t <= target and (now - t) >= timedelta(hours=min_age_h):
            best = s
    return best


def main():
    cfg = json.loads((ROOT / "config.json").read_text())
    meta = json.loads((DATA / "games.json").read_text())
    videos = json.loads((DATA / "videos.json").read_text())
    snaps = load_snapshots()
    if not snaps:
        raise SystemExit("No snapshots yet: run collect.py first")

    last = snaps[-1]
    now = parse(last["ts"])
    start = parse(snaps[0]["ts"])
    window = [s for s in snaps if parse(s["ts"]) >= now - timedelta(days=WINDOW_DAYS)]
    s24 = nearest_before(snaps, now - timedelta(hours=24), 18, now)
    s7d = nearest_before(snaps, now - timedelta(days=7), 6 * 24, now)

    watch = {str(g["universeId"]): g for g in cfg["games"]}
    week_ago = now - timedelta(days=7)
    recent_sort_uids = set()
    for s in snaps:
        if parse(s["ts"]) >= week_ago:
            for ids in s["sorts"].values():
                recent_sort_uids.update(str(u) for u in ids)
    uids = sorted(set(watch) | recent_sort_uids)

    vid_window = now - timedelta(days=WINDOW_DAYS)
    vids_out = [
        {**{k: v[k] for k in ("id", "creator", "title", "published", "views", "games")}, "stats": v.get("stats")}
        for v in videos if parse(v["published"]) >= vid_window
    ]
    vids_by_game = {}
    for v in vids_out:
        for u in v["games"]:
            vids_by_game.setdefault(u, []).append(v)

    games = []
    for uid in uids:
        m = meta.get(uid, {})
        series, updates = [], []
        prev_upd = None
        for s in window:
            row = s["games"].get(uid)
            if row and row[0] is not None:
                series.append([s["ts"], row[0]])
            if row and row[3] and row[3] != prev_upd:
                if prev_upd is not None:
                    updates.append(row[3])
                prev_upd = row[3]
        cur = last["games"].get(uid) or [None] * 4
        if cur[3]:
            updates.append(cur[3])  # always mark the current version's publish time
        updates = sorted({u for u in updates if parse(u) >= now - timedelta(days=WINDOW_DAYS)})

        def players_at(snap):
            if not snap:
                return None
            r = snap["games"].get(uid)
            return r[0] if r else None

        ranks = {}
        for sid in cfg["sorts"]:
            ids = [str(u) for u in last["sorts"].get(sid, [])]
            ranks[sid] = ids.index(uid) + 1 if uid in ids else None

        discord = []
        for inv in watch.get(uid, {}).get("discord", []):
            pts = []
            for s in window:
                d = s.get("discord", {}).get(inv["code"])
                if d:
                    pts.append([s["ts"], d[0], d[1]])
            discord.append({**inv, "series": pts})

        gv = vids_by_game.get(uid, [])
        first_seen = m.get("firstSeen")
        games.append({
            "id": uid,
            "name": m.get("name") or watch.get(uid, {}).get("name") or uid,
            "creator": m.get("creator"),
            "created": m.get("created"),
            "placeId": m.get("rootPlaceId"),
            "watch": uid in watch,
            "playing": cur[0], "visits": cur[1], "favorites": cur[2], "updated": cur[3],
            "playing24h": players_at(s24), "playing7d": players_at(s7d),
            "ranks": ranks,
            "newEntrant": bool(first_seen and parse(first_seen) > start + timedelta(days=1)
                               and parse(first_seen) >= week_ago),
            "series": series,
            "updates": updates,
            "discord": discord,
            "videos7d": sum(1 for v in gv if parse(v["published"]) >= week_ago),
            "videos30d": len(gv),
        })

    # Format families: games whose names share a word (a resemblance, not proof of influence)
    fam = {}
    for g in games:
        for w in family_words(g["name"]):
            fam.setdefault(w, []).append(g["id"])
    for extra in cfg.get("families", []):  # hand-made families, e.g. a format without a shared word
        fam.setdefault(extra["word"], [])
        fam[extra["word"]] = sorted(set(fam[extra["word"]]) | {str(u) for u in extra["games"]})
    families = {w: ids for w, ids in fam.items() if len(ids) >= 2}
    for g in games:
        g["families"] = sorted([w for w, ids in families.items() if g["id"] in ids],
                               key=lambda w: -len(families[w]))

    # YouTube Data API search results (optional; present once YOUTUBE_API_KEY is set)
    yt_last = None
    ytf = DATA / "youtube_search.jsonl"
    if ytf.exists():
        lines = [l for l in ytf.read_text().splitlines() if l.strip()]
        if lines:
            yt_last = json.loads(lines[-1])
    tracked_names = {c["name"].lower() for c in cfg["creators"]}
    tracked_ids = {c["channelId"] for c in cfg["creators"]}
    chan_tot = {}
    for g in games:
        r = (yt_last or {}).get("games", {}).get(g["id"])
        if not r:
            g["yt"] = None
            continue
        per = {}
        for vid, cid, ctitle, title, pub, *rest in r["videos"]:
            views = rest[0] if rest else None
            c = per.setdefault(cid, {"id": cid, "name": ctitle, "videos": 0, "views": 0})
            c["videos"] += 1
            c["views"] += views or 0
            t = chan_tot.setdefault(cid, {"id": cid, "name": ctitle, "videos": 0, "views": 0, "games": set()})
            t["videos"] += 1
            t["views"] += views or 0
            t["games"].add(g["id"])
        top = sorted(per.values(), key=lambda c: -c["views"])
        g["yt"] = {"uploads48h": r["count"], "estimate": r.get("estimate"), "channels": len(per),
                   "views48h": sum(c["views"] for c in per.values()), "topChannels": top[:6], "query": r["q"]}
    suggestions = sorted(
        ({**c, "games": sorted(c["games"])} for c in chan_tot.values()
         if c["id"] not in tracked_ids and c["name"].lower() not in tracked_names and (len(c["games"]) >= 2 or c["videos"] >= 3)),
        key=lambda c: (-len(c["games"]), -c["views"]))[:25]
    creator_stats = json.loads((DATA / "creators.json").read_text()) if (DATA / "creators.json").exists() else {}

    events = []
    for e in cfg.get("events", []):
        events.append({"game": str(e["universeId"]), "date": e["date"], "label": e["label"],
                       "expected": bool(e.get("expected")), "source": e.get("source")})

    out = {
        "generated": last["ts"],
        "trackingSince": snaps[0]["ts"],
        "snapshotCount": len(snaps),
        "has24h": s24 is not None,
        "has7d": s7d is not None,
        "sorts": cfg["sorts"],
        "creators": [c["name"] for c in cfg["creators"]],
        "games": games,
        "families": families,
        "youtube": {"searchedAt": yt_last["ts"] if yt_last else None, "suggestedChannels": suggestions,
                    "creatorStats": creator_stats},
        "events": events,
        "videos": vids_out,
    }
    js = "window.TRACKER_DATA = " + json.dumps(out, separators=(",", ":")) + ";\n"
    (ROOT / "dashboard" / "data.js").write_text(js)

    html = (ROOT / "dashboard" / "index.html").read_text()
    tag = '<script src="data.js"></script>'
    if tag not in html:
        raise SystemExit("dashboard/index.html is missing the data.js script tag")
    (ROOT / "dist").mkdir(exist_ok=True)
    (ROOT / "dist" / "roblox-trends.html").write_text(html.replace(tag, "<script>" + js.replace("</", "<\\/") + "</script>"))
    print(f"Built dashboard: {len(games)} games, {len(vids_out)} videos, {len(snaps)} snapshots")


if __name__ == "__main__":
    main()
