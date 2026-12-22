"""Video links and poster images for news items."""
import html
import re

import requests

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; ANIVO/0.5)"}
VIDEO_WORDS = (
    "trailer", "teaser", " pv", "pv ", "promo video", "promotional video",
    "commercial", "video", "opening", "ending theme", "عرض دعائي", "عرض تشويقي",
)
YOUTUBE_ID = re.compile(
    r"(?:youtu\.be/|youtube\.com/(?:watch\?v=|embed/|shorts/)|youtube-nocookie\.com/embed/)([\w-]{11})"
)
META_IMAGE = re.compile(
    r'<meta[^>]+(?:property|name)=["\'](?:og:image|twitter:image)["\'][^>]*content=["\']([^"\']+)["\']'
    r'|<meta[^>]+content=["\']([^"\']+)["\'][^>]*(?:property|name)=["\'](?:og:image|twitter:image)["\']',
    re.I,
)


def is_video_news(item):
    text = f" {item.get('title', '')} ".lower()
    return any(word in text for word in VIDEO_WORDS)


def _page(url):
    response = requests.get(url, headers=HEADERS, timeout=20)
    response.raise_for_status()
    return response.text


def _words(text):
    stop = {"the", "new", "anime", "season", "trailer", "teaser", "video", "reveals", "releases", "promo", "official", "key", "visual", "for", "and", "with", "from", "its", "gets", "get"}
    return {w for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(w) > 2 and w not in stop}


def _search_youtube(item):
    """Fallback: first YouTube result whose title matches the news title."""
    title = item.get("title", "")
    wanted = _words(title)
    if not wanted:
        return None
    query = requests.utils.quote(f"{title} official trailer")
    try:
        page = requests.get(
            f"https://www.youtube.com/results?search_query={query}",
            headers={**HEADERS, "Accept-Language": "en-US,en;q=0.9"},
            cookies={"CONSENT": "YES+1"},
            timeout=20,
        ).text
    except Exception:
        return None
    for match in re.finditer(r'"videoRenderer":\{"videoId":"([\w-]{11})".{0,1500}?"title":\{"runs":\[\{"text":"([^"]+)"', page):
        video_id, video_title = match.group(1), match.group(2)
        if len(wanted & _words(video_title)) >= min(2, len(wanted)):
            return f"https://youtu.be/{video_id}"
    return None


def find_video_link(item):
    """Official trailer: search YouTube first; only if that finds nothing, use a link inside the article."""
    found = _search_youtube(item)
    if found:
        return found
    candidates = [item.get("summary", "")]
    try:
        candidates.append(_page(item["link"]))
    except Exception:
        pass
    for text in candidates:
        match = YOUTUBE_ID.search(text or "")
        if match:
            return f"https://youtu.be/{match.group(1)}"
    return None


def find_poster(item):
    """Poster image: from the feed, otherwise the article's own preview image."""
    if item.get("image_url"):
        return item["image_url"]
    try:
        page = _page(item["link"])
    except Exception:
        return None
    match = META_IMAGE.search(page)
    if not match:
        return None
    return html.unescape(match.group(1) or match.group(2))
