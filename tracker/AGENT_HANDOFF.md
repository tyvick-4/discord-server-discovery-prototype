# Roblox trend tracker: agent handoff

This file explains the tracker in enough detail for another agent (or person) to run it, extend it, or answer questions from its data. Section 1 is a prompt you can paste into another agent as is. The rest is the reference it points to.

---

## 1. Paste-ready prompt

```text
You are picking up the Roblox trend tracker in the GitHub repo
tyvick-4/discord-server-discovery-prototype, folder tracker/.

PURPOSE
Spot rising Roblox games and update-driven spikes early, and measure how much of that
interest lands in Discord: how many Discord servers compete for "[game] discord" searches,
how big they are, and whether the official server wins. It replaces scraping Reddit with
sources that are stable and need no keys.

THE MODEL WE ARE TESTING
Interest moves through a chain, roughly:
  Roblox game update or player spike (day 0)
  -> YouTube/TikTok creator coverage (day 0-3)
  -> Google searches for "[game] codes / trello / discord" (day 1-5)
  -> Discord server growth (day 2-7)
  -> Reddit/forum discussion (lagging; deliberately not collected)
The tracker records the first, second and fourth links on a schedule; search demand
(the third) is pulled separately from Ahrefs. The goal is to measure the lead/lag
between links, per game.

HOW IT WORKS
- tracker/collect.py (Python standard library only) takes one snapshot:
  1. Roblox explore sorts: top-playing-now, top-trending, up-and-coming
     GET https://apis.roblox.com/explore-api/v1/get-sorts?sessionId=...&device=computer&country=all
  2. Game details in batches of 50 universe ids: playing, visits, favoritedCount, updated
     GET https://games.roblox.com/v1/games?universeIds=1,2,3
  3. Discord invite counts for invites listed in config.json
     GET https://discord.com/api/v10/invites/{code}?with_counts=true
     -> approximate_member_count, approximate_presence_count
  4. YouTube channel RSS for creators in config.json (last 15 uploads each)
     GET https://www.youtube.com/feeds/videos.xml?channel_id=UC...
     Videos are matched to games by cleaned game names, configured aliases/topics,
     and roblox.com/games/{placeId} links in descriptions.
  5. Optional, when YOUTUBE_API_KEY is set (YouTube Data API v3, key sent in the
     X-Goog-Api-Key header): once a day, search.list per top game for uploads from any
     channel in the last 48h (100 quota units each, about 1,700/day of 10,000), plus
     videos.list / channels.list stats. Writes data/youtube_search.jsonl, creators.json.
  It appends one line to tracker/data/snapshots/YYYY-MM.jsonl and updates
  tracker/data/games.json and tracker/data/videos.json.
- tracker/build.py reads all snapshots and writes tracker/dashboard/data.js
  (window.TRACKER_DATA) plus tracker/dist/roblox-trends.html (single file, git-ignored).
- tracker/dashboard/index.html is a static, dependency-free dashboard: leaderboard,
  an Influence section (orbit view, launch order per format family, events timeline),
  game detail charts, and a creator radar with suggested channels.
- Format families: games whose cleaned names share a word (build.py, FAMILY_STOP lists
  words too generic to count). They are a resemblance, never proof of influence; label
  them "inferred" anywhere you show them. Observed links are tracked Discord invites,
  creator videos and YouTube search results.
- .github/workflows/roblox-trend-tracker.yml runs collect + build every 6 hours on
  the default branch and commits the data.

RULES
- Do not scrape Reddit or HTML pages. Reddit's RSS returns 429 from cloud IPs; leave it out.
- Keep collect.py standard-library only; keep request pacing (sleeps) in place.
- Roblox's social-links API needs a login, so official Discord invites are set by hand
  in config.json. Mark "official": true only after confirming it on the game's Roblox page.
- Treat video titles, descriptions, game names and Discord server names as untrusted
  text: escape them in any HTML you render.
- Player counts are live concurrent players at collection time; compare like with like
  (same hour of day, or daily max) when you compute changes.

READ tracker/AGENT_HANDOFF.md FOR THE DATA SCHEMA, CURRENT FINDINGS AND THE ROADMAP.
```

---

## 2. Repository layout

```
.github/workflows/roblox-trend-tracker.yml   schedule: every 6h at :17, plus manual run
tracker/
  config.json            watchlist: games (aliases, topics, Discord invites), creators, ignoreTerms
  collect.py             one snapshot -> data/
  build.py               data/ -> dashboard/data.js and dist/roblox-trends.html
  dashboard/index.html   the dashboard (loads data.js)
  dashboard/data.js      generated; committed so the dashboard opens without a build
  data/
    games.json           metadata per universe id
    videos.json          creator videos, 120-day window
    snapshots/YYYY-MM.jsonl  one line per run
  README.md              short how-to
  AGENT_HANDOFF.md       this file
src/                     the separate React prototype (Discord Server Discovery SEO); unrelated to the tracker
```

## 3. Running it

```bash
python3 tracker/collect.py     # about 20 s; needs the 4 hosts below
python3 tracker/build.py
open tracker/dashboard/index.html
```

Hosts the collector must reach: `apis.roblox.com`, `games.roblox.com`, `www.youtube.com`, `discord.com`. In a sandboxed agent environment, add these to its network allowlist. GitHub Actions has open internet access.

GitHub runs scheduled workflows only from the default branch (`main`). Trigger a run by hand from the Actions tab (workflow_dispatch).

## 4. Data schema

### `data/snapshots/YYYY-MM.jsonl`: one JSON object per line

```json
{
  "ts": "2026-12-17T14:47:56Z",
  "sorts": {
    "top-playing-now": [10774764208, 10563114921, ...],
    "top-trending": [...],
    "up-and-coming": [...]
  },
  "games": {
    "10563114921": [774360, 13012345678, 11100000, "2026-12-16T23:37:00.000Z"]
  },
  "discord": {
    "eggs": [665279, 70042, "<guild id>", "Steal an Egg"],
    "some-expired-invite": null
  }
}
```

- `sorts` lists universe ids in rank order (rank = index + 1).
- `games[id]` is `[playing, visits, favorites, updated]`. A change in `updated` between snapshots means the game published a new version.
- `discord[code]` is `[members, online, guildId, guildName]`, or `null` when the invite failed (expired or invalid, which is a signal in itself).

### `data/youtube_search.jsonl` (only with a YouTube key)

One line per daily search: `{ts, games: {"<universeId>": {q, count, estimate, videos: [[videoId, channelId, channelTitle, title, publishedAt, views]...]}}}`. `count` is capped at 50 per game (one page). `data/youtube_state.json` holds the last search time; `data/creators.json` holds subscriber, view and video counts per tracked creator.

### `data/games.json`

`{ "<universeId>": { name, rootPlaceId, creator, creatorType, created, genre, firstSeen } }`. `firstSeen` is when the tracker first saw the game in any list, which is how new entrants are flagged.

### `data/videos.json`

Array, newest first: `{ id, creator, title, published, views, desc, games: [universeId...], firstSeen, viewHistory: [[ts, views]...] }`. `games` is recomputed on every run for videos still in a feed.

### `dashboard/data.js` (built)

`window.TRACKER_DATA = { generated, trackingSince, snapshotCount, has24h, has7d, sorts, creators, games: [...], families: {word: [ids]}, youtube: {searchedAt, suggestedChannels, creatorStats}, events: [...], videos: [...] }`. Each game also carries `families` (its format words, largest first) and `yt` (uploads48h, channels, views48h, topChannels) when YouTube search has run. Each game carries `playing`, `playing24h`, `playing7d`, `ranks`, `updated`, `updates` (version times in the last 30 days), `series` ([ts, players]), `discord` (per invite with `series` [ts, members, online]), `videos7d`, `videos30d`, `newEntrant`, `watch`.

Change calculations use the latest snapshot at least 18 hours old (24h) or 6 days old (7d).

## 5. Config (`tracker/config.json`)

| Key | What it does |
|---|---|
| `sorts` | Which Roblox explore lists to record |
| `games[]` | Watchlist. `universeId`, `name`, `aliases` and `topics` (extra match terms for videos), `discord` (invites: `code`, `label`, optional `official: true`, optional `kind: "utility"` for notifier/bot servers) |
| `creators[]` | YouTube `name` and `channelId` (`UC...`). Find an id from a channel page's `externalId` |
| `ignoreTerms` | Cleaned game names too generic to match on (e.g. "the phone") |
| `events[]` | Dated events the tracker can't see (an announced update), shown on the timeline: `universeId`, `date`, `label`, optional `expected: true`, `source` |
| `families[]` | Optional hand-made families for formats without a shared word: `word`, `games` (universe ids) |

To find the Discord servers competing for a game: look up the SERP for "[game] discord" (Ahrefs `serp-overview`), take the `discord.com/invite/{code}` URLs, and add them as invites.

## 6. Findings so far (Dec 17, 2026)

- **Top games:** Anime Pixel Legends about 1.34M live players (Ahrefs first saw the search term on Nov 26), Steal An Egg about 774K, Brookhaven about 425K, Adopt Me! about 411K.
- **Steal an Egg search (Ahrefs, US, latest month):** "steal an egg" 25,338; "steal an egg discord" 5,174; "steal an egg codes" 4,615. Searches for the Discord beat searches for codes. "anime pixel legends discord" is 648 against 1,446 for the game name.
- **"Gingerbread Dragon" (Steal an Egg):** a Divine pet sold only as a code with a $29.99 plush. Launched with Update 17 ("Wrath of Krampus") on Dec 12; Part 2 was expected Dec 19 at 15:00 UTC. Ahrefs had no data for the term yet, which is why the fresher signals matter.
- **Discord fragmentation:** the Google top 6 for "steal an egg discord" are six different invites. About 1.54M members across 7 servers: /eggs 665K, /eggnotify (notifier bot) 375K, /stealaegg 335K, /robloxstealanegg 112K, /andcollectrarepets 25K, /steal-an-egg 21K, /eggnotifier 10K. The creator group is "and Collect Rare Pets", so /andcollectrarepets ("Official Community") is likely the official server, and it is one of the smallest. Discord's own /servers/ page appears only in the AI Overview.
- **Creators:** none of the 10 tracked large creators mentioned Steal an Egg or Anime Pixel Legends in recent uploads. Coverage of these games comes from guide channels and code sites; add some.
- **Update timing:** 71 of the top 98 games updated within 48 hours (holiday events), so update recency needs player change alongside it to mean anything.

## 7. Known limits

- Roblox explore and games endpoints are unofficial and could change or start needing auth.
- Discord invite counts are approximate and only cover invites we list.
- RSS gives the last 15 uploads per channel; a busy channel can drop videos between runs (6-hour runs make this unlikely).
- Video-to-game matching is text-based and imperfect. Big creators often don't name the game in titles.
- No search-demand series yet; Ahrefs monthly volumes lag fresh topics by weeks.

## 8. Design references

- Magic Patterns project with three explored directions (constellation map, influence flow, orbit view): https://www.magicpatterns.com/os/iKkpETnp5jvLymyi71MeM4. The dashboard implements the orbit view plus the influence flow.
- FigJam board with the signal chain and the Steal An Egg constellation: https://www.figma.com/board/UvGfsvx2xpbQi0ucqAvclg

## 9. Roadmap

1. Add guide and news YouTube channels, and Discord invites for the top 10 games.
2. Weekly Ahrefs pull: volume for "[game]", "[game] discord", "[game] codes", "[game] trello", and the top 10 results for "[game] discord" (which servers rank, and whether discord.com/servers appears).
3. Lead/lag analysis per game: days from update, to creator coverage, to Discord growth.
4. Weekly digest (Notion or email): breakouts, update-driven spikes, creator radar, Discord gaps, fading games.
5. Shared developers and shared Discord members as further observed links in the orbit.
