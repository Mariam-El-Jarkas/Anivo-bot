"""Subscriber list, kept in the Cloudflare Worker (not in this public repository)."""
import os

import requests

DEFAULT_URL = "https://anivo-commands.kovelis-agency.workers.dev"
APP_ID = "1573668367313797230"


def _base():
    return (os.getenv("SUBS_URL") or DEFAULT_URL).rstrip("/")


def _headers():
    return {"X-Subs-Secret": os.getenv("SUBS_SECRET", ""), "User-Agent": "ANIVO/0.5"}


def enabled():
    return bool(os.getenv("SUBS_SECRET"))


def fetch_subscribers():
    """Subscriber IDs, or an empty list when the list cannot be read."""
    if not enabled():
        return []
    try:
        response = requests.get(f"{_base()}/subscribers", headers=_headers(), timeout=15)
        response.raise_for_status()
        return [str(v) for v in response.json().get("ids", []) if str(v).isdigit()]
    except Exception as error:  # a broken list must never stop the owners' news
        print(f"[WARN] Could not read subscribers: {error}")
        return []


def _post(path, user_id):
    response = requests.post(
        f"{_base()}{path}", headers=_headers(), json={"id": str(user_id)}, timeout=15
    )
    response.raise_for_status()


def add_subscriber(user_id):
    _post("/subscribers/add", user_id)


def remove_subscriber(user_id):
    _post("/subscribers/remove", user_id)


def edit_reply(interaction_token, text):
    """Replace the 'working...' reply the user saw after typing the command."""
    app_id = os.getenv("DISCORD_APP_ID") or APP_ID
    response = requests.patch(
        f"https://discord.com/api/v10/webhooks/{app_id}/{interaction_token}/messages/@original",
        json={"content": text},
        timeout=15,
    )
    if not response.ok:
        print(f"[WARN] Could not edit reply: {response.status_code}")
