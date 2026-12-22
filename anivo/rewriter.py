import os
import random

import requests

from anivo.state import get_cache, set_cache
from anivo.youtube import find_official_trailer

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"

RECENT_KEY = "rewriter:recent_openers"
RECENT_LIMIT = 12

# Different journalistic shapes, so members don't see the same template every time.
STYLES = [
    "ابدأ بالحدث الأهم مباشرة في جملة قوية، ثم أضف التفاصيل.",
    "ابدأ باسم العمل أو الشخصية ثم اذكر الخبر.",
    "ابدأ بالتاريخ أو التوقيت إن وُجد في المصدر، ثم الخبر.",
    "ابدأ بسؤال قصير يثير الاهتمام ثم أجب عنه بالخبر.",
    "اكتب الخبر بأسلوب موجز في سطرين أو ثلاثة.",
    "ابدأ بعبارة تعكس طبيعة الخبر (إعلان، تأكيد، عودة، جديد...) دون تكرار الصيغ المعتادة.",
]

# Openers the group members complained about. Never start with these.
BANNED_OPENERS = [
    "استدل ستار",
]


def _recent_openers():
    return (get_cache(RECENT_KEY) or {}).get("openers", [])


def _remember_opener(text):
    first = text.strip().splitlines()[0].strip() if text.strip() else ""
    opener = " ".join(first.split()[:3])
    if not opener:
        return
    openers = (_recent_openers() + [opener])[-RECENT_LIMIT:]
    set_cache(RECENT_KEY, {"openers": openers})


def _build_prompt(item, style, avoid):
    avoid_text = "، ".join(f"«{opener}»" for opener in avoid) or "لا يوجد"
    banned_text = "، ".join(f"«{opener}»" for opener in BANNED_OPENERS)
    return (
        "أنت محرر أخبار أنمي لقناة ANIVO. أعد صياغة الخبر باللغة العربية الفصحى بأسلوب صحفي طبيعي، لا ترجمة حرفية.\n"
        "المصدر قد يكون بالإنجليزية أو اليابانية؛ اكتب الخبر بالعربية فقط.\n"
        "أبقِ أسماء الأنمي والشخصيات والأعمال والعناوين الرسمية باللغة الإنجليزية. "
        "لا تخترع معلومات أو تواريخ أو مواسم أو جهات إنتاج. "
        "لا تعرض الإشاعات أو التسريبات كأخبار رسمية؛ وضّح طبيعتها. "
        "إذا لم يكن الخبر عن الأنمي أو المانغا أو الروايات الخفيفة أو ألعاب وأعمال يابانية مرتبطة بالأنمي، أعد فقط NOT_ANIME. "
        "إذا لم تكفِ المعلومات لصياغة خبر موثوق، أعد فقط NEEDS_REVIEW. "
        "أعد نص الخبر فقط دون توقيع ودون رابط.\n\n"
        f"أسلوب هذا الخبر: {style}\n"
        f"ممنوع أن يبدأ الخبر بأي من هذه الصيغ: {banned_text}\n"
        f"تجنب أيضاً بدايات الأخبار الأخيرة: {avoid_text}\n"
        "نوّع في الصياغة والمفردات ولا تستخدم نفس القالب لكل خبر.\n\n"
        f"العنوان: {item.get('title', '')}\n"
        f"النص: {item.get('summary', '')[:1500]}\n"
        f"المصدر: {item.get('source', '')}"
    )


class SkipItem(Exception):
    """The item should not be retried (not anime news, or too little information)."""


def rewrite(item):
    title = item.get("title", "")
    summary = item.get("summary", "")
    combined = f"{title}\n{summary}"
    official_link = None
    if any(marker in combined.lower() for marker in ("trailer", "عرض دعائي", "اعلان", "إعلان", "teaser")):
        try:
            official_link = find_official_trailer(title or summary)
        except Exception:
            official_link = None

    prompt = _build_prompt(item, random.choice(STYLES), _recent_openers())
    response = requests.post(
        URL,
        params={"key": os.environ["GEMINI_API_KEY"]},
        json={"contents": [{"parts": [{"text": prompt}]}],
              "generationConfig": {"temperature": 0.8, "maxOutputTokens": 600}},
        timeout=45,
    )
    response.raise_for_status()
    data = response.json()
    text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
    if not text or "NEEDS_REVIEW" in text or "NOT_ANIME" in text:
        raise SkipItem("Not anime news or insufficient source information; skipped.")
    _remember_opener(text)
    if official_link:
        return f"News link ANIVO\n\n{text}\n\n{official_link}"
    return text
