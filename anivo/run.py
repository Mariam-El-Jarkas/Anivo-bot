
import random
import time
import sys

from anivo.sources import fetch_all
from anivo.state import load, save
from anivo.rewriter import SkipItem, rewrite
from anivo.discord_client import send_news
from anivo.media import find_video_link, is_video_news
from anivo import subscribers
from anivo.discord_client import DMRefused, send_dm, send_message, bold, SIGNATURE
from anivo.ranking_image import (
    build_character_image,
    build_ranking_image,
    build_schedule_images,
    current_week_data,
)
from anivo.sources import (
    NEWS_FEEDS,
    fetch_anitrendz_chart,
    fetch_anime_schedule,
    fetch_recent_episodes,
)
from anivo.state import get_cache, set_cache

MAX_AGE_SECONDS = 24 * 60 * 60
FUTURE_TOLERANCE_SECONDS = 300
MAX_PER_RUN = 5
SENT_TITLES_KEY = "news:sent_titles"
ALERT_KEY = "news:source_alert"
SOURCES_KEY = "news:sources_v2"
BACKLOG_HOURS = 3
ALERT_EVERY_SECONDS = 6 * 60 * 60
NEWS_FEED_LABELS = [label for label, _ in NEWS_FEEDS]
STOP_WORDS = {"the", "a", "an", "of", "to", "in", "for", "and", "on", "with", "new", "anime"}


def _words(title):
    cleaned = "".join(ch.lower() if ch.isalnum() else " " for ch in title)
    return {word for word in cleaned.split() if word not in STOP_WORDS and len(word) > 1}


def is_duplicate_story(title, sent_titles, threshold=0.7):
    """The same story often appears on several news sites; send it once."""
    words = _words(title)
    if len(words) < 3:
        return False
    for other in sent_titles:
        other_words = _words(other)
        shared = words & other_words
        smaller = min(len(words), len(other_words))
        if len(shared) >= 4 and smaller and len(shared) / smaller >= threshold:
            return True
    return False


EPISODE_LINES = [
    'الحلقة {ep} من أنمي "{name}" نزلت الآن على {site}',
    'صدرت الحلقة {ep} من أنمي "{name}" وهي متاحة على {site}',
    'الحلقة الجديدة ({ep}) من أنمي "{name}" صارت على {site}',
    'تقدرون تشاهدون الحلقة {ep} من أنمي "{name}" الآن على {site}',
]


def episode_message(item):
    line = random.choice(EPISODE_LINES).format(ep=item["episode"], name=item["anime"], site=item["site"])
    return f"{bold(line)}\n\n{item['url']}\n\n{bold(SIGNATURE)}"


def alert_if_all_sources_failed(failures):
    if len(failures) < len(NEWS_FEED_LABELS):
        return
    last = (get_cache(ALERT_KEY) or {}).get("at", 0)
    if time.time() - last < ALERT_EVERY_SECONDS:
        return
    send_message(
        "⚠️ **ANIVO:** كل مصادر الأخبار فشلت في هذه الدورة. قد يكون هناك عطل مؤقت أو تغيّر في المواقع."
    )
    set_cache(ALERT_KEY, {"at": time.time()})


def main():
    if "--subscribe" in sys.argv:
        index = sys.argv.index("--subscribe")
        user_id, interaction_token = sys.argv[index + 1], sys.argv[index + 2]
        welcome = bold(
            "أهلاً بك في أنيفو، تم تفعيل اشتراكك بنجاح.\n"
            "ستصلك أحدث أخبار الأنمي والحلقات الجديدة هنا.\n"
            "لإيقاف الرسائل في أي وقت اكتب /unsubscribe\n\n"
            + SIGNATURE
        )
        try:
            send_dm(user_id, welcome)
        except DMRefused:
            subscribers.edit_reply(
                interaction_token,
                "تعذّر إرسال رسالة خاصة لك. افتح الرسائل الخاصة من إعدادات الخصوصية في ديسكورد، "
                "أو انضم إلى سيرفر أنيفو ثم اكتب /subscribe مرة أخرى.",
            )
            print(f"[INFO] DM refused for {user_id}")
            return
        subscribers.add_subscriber(user_id)
        subscribers.edit_reply(interaction_token, "✅ تم الاشتراك. تفقّد رسائلك الخاصة.")
        print("[DONE] New subscriber added.")
        return

    if "--top-anime" in sys.argv:
        anime_items = fetch_anitrendz_chart("top-anime", 10)
        week = {
            "no": anime_items[0].get("week_no"),
            "season": anime_items[0].get("season"),
            "date": anime_items[0].get("chart_date"),
        }
        content = f"**أفضل 10 أنميات أسبوعية من Anime Trending**\n\n{SIGNATURE}"
        image_bytes = build_ranking_image(
            anime_items,
            title="Top 10 Anime This Week",
            source_url="https://www.animetrending.com/charts/top-anime",
            week=week,
        )
        send_message(content, image_bytes=image_bytes, filename="anivo-top-anime-week.png")
        print("[DONE] Sent top anime of the week.")
        return

    if "--top-characters" in sys.argv:
        male = fetch_anitrendz_chart("male-characters", 5)
        female = fetch_anitrendz_chart("female-characters", 5)
        character_items = [
            {
                **item,
                "character_group": group,
                "sub_text": f"{label} · {item.get('sub_text', '')}",
            }
            for entries, group, label in (
                (male, "male", "Male"),
                (female, "female", "Female"),
            )
            for item in entries
        ]
        content = f"**أفضل 10 شخصيات أسبوعية من Anime Trending**\n\n{SIGNATURE}"
        character_week = {
            "no": character_items[0].get("week_no"),
            "season": character_items[0].get("season"),
            "date": character_items[0].get("chart_date"),
        }
        image_bytes = build_character_image(
            character_items,
            week=character_week,
            source_url="https://www.animetrending.com/charts/male-characters",
        )
        send_message(content, image_bytes=image_bytes, filename="anivo-top-characters-week.png")
        print("[DONE] Sent top characters of the week.")
        return

    if "--episodes" in sys.argv:
        items = fetch_recent_episodes()
        first_run = not get_cache("episodes:initialized")
        sent_count = 0
        for item in reversed(items):  # oldest first
            cache_key = f"episode:{item['id']}"
            if get_cache(cache_key):
                continue
            set_cache(cache_key, {"sent": not first_run})
            if first_run:
                continue  # first run: remember what is already out, send nothing
            send_message(episode_message(item), include_subscribers=True)
            sent_count += 1
        set_cache("episodes:initialized", {"at": time.time()})
        print(f"[DONE] Sent {sent_count} new episodes.")
        return

    if "--schedule" in sys.argv:
        day = None
        if len(sys.argv) >= 3:
            day = sys.argv[sys.argv.index("--schedule") + 1]
        schedule = fetch_anime_schedule(day)
        if not schedule:
            raise RuntimeError(
                "No anime schedule data was available from WitAnime, Jikan, or AniList; "
                "see the source warnings above."
            )
        heading = f"**جدول صدور الأنمي - {day}**" if day else "**جدول صدور الأنمي أسبوعياً**"
        image_pages = build_schedule_images(
            schedule,
            week=current_week_data(),
            today=time.strftime("%A"),
        )
        if not image_pages:
            raise RuntimeError("The anime schedule could not be rendered into image pages.")
        for page_number, image_bytes in enumerate(image_pages, start=1):
            page_heading = f"{heading} ({page_number}/{len(image_pages)})" if len(image_pages) > 1 else heading
            send_message(
                f"{page_heading}\n\n{SIGNATURE}",
                image_bytes=image_bytes,
                filename=f"anivo-anime-weekly-schedule-{page_number:02}.png",
            )
        print(f"[DONE] Sent anime release schedule ({len(image_pages)} page(s)).")
        return

    state = load()
    items, failures = fetch_all()

    if not items:
        print("No feed items available.")
        alert_if_all_sources_failed(failures)
        return

    now = time.time()
    cutoff = now - MAX_AGE_SECONDS

    seen = set(state["seen"])

    recent = []
    old_count = 0
    undated_count = 0

    for item in items:
        published_at = item.get("published_at")

        if published_at is None:
            undated_count += 1
            continue

        if published_at < cutoff or published_at > now + FUTURE_TOLERANCE_SECONDS:
            old_count += 1
            continue

        recent.append(item)

    print(f"[FILTER] Recent (last 24h): {len(recent)}")
    print(f"[FILTER] Old/out-of-range: {old_count}")
    print(f"[FILTER] Missing publication date: {undated_count}")

    # First run on the new sources: don't flood the DM with a day of backlog.
    # Only the last few hours are sent; older posts are marked as seen.
    if not get_cache(SOURCES_KEY):
        backlog_cutoff = now - BACKLOG_HOURS * 60 * 60
        for item in recent:
            if item["published_at"] < backlog_cutoff:
                seen.add(item["id"])
        set_cache(SOURCES_KEY, {"started": now})
        recent = [item for item in recent if item["id"] not in seen]

    # Oldest first, so news arrives in the order it was published.
    fresh = sorted(
        (item for item in recent if item["id"] not in seen),
        key=lambda item: item["published_at"],
    )

    sent_titles = (get_cache(SENT_TITLES_KEY) or {}).get("titles", [])
    sent_count = 0

    for item in fresh:
        if sent_count >= MAX_PER_RUN:
            break
        if is_duplicate_story(item["title"], sent_titles):
            seen.add(item["id"])
            print(f"[DUPLICATE] {item['link']}")
            continue
        try:
            video_link = find_video_link(item) if is_video_news(item) else None
            news_text = rewrite(item, video=bool(video_link))
            send_news(item, news_text, video_link)

            seen.add(item["id"])
            sent_titles = (sent_titles + [item["title"]])[-60:]
            sent_count += 1
            print(f"[SENT] {item['link']}")

        except SkipItem as exc:
            # Permanent skip: don't retry this post on every run.
            seen.add(item["id"])
            print(f"[SKIPPED] {item.get('link')}: {exc}")
        except Exception as exc:
            print(f"[ERROR] {item.get('link')}: {exc}")

    set_cache(SENT_TITLES_KEY, {"titles": sent_titles})
    save({
        "initialized": True,
        "seen": list(seen)[-2000:]
    })

    print(f"[DONE] Sent {sent_count} recent news posts.")


if __name__ == "__main__":
    main()
