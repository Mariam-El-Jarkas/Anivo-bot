<p align="center">
  <img src="assets/logo.png" alt="ANIVO logo" width="240">
</p>

<h1 align="center">ANIVO 🌸</h1>

<h3 align="center">Your personal anime news assistant.</h3>

[![News check](https://github.com/Mariam-El-Jarkas/Anivo-bot/actions/workflows/scheduled-check.yml/badge.svg)](https://github.com/Mariam-El-Jarkas/Anivo-bot/actions/workflows/scheduled-check.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Google Gemini](https://img.shields.io/badge/AI-Google%20Gemini-8E75B2?logo=googlegemini&logoColor=white)
![Discord](https://img.shields.io/badge/Delivery-Discord-5865F2?logo=discord&logoColor=white)
![GitHub Actions](https://img.shields.io/badge/Automation-GitHub%20Actions-2088FF?logo=githubactions&logoColor=white)

ANIVO is an automated anime news assistant. It follows trusted anime news sources around the clock, rewrites each fresh story in clear Modern Standard Arabic with Google Gemini, and delivers up-to-date news, trailers, episode alerts and weekly charts straight to Discord. It runs entirely on GitHub Actions, so no server has to stay on.

## Get ANIVO

1. Open the [install link](https://discord.com/oauth2/authorize?client_id=1573668367313797230) and tap **Authorize**.
2. In any Discord chat, type `/subscribe`.
3. ANIVO sends you a welcome message, then fresh anime news, trailers and new episode alerts as direct messages.

ANIVO never messages anyone who has not subscribed. Type `/unsubscribe` at any time to stop.

## Features

- **Fast, free sources:** Anime News Network, Anime Corner, Anime Trending, Siliconera and MyAnimeList, checked every 5 minutes. Extra RSS feeds can be added with `EXTRA_FEEDS`.
- **Only fresh news:** stories from the last 24 hours, each sent once. The same story from two sites is sent once.
- **No reposts:** repeated and reposted items are dropped.
- **Natural Arabic:** Gemini rewrites with a different style each time and avoids repeating recent openings, so messages don't all sound alike. Anime titles and names stay in English.
- **Poster images:** normal news arrives with the story's poster.
- **Video news:** trailers and teasers arrive as one bold Arabic line, the YouTube link, and the ANIVO signature.
- **Open to everyone:** anyone can subscribe with `/subscribe` and leave with `/unsubscribe`. A short cooldown per person keeps spam out.
- **Slash commands in Discord:** `/schedule`, `/top-anime` and `/top-characters`.
- **Episode alerts:** every newly aired episode is sent once, with the official streaming link (Crunchyroll first) and the ANIVO signature.
- **Failure alerts:** if every source fails, ANIVO sends a notice instead of staying silent.

## Discord commands

| Command | What you get |
|---|---|
| `/subscribe` | Start receiving ANIVO news and episode alerts in your direct messages. Open to everyone. |
| `/unsubscribe` | Stop receiving ANIVO messages. Open to everyone. |
| `/schedule` | The weekly anime schedule as image pages. Add `day` for one day only. |
| `/top-anime` | This week's Anime Trending top anime chart. |
| `/top-characters` | This week's top male and female characters. |

`/schedule`, `/top-anime` and `/top-characters` are reserved for the user IDs listed in `ALLOWED_USER_IDS`, and their results arrive as DMs to every ID in `DISCORD_USER_IDS`. `/subscribe` and `/unsubscribe` are open to everyone. Setup details are in [`discord-commands/`](discord-commands/).

## How it works

```mermaid
flowchart LR
    A[News sites RSS] --> B[Filter: 24h, reposts, duplicates, seen]
    B --> C[Gemini Arabic rewrite]
    C --> D[Poster or YouTube link]
    D --> E[Discord DM]
    B --> F[(SQLite memory)]
    G[Discord slash command] --> H[Cloudflare Worker]
    H --> I[GitHub Actions: Run a command]
    I --> E
```

- **News:** `ANIVO - Scheduled source check` runs every 5 minutes, sends up to 5 new stories per run, and saves what it has seen in `data/anivo.db`.
- **Episodes:** `ANIVO - Check new episodes` runs every 10 minutes and sends each newly aired episode once.
- **Commands:** a small Cloudflare Worker receives the Discord command, checks the Discord signature and the allowed users, and starts the `ANIVO - Run a command` workflow, which sends the result.

## Project structure

```text
Anivo-bot/
├── .github/workflows/
│   ├── scheduled-check.yml          # news check, every 5 minutes
│   ├── anivo-command.yml            # runs /schedule, /top-anime, /top-characters
│   ├── register-discord-commands.yml# one-time command registration
│   └── episode-check.yml            # new episode alerts, every 10 minutes
├── anivo/
│   ├── run.py                       # entry point and news pipeline
│   ├── sources.py                   # feeds, Anime Trending charts, schedule
│   ├── rewriter.py                  # Gemini prompts and Arabic styles
│   ├── media.py                     # YouTube link and poster lookup
│   ├── discord_client.py            # Discord DM delivery
│   ├── subscribers.py               # subscriber list and replies
│   ├── ranking_image.py             # chart and schedule images
│   └── state.py                     # SQLite memory
├── discord-commands/
│   ├── worker.js                    # Cloudflare Worker for slash commands
│   └── register-commands.mjs        # registers the commands with Discord
├── data/anivo.db                    # seen stories (committed by the workflow)
├── .env.example
└── requirements.txt
```

## Setup

### Repository secrets

Add these under **Settings → Secrets and variables → Actions**:

| Secret | Purpose |
|---|---|
| `GEMINI_API_KEY` | Google Gemini API key |
| `DISCORD_BOT_TOKEN` | Discord bot token |
| `DISCORD_USER_IDS` | Recipient Discord user IDs, separated by commas |
| `SUBS_SECRET` | Shared password between GitHub and the Worker for the subscriber list |
| `EXTRA_FEEDS` | Optional extra RSS feed URLs |

Optional settings: `GEMINI_MODEL` (default `gemini-3.5-flash-lite`), `ANIVO_RETENTION_DAYS` (default 7). Never commit keys or tokens.

### Slash commands (one time)

1. In the Discord Developer Portal, copy the application's **Public Key** and **Application ID**.
2. Create a Cloudflare Worker from `discord-commands/worker.js` and add its variables:
   - `DISCORD_PUBLIC_KEY`: the Public Key
   - `ALLOWED_USER_IDS`: user IDs allowed to run commands, separated by commas
   - `SUBS_SECRET` (secret): the same value as the repository secret of that name
   - `SUBS`: a Cloudflare KV namespace binding that stores the subscriber list privately, outside this repository
   - `GITHUB_TOKEN` (secret): a fine-grained token for this repository with **Actions: Read and write**. It expires, so renew it before the expiry date.
3. Add two cron triggers to the Worker (every 5 and every 10 minutes). They start the news and episode checks on time.
4. Set the Worker URL as the **Interactions Endpoint URL** in the Developer Portal.
5. Run the **ANIVO - Register Discord commands** workflow once and enter the Application ID.

### Run something by hand

Open **Actions**, pick a workflow, and choose **Run workflow**. `ANIVO - Run a command` lets you pick `schedule`, `top-anime` or `top-characters`.

## Data sources

- News: public RSS feeds listed in `anivo/sources.py`.
- Charts: [Anime Trending](https://www.animetrending.com) public chart pages.
- Schedule and episodes: [AniList](https://anilist.co) airing data, with links to the official streaming service.

## Notes

- Checks are started on a timer by the Worker, so a story or episode can still arrive a few minutes late.
- Subscribers' IDs are stored privately and are never published in this repository.
- Arabic text is generated by AI, so a quick read before sharing is recommended.
- Official subtitles depend on the streaming service. Crunchyroll offers Arabic subtitles on many titles, but not all.

## Author

Created by [Mariam El Jarkas](https://github.com/Mariam-El-Jarkas), Founder of Kovelis.
