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


def find_video_link(item):
    """Official video link: a YouTube link found inside the news article itself."""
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
