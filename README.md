# Discord Server Discovery — SEO Growth Prototype

**Author:** Tyler Vick
**Context:** Staff Product Manager, Growth & SEO — Discord interview artifact
**Built with:** React 19 + Vite

---

A working interactive prototype that demonstrates two untapped organic growth levers for Discord's Server Discovery surface. Built to show product thinking grounded in real SEO data and structured around Discord's existing product surfaces.

![Forum Channel Discovery — main view](screenshots/01-forum-discovery-main.png)

## Quick Start

```bash
git clone https://github.com/tyvick-4/discord-server-discovery-prototype.git
cd discord-server-discovery-prototype
npm install
npm run dev
# → http://localhost:5173
```

Use the top nav bar to switch between the two prototypes.

---

## The Two Prototypes

### 1. Forum Channel Discovery

**Growth lever:** Make Discord's forum channel content indexable by search engines, turning community conversations into organic acquisition channels.

![SEO Layer with Google SERP preview](screenshots/03-serp-preview.png)

**The problem:** Discord has ~19M active servers, but Google can't meaningfully crawl or index the content inside them. Meanwhile, the same conversations happen on Reddit — where Google *does* crawl them — and Reddit captures 63-68% of its traffic from organic search. Discord captures ~4%.

**What this prototype shows:**

- **Player View (left panel):** A reimagined server invite page that surfaces live forum threads — giving searchers a preview of the community's actual content before joining. This is the page Google would index.
- **Admin View (right panel):** A growth dashboard showing the north star metric (externally-referred joins retained at 7 days), forum discovery setup checklist, and top search queries driving joins.
- **SEO Layer toggle:** Click "View SEO Layer" to reveal:
  - How the server would appear in Google Search results with `DiscussionForumPosting` structured data (JSON-LD)
  - A simulated Google SERP showing rich results with forum thread snippets, reply counts, and engagement signals
  - Retention comparison: 71% for search-referred joins vs. 24% for Server Discovery joins

**SEO concepts demonstrated:**

| Concept | Implementation |
|---|---|
| **Structured Data (JSON-LD)** | `DiscussionForumPosting` + `Organization` schema markup on server pages |
| **Rich Results** | Google SERP preview showing threaded discussions with engagement metrics |
| **Content Indexability** | Forum posts surfaced on public-facing invite pages for crawler access |
| **Search Intent Matching** | Long-tail queries like "hollow reach riftwalker build guide" → direct server join |

---

### 2. Referral Quality Intelligence

**Growth lever:** Show server admins which external traffic sources drive *retained, engaged members* vs. drive-by joins — reframing growth from volume to quality.

![Referral Quality Intelligence dashboard](screenshots/04-referral-quality-main.png)

**The problem:** Discord's Server Insights shows join volume by source, but doesn't surface retention or engagement quality per referrer. Server Discovery drives the most joins by volume — but has the lowest retention rate.

![Discovery Paradox insight](screenshots/05-referral-quality-insights.png)

**What this prototype shows:**

- **Quality View:** A referral source table adding 1-week retention, communicator rate (avg messages), and friends-driven % to each invite source
- **The Discovery Paradox callout:** Server Discovery drives 3,100 joins but only 22% retention — while YouTube referrals (290 joins) retain at 83%
- **Organic Search Intelligence panel:** Placeholder for Ahrefs/keyword data showing which search terms drive high-intent traffic to the server's content

**The compounding flywheel:**

```
SEO-structured server pages
    → intercept high-intent searchers
        → better retention (they found what they were looking for)
            → healthier server signals
                → higher Discovery ranking
                    → more quality members
```

---

## Why This Matters for Discord

Discord's organic search traffic is a fraction of comparable platforms. The core insight: **Discord already has the content** (forum channels, threads, discussions) — it just isn't exposing it to search engines in a structured way.

| Platform | Organic Search Share | Why |
|---|---|---|
| Reddit | 63-68% | Every post is a crawlable, indexable page with structured data |
| Stack Overflow | ~70% | Question/answer pages with `QAPage` schema |
| Discord | ~4% | Server content locked behind authentication; no structured data |

By adding `DiscussionForumPosting` schema to public forum channel content and surfacing it on indexable invite pages, Discord could:

1. **Capture long-tail search traffic** that currently goes to Reddit mirrors of Discord conversations
2. **Improve join quality** by matching searchers to communities based on content relevance, not browse volume
3. **Give admins actionable data** on which external channels drive retained members

---

## Project Structure

```
src/
├── App.jsx                                  # Top-level prototype switcher
├── components/
│   ├── ForumInvitePrototype.jsx             # Prototype 1: forum discovery invite page
│   ├── StructuredDataDemo.jsx               # SEO layer: JSON-LD + before/after comparison
│   ├── SerpPreview.jsx                      # Google rich result simulator
│   ├── JsonLdBlock.jsx                      # Syntax-highlighted JSON-LD viewer
│   ├── ServerInsightsReferralQuality.jsx    # Prototype 2: referral quality dashboard
│   ├── AhrefsPanel.jsx                      # Organic search intelligence panel
│   ├── ViewToggle.jsx                       # Volume ↔ Quality toggle
│   ├── InsightCallout.jsx                   # Discovery Paradox callout
│   └── QualityBadge.jsx                     # Quality score dot-meter badge
├── data/
│   ├── mockTrafficSources.js                # Referral source data with retention metrics
│   └── mockAhrefsData.js                    # Ahrefs keyword data (placeholder + shape)
└── styles/
    └── tokens.css                           # Discord dark-mode design tokens
```

## Tech Stack

- **React 19** + **Vite 7** — fast local dev, zero-config deploy
- **Discord design tokens** — dark-mode CSS variables matching Discord's visual language
- **DM Sans** (Google Fonts) — closest open-source match to Discord's `gg sans`
- **lucide-react** — icon library
- No external UI framework dependencies
