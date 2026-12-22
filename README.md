<p align="center">
  <img src="assets/banner.png" alt="ANIVO banner" width="100%">
</p>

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

ANIVO watches anime news sites, rewrites each fresh story in clear Modern Standard Arabic with Google Gemini, and sends it to a private Discord DM, ready to copy into a community chat. It runs for free on GitHub Actions, so no computer or server has to stay on.

## Features

- **Fast, free sources:** Anime News Network, Anime Corner, Anime Trending, Siliconera and MyAnimeList, checked every 5 minutes. Extra RSS feeds can be added with `EXTRA_FEEDS`.
- **Only fresh news:** stories from the last 24 hours, each sent once. The same story from two sites is sent once.
- **No reposts:** reposts and retweet-style items are dropped.
- **Natural Arabic:** Gemini rewrites with a different style each time and avoids repeating recent openings, so messages don't all sound alike. Anime titles and names stay in English.
- **Poster images:** normal news arrives with the story's poster.
- **Video news:** trailers and teasers arrive as one bold Arabic line, the YouTube link, and the ANIVO signature.
- **Slash commands in Discord:** `/schedule`, `/top-anime` and `/top-characters`.
- **Failure alerts:** if every source fails, ANIVO tells you instead of staying silent.

## Discord commands

| Command | What you get |
|---|---|
| `/schedule` | The weekly anime schedule as image pages. Add `day` for one day only. |
| `/top-anime` | This week's Anime Trending top anime chart. |
| `/top-characters` | This week's top male and female characters. |

Only the user IDs listed in `ALLOWED_USER_IDS` can use them. Results arrive as DMs to every ID in `DISCORD_USER_IDS`. Setup details are in [`discord-commands/`](discord-commands/).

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
- **Commands:** a small Cloudflare Worker receives the Discord command, checks the Discord signature and the allowed users, and starts the `ANIVO - Run a command` workflow, which sends the result.

GitHub does not guarantee the exact minute a scheduled run starts, so a story can arrive a few minutes late.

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
| `EXTRA_FEEDS` | Optional extra RSS feed URLs |

Optional settings: `GEMINI_MODEL` (default `gemini-3.5-flash-lite`), `ANIVO_RETENTION_DAYS` (default 7). Never commit keys or tokens.

### Slash commands (one time)

1. In the Discord Developer Portal, copy the application's **Public Key** and **Application ID**.
2. Create a Cloudflare Worker from `discord-commands/worker.js` and add its variables:
   - `DISCORD_PUBLIC_KEY`: the Public Key
   - `ALLOWED_USER_IDS`: user IDs allowed to run commands, separated by commas
   - `GITHUB_TOKEN` (secret): a fine-grained token for this repository with **Actions: Read and write**. It expires, so renew it before the expiry date.
3. Set the Worker URL as the **Interactions Endpoint URL** in the Developer Portal.
4. Run the **ANIVO - Register Discord commands** workflow once and enter the Application ID.

### Run something by hand

Open **Actions**, pick a workflow, and choose **Run workflow**. `ANIVO - Run a command` lets you pick `schedule`, `top-anime` or `top-characters`.

## Data sources

- News: public RSS feeds listed in `anivo/sources.py`.
- Charts: [Anime Trending](https://www.animetrending.com) public chart pages.
- Schedule and episodes: AniList airing data (WitAnime and Jikan are tried first for the schedule but are unreachable from GitHub). It lists the day, poster and title but no air times, so none are shown.

## Limitations

- X (Twitter) accounts are not used. There is no free, reliable way to read them.
- Machine-written Arabic should be read before publishing.
- Episode alerts use AniList airing data and link to the official stream (Crunchyroll first, which has Arabic subtitles on many titles, not all). Arabic-subtitle fan sites such as WitAnime block GitHub servers, so they are not used.
