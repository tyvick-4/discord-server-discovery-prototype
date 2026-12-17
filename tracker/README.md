# Roblox trend tracker (v0)

Tracks what's rising on Roblox and how much of that interest lands in Discord, without scraping Reddit.

| Signal | Source | Auth |
|---|---|---|
| Top Playing, Trending, Up-and-Coming lists | `apis.roblox.com/explore-api` | none |
| Live players, visits, favorites, last update time | `games.roblox.com/v1/games` | none |
| Creator uploads (title, description, views) | YouTube channel RSS | none |
| Discord server members and online counts | `discord.com/api/v10/invites/{code}?with_counts=true` | none |

## Run it

```bash
python3 tracker/collect.py   # one snapshot, about 20 seconds
python3 tracker/build.py     # rebuild the dashboard data
open tracker/dashboard/index.html   # build.py also writes tracker/dist/roblox-trends.html, one shareable file (not committed)
```

Standard library Python only; nothing to install.

## Configure

Edit `tracker/config.json`:

- **games**: watchlist entries with `aliases` and `topics` (used to match creator videos, e.g. "gingerbread dragon") and `discord` invites to track. Games in the Roblox lists are tracked automatically even if they're not here.
- **creators**: YouTube channel IDs. Guide and news channels are worth adding: the big creators rarely name the game in titles.
- **ignoreTerms**: game names too generic to match on (e.g. "the phone").

Mark an invite `"official": true` only after confirming it from the game's Roblox page; Roblox's social-links API needs a login, so this isn't automatic.

## Schedule

`.github/workflows/roblox-trend-tracker.yml` runs every 6 hours and commits new data. GitHub only runs scheduled workflows from the **default branch**, so the schedule starts once this is merged to `main`.

## Data

- `data/snapshots/YYYY-MM.jsonl`: one line per run: list ranks, `[players, visits, favorites, updated]` per game, `[members, online, guildId, name]` per invite
- `data/games.json`: game metadata, with `firstSeen` for spotting new entrants
- `data/videos.json`: creator videos (120 days) with matched games and view history

About 20 KB per snapshot, roughly 3 MB a month at 4 runs a day.

## Not yet

- Search demand (Ahrefs or Google Trends) per game and query intent (discord / codes / trello)
- Who ranks for "[game] discord", tracked over time
- Weekly digest written from the week's changes
