
import os
import requests
import feedparser
import calendar
import re
import json
import html
import time
from datetime import datetime, timezone, timedelta
from xml.etree import ElementTree
from urllib.parse import urljoin

# X/Twitter feeds are no longer available for free (fxtwitter, nitter and
# similar mirrors return 404/403/410/429/451). ANIVO now reads fast anime news
# sites that publish real RSS feeds. Verified from GitHub Actions on 2026-12-22.
NEWS_FEEDS = [
    ("Anime News Network", "https://www.animenewsnetwork.com/all/rss.xml"),
    ("Anime Corner", "https://animecorner.me/feed/"),
    ("Anime Trending", "https://anitrendz.net/news/feed"),
    ("Siliconera", "https://www.siliconera.com/feed/"),
    ("MyAnimeList", "https://myanimelist.net/rss/news.xml"),
]
HTML_TAG = re.compile(r"<[^>]+>")


def clean_text(value):
    return re.sub(r"\s+", " ", html.unescape(HTML_TAG.sub(" ", value or ""))).strip()


def is_repost(item):
    text = f"{item.get('title', '')} {item.get('summary', '')}".strip().lower()
    return text.startswith(("rt @", "rt by", "reposted", "retweet"))


def parse_feed(url, label):
    response = requests.get(
        url,
        timeout=25,
        headers={"User-Agent": "Mozilla/5.0 (compatible; ANIVO/0.3)"},
    )
    response.raise_for_status()
    feed = feedparser.parse(response.content)

    if feed.bozo and not feed.entries:
        raise ValueError("Invalid or unreadable RSS feed")

    items = []

    for entry in feed.entries:
        link = entry.get("link")
        title = clean_text(entry.get("title"))
        summary = clean_text(entry.get("summary") or entry.get("description") or "")

        if not link or not (title or summary):
            continue

        published = (
            entry.get("published_parsed")
            or entry.get("updated_parsed")
        )

        published_at = (
            calendar.timegm(published)
            if published else None
        )

        image_url = ""

        for enclosure in entry.get("enclosures", []):
            if (enclosure.get("type") or "").startswith("image/"):
                image_url = enclosure.get("href") or enclosure.get("url") or ""
                if image_url:
                    break

        if not image_url:
            media = entry.get("media_content") or entry.get("media_thumbnail") or []
            if media:
                image_url = media[0].get("url", "")

        items.append({
            "id": entry.get("id") or link,
            "title": title,
            "summary": summary,
            "link": link,
            "image_url": image_url,
            "source": label,
            "published_at": published_at,
        })

    return items


def fetch_all():
    """Return (items, failures). Reposts are dropped here."""
    results = []
    failures = []

    feeds = list(NEWS_FEEDS)
    for index, url in enumerate(
        filter(None, (v.strip() for v in os.getenv("EXTRA_FEEDS", "").split(","))), 1
    ):
        feeds.append((f"Extra feed {index}", url))

    for label, url in feeds:
        try:
            fetched = [i for i in parse_feed(url, label) if not is_repost(i)]
            results.extend(fetched)
            print(f"[OK] {label}: {len(fetched)} posts")
        except Exception as exc:
            failures.append(label)
            print(f"[WARN] {label}: {exc}")

    return results, failures


def fetch_anime_schedule(day=None):
    try:
        witanime_schedule = fetch_witanime_schedule(day)
        if witanime_schedule:
            return witanime_schedule
    except requests.RequestException as exc:
        print(f"[WARN] WitAnime schedule unavailable: {exc}")

    data = []
    for attempt in range(2):
        try:
            response = requests.get(
                "https://api.jikan.moe/v4/schedules",
                params={"filter": "tv"},
                headers={"User-Agent": "ANIVO/0.4"},
                timeout=25,
            )
            response.raise_for_status()
            data = response.json().get("data", []) or []
            break
        except requests.RequestException as exc:
            if attempt == 0 and isinstance(exc, (requests.ConnectionError, requests.Timeout)):
                print(f"[WARN] Jikan schedule request failed; retrying once: {exc}")
                time.sleep(2)
                continue
            print(f"[WARN] Jikan schedule unavailable: {exc}")
            break
    if day:
        day = day.lower()
        data = [item for item in data if (item.get("broadcast", {}).get("day") or "").lower() == day]

    schedule = []
    for item in data[:50]:
        title = item.get("title")
        broadcast = item.get("broadcast", {}) or {}
        images = item.get("images", {}) or {}
        image = images.get("webp") or images.get("jpg") or {}
        schedule.append({
            "title": title,
            "day": broadcast.get("day"),
            "time": broadcast.get("time"),
            "timezone": broadcast.get("timezone"),
            "image_url": image.get("large_image_url") or image.get("image_url"),
            "url": item.get("url"),
        })
    if schedule:
        return schedule

    try:
        schedule = fetch_anilist_schedule(day)
    except (requests.RequestException, ValueError) as exc:
        print(f"[WARN] AniList schedule unavailable: {exc}")
        return []
    if not schedule:
        print("[WARN] AniList returned no upcoming airing entries.")
    return schedule


def fetch_anilist_schedule(day=None):
    query = """
    query ($page: Int!, $startTime: Int!, $endTime: Int!) {
      Page(page: $page, perPage: 50) {
        airingSchedules(
          airingAt_greater: $startTime
          airingAt_lesser: $endTime
          sort: TIME
        ) {
          airingAt
          episode
          media {
            title { english romaji }
            siteUrl
            coverImage { extraLarge large }
          }
        }
      }
    }
    """
    now = int(datetime.now(timezone.utc).timestamp())
    end = now + 7 * 24 * 60 * 60
    wanted_day = day.lower() if day else None
    schedule = []

    for page in (1, 2):
        response = requests.post(
            "https://graphql.anilist.co",
            json={
                "query": query,
                "variables": {"page": page, "startTime": now, "endTime": end},
            },
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json",
                "User-Agent": "ANIVO/0.4",
            },
            timeout=25,
        )
        response.raise_for_status()
        payload = response.json()
        errors = payload.get("errors")
        if errors:
            messages = "; ".join(error.get("message", "Unknown GraphQL error") for error in errors)
            raise ValueError(f"AniList GraphQL error: {messages}")

        entries = payload.get("data", {}).get("Page", {}).get("airingSchedules", [])
        for entry in entries:
            media = entry.get("media") or {}
            titles = media.get("title") or {}
            title = titles.get("english") or titles.get("romaji")
            if not title:
                continue

            airing_at = datetime.fromtimestamp(entry["airingAt"], timezone.utc)
            airing_day = airing_at.strftime("%A")
            if wanted_day and airing_day.lower() != wanted_day:
                continue
            schedule.append({
                "title": title,
                "day": airing_day,
                "time": f"{airing_at:%H:%M} UTC",
                "timezone": "UTC",
                "episode": entry.get("episode"),
                "image_url": (media.get("coverImage") or {}).get("extraLarge")
                or (media.get("coverImage") or {}).get("large"),
                "url": media.get("siteUrl"),
            })

        if len(entries) < 50:
            break
    return schedule


def fetch_witanime_schedule(day=None):
    base = os.getenv("WITANIME_BASE", "https://witanime.site").rstrip("/")
    response = requests.get(
        f"{base}/schedule",
        headers={"User-Agent": "Mozilla/5.0 (compatible; ANIVO/0.4)"},
        timeout=25,
    )
    response.raise_for_status()

    arabic_days = {
        "الاثنين": "Monday",
        "الثلاثاء": "Tuesday",
        "الأربعاء": "Wednesday",
        "الخميس": "Thursday",
        "الجمعة": "Friday",
        "السبت": "Saturday",
        "الأحد": "Sunday",
    }
    wanted = day.title() if day else None
    schedule = []
    markers = list(re.finditer(
        r"الاثنين|الثلاثاء|الأربعاء|الخميس|الجمعة|السبت|الأحد",
        response.text,
    ))

    for index, marker in enumerate(markers):
        english_day = arabic_days[marker.group(0)]
        if wanted and english_day.lower() != wanted.lower():
            continue
        end = markers[index + 1].start() if index + 1 < len(markers) else len(response.text)
        chunk = response.text[marker.end():end]
        anime_cards = re.findall(
            r'<a\b[^>]*href=["\']([^"\']*?/anime/([a-z0-9-]+))["\'][^>]*>(.*?)</a>',
            chunk,
            re.I | re.S,
        )
        for anime_url, slug, card_html in anime_cards:
            title_match = re.search(r"<figcaption\b[^>]*>(.*?)</figcaption>", card_html, re.I | re.S)
            title = (
                re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", title_match.group(1)))).strip()
                if title_match else slug.replace("-", " ").title()
            )
            image_match = re.search(
                r"<img\b[^>]*\bsrc=[\"']([^\"']+)[\"']",
                card_html,
                re.I | re.S,
            )
            image_url = urljoin(base, html.unescape(image_match.group(1))) if image_match else None
            if any(
                item["title"] == title and item["day"] == english_day
                for item in schedule
            ):
                continue
            schedule.append({
                "title": title,
                "day": english_day,
                "time": None,
                "timezone": None,
                "image_url": image_url,
                "url": urljoin(base, anime_url),
            })
    return schedule


def fetch_anime_trending_feed():
    url = os.getenv(
        "ANIME_TRENDING_FEED",
        "https://anitrendz.net/news/feed",
    )
    return parse_feed(url, "Anime Trending")


def find_witanime_episode(anime_name, episode_number):
    search_url = "https://witanime.net/"
    response = requests.get(
        search_url,
        params={"search_param": "animes", "s": anime_name},
        headers={"User-Agent": "Mozilla/5.0 (compatible; ANIVO/0.4)"},
        timeout=25,
    )
    response.raise_for_status()

    links = re.findall(r'href=["\']([^"\']+)["\'][^>]*>([^<]*' + re.escape(anime_name) + r'[^<]*)<', response.text, re.I)
    for link, _label in links:
        if "witanime" in link or link.startswith("/"):
            base = requests.compat.urljoin(search_url, link)
            episode_params = {"ep": episode_number} if episode_number else None
            episode = requests.get(
                base,
                params=episode_params,
                headers={"User-Agent": "Mozilla/5.0"},
                timeout=25,
            )
            episode.raise_for_status()
            direct_links = re.findall(
                r'href=["\']([^"\']+)["\']',
                episode.text,
                re.I,
            )
            for direct in direct_links:
                if "episode-" in direct.lower() or f"-{episode_number}" in direct.lower():
                    return requests.compat.urljoin(base, direct)

    return f"https://witanime.net/?search_param=animes&s={requests.utils.quote(anime_name)}"


def _flight_text(page_html):
    """Join the Next.js streamed (RSC) payload chunks of a page into one string."""
    chunks = re.findall(
        r'self\.__next_f\.push\(\[1,(".*?")\]\)</script>', page_html, re.S
    )
    return "".join(json.loads(chunk) for chunk in chunks)


def fetch_anitrendz_chart(chart="top-anime", limit=10):
    """Read a weekly chart from Anime Trending (formerly AniTrendz).

    The site moved to animetrending.com and now streams its chart data
    inside the page; the old __NEXT_DATA__ block no longer exists.
    """
    base = os.getenv("ANITRENDZ_BASE", "https://www.animetrending.com").rstrip("/")
    response = requests.get(
        f"{base}/charts/{chart}",
        headers={"User-Agent": "Mozilla/5.0 (compatible; ANIVO/0.5)"},
        timeout=25,
        allow_redirects=True,
    )
    response.raise_for_status()
    text = _flight_text(response.text)

    marker = '"data":['
    start = text.find('{"data":[{"ship"')
    if start == -1:
        start = text.find(marker)
        if start == -1:
            raise ValueError(f"Anime Trending chart data not found for {chart}")
        start += len('"data":')
    else:
        start += len('{"data":')
    rows, end = json.JSONDecoder().raw_decode(text[start:])

    meta = {}
    meta_match = re.search(
        r'"chartDate":"([^"]+)","week":(\d+)', text[start + end:]
    ) or re.search(r'"chartDate":"([^"]+)","week":(\d+)', text)
    if meta_match:
        meta = {"date": meta_match.group(1), "week": int(meta_match.group(2))}
    season_match = re.search(
        r'"(WINTER|SPRING|SUMMER|FALL)"," ",(\d{4}),"? ?ANIME SEASON', text
    ) or re.search(r'\["(WINTER|SPRING|SUMMER|FALL)"," ",(\d{4})', text)
    season = season_match.group(1).lower() if season_match else None

    entries = []
    for row in rows:
        if row.get("unranked"):
            continue
        subject = row.get("character") or row.get("anime") or {}
        name = subject.get("name") or subject.get("name_romanji")
        if not name:
            continue
        entries.append({
            "name": name,
            "position": row.get("rank_current"),
            "sub_text": subject.get("subtext") or subject.get("anime_name"),
            "image_url": subject.get("image_full_url")
            or subject.get("image_large_url")
            or subject.get("image_small_url"),
            "previous_position": row.get("last_position"),
            "weeks": row.get("top10_count"),
            "week_no": meta.get("week"),
            "season": season,
            "chart_date": meta.get("date"),
        })
    entries.sort(key=lambda entry: int(entry.get("position") or 10**9))
    if not entries:
        raise ValueError(f"Anime Trending returned no entries for {chart}")
    return entries[:limit]


ANILIST_URL = "https://graphql.anilist.co"
EPISODE_QUERY = """
query ($from: Int, $to: Int) {
  Page(perPage: 50) {
    airingSchedules(airingAt_greater: $from, airingAt_lesser: $to, sort: TIME_DESC) {
      id
      episode
      airingAt
      media {
        title { romaji english }
        format
        countryOfOrigin
        popularity
        isAdult
        externalLinks { site url type }
      }
    }
  }
}
"""
EPISODE_FORMATS = {"TV", "TV_SHORT", "ONA"}
EPISODE_SITES = ("Crunchyroll", "Netflix", "Disney Plus", "Amazon Prime Video")  # official, Arabic subtitles on many titles
MIN_EPISODE_POPULARITY = 3000  # skips obscure shows so the chat is not flooded


def fetch_recent_episodes(hours=6):
    """Episodes that aired in the last few hours, with an official streaming link.

    Uses AniList (reachable from GitHub, unlike WitAnime). The caller decides what
    is new by remembering the ids it already sent.
    """
    now = int(time.time())
    try:
        response = requests.post(
            ANILIST_URL,
            json={"query": EPISODE_QUERY, "variables": {"from": now - hours * 3600, "to": now}},
            timeout=25,
        )
        response.raise_for_status()
        rows = response.json()["data"]["Page"]["airingSchedules"]
    except (requests.RequestException, KeyError, ValueError) as exc:
        print(f"[WARN] AniList episode list unavailable: {exc}")
        return []

    episodes = []
    for row in rows:
        media = row["media"]
        if (
            media.get("isAdult")
            or media.get("format") not in EPISODE_FORMATS
            or media.get("countryOfOrigin") != "JP"
            or (media.get("popularity") or 0) < MIN_EPISODE_POPULARITY
        ):
            continue
        links = [link for link in media.get("externalLinks") or [] if link.get("site") in EPISODE_SITES]
        links.sort(key=lambda link: EPISODE_SITES.index(link["site"]))  # Crunchyroll first
        if not links:
            continue
        title = media["title"]
        episodes.append({
            "id": row["id"],
            "anime": title.get("english") or title.get("romaji"),
            "episode": row["episode"],
            "site": links[0]["site"],
            "url": links[0]["url"],
            "aired_at": row["airingAt"],
        })
    return episodes
