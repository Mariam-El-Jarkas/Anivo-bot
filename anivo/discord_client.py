import os
import time

import requests

from anivo.media import find_poster
from anivo import subscribers

API = "https://discord.com/api/v10"
SIGNATURE = "🌸 أنيفو || ANIVO 🌸"


def recipient_ids():
    raw = os.getenv("DISCORD_USER_IDS") or os.getenv("DISCORD_USER_ID", "")
    values = [value.strip() for value in raw.replace(",", " ").split() if value.strip()]
    return [value for value in values if value.isdigit()]


class DMRefused(RuntimeError):
    """Discord will not let the bot message this person (blocked, no shared server, left)."""


SEND_PAUSE_SECONDS = 0.4


def _headers():
    return {
        "Authorization": f"Bot {os.environ['DISCORD_BOT_TOKEN']}",
        "Content-Type": "application/json",
        "User-Agent": "ANIVO/0.4",
    }


def send_dm(recipient_id, content, image_url=None, image_bytes=None, filename="anivo.png"):
    headers = _headers()
    dm = requests.post(
        f"{API}/users/@me/channels",
        headers=headers,
        json={"recipient_id": recipient_id},
        timeout=20,
    )
    if not dm.ok:
        detail = dm.text[:500]
        if dm.status_code in (400, 403, 404):
            raise DMRefused(f"{dm.status_code} {detail}")
        raise RuntimeError(
            f"Discord rejected DM-channel creation for recipient {recipient_id}: "
            f"{dm.status_code} {detail}"
        )
    payload = {"content": content[:2000]}
    if image_bytes:
        payload["embeds"] = [{"image": {"url": f"attachment://{filename}"}}]
        multipart_headers = dict(headers)
        multipart_headers.pop("Content-Type", None)
        sent = requests.post(
            f"{API}/channels/{dm.json()['id']}/messages",
            headers=multipart_headers,
            data={"payload_json": __import__("json").dumps(payload)},
            files={"files[0]": (filename, image_bytes, "image/png")},
            timeout=25,
        )
    else:
        if image_url:
            payload["embeds"] = [{"image": {"url": image_url}}]
        sent = requests.post(
            f"{API}/channels/{dm.json()['id']}/messages",
            headers=headers,
            json=payload,
            timeout=25,
        )
    if sent.status_code in (403, 404):
        raise DMRefused(f"{sent.status_code} {sent.text[:300]}")
    sent.raise_for_status()


def send_message(
    content,
    image_url=None,
    recipient_ids_override=None,
    image_bytes=None,
    filename="anivo.png",
    include_subscribers=False,
):
    """Send to the owners (always) and, for news and episodes, to every subscriber."""
    owners = recipient_ids_override or recipient_ids()
    if not owners:
        raise RuntimeError(
            "No valid Discord recipient IDs configured. "
            "Set DISCORD_USER_IDS to numeric Discord user IDs."
        )
    for recipient_id in owners:
        send_dm(recipient_id, content, image_url, image_bytes, filename)
    if not include_subscribers:
        return
    for subscriber_id in subscribers.fetch_subscribers():
        if subscriber_id in owners:
            continue
        time.sleep(SEND_PAUSE_SECONDS)
        try:
            send_dm(subscriber_id, content, image_url, image_bytes, filename)
        except DMRefused as error:
            print(f"[INFO] Removing subscriber {subscriber_id}: {error}")
            try:
                subscribers.remove_subscriber(subscriber_id)
            except Exception as remove_error:
                print(f"[WARN] Could not remove {subscriber_id}: {remove_error}")
        except Exception as error:
            print(f"[WARN] DM to subscriber {subscriber_id} failed: {error}")


def bold(text):
    return "\n".join(f"**{line}**" if line else "" for line in text.strip().splitlines())


def send_news(item, arabic, video_link=None):
    """Video news: bold sentence, the video link, signature. Other news: text + poster."""
    if video_link:
        content = f"{bold(arabic)}\n\n{video_link}\n\n{bold(SIGNATURE)}"
        send_message(content, include_subscribers=True)
        return
    content = bold(f"{arabic}\n\nالمصدر: {item['link']}\n\n{SIGNATURE}")
    send_message(content, find_poster(item), include_subscribers=True)
