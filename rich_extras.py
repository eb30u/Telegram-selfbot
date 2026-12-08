"""Curated Telegram emoji pack references and safe Rich HTML token rendering."""

import html
import re
from dataclasses import dataclass


# Public Telegram addemoji references. IDs and fallback glyphs are read live
# from Telegram; listing these packs does not install or redistribute them.
PACKS = {
    "iran": ("Emojiran", "iRan · یلدا و طرح‌های ایرانی", "fa"),
    "farsi": ("shahzada_pack_farsi_by_TgEmojiBot", "Afzal · ایموجی‌های فارسی", "fa"),
    "football": ("iraniansLogoFootball", "نشان تیم‌های فوتبال ایران", "fa"),
    "outline": ("OutlineEmoji", "Outline · آیکن‌های خطی", "world"),
    "signs": ("SignsEmoji", "Signs · علامت‌ها", "world"),
    "animated": ("RestrictedEmoji", "Animated Emoji · واکنش‌ها", "world"),
    "hearts": ("HeartsEmoji", "Amoremoji · قلب‌ها", "world"),
    "finance": ("FinanceEmoji", "Finance · گزارش مالی", "world"),
    "ai": ("AIActions", "AI Actions · کار و وضعیت", "world"),
}

TOKEN = re.compile(r":([a-z][a-z0-9_-]{0,31}):([1-9][0-9]{0,2}):")
_HTML_PARTS = re.compile(
    r"(<(?P<tag>code|pre|a|tg-emoji)\b[^>]*>.*?</(?P=tag)>|<[^>]+>)", re.I | re.S
)


@dataclass(frozen=True)
class PackEmoji:
    document_id: int
    alt: str
    free: bool

    def rich_html(self):
        return f'<tg-emoji emoji-id="{self.document_id}">{html.escape(self.alt)}</tg-emoji>'


def emoji_slots(text):
    """Only inspect the first 24 distinct references to the curated packs."""
    slots = {}
    for match in TOKEN.finditer(text):
        alias, number = match.groups()
        if alias in PACKS:
            slots.setdefault(match.group(), (alias, int(number)))
            if len(slots) >= 24:
                break
    return slots


def replace_rich_emoji(markup, resolved, *, premium=True):
    """Substitute visible text only; code, links, attributes and emoji stay intact."""
    if not resolved:
        return markup

    def substitute(match):
        item = resolved.get(match.group())
        if item is None:
            return match.group()
        return item.rich_html() if premium else html.escape(item.alt)

    parts = []
    end = 0
    for tag in _HTML_PARTS.finditer(markup):
        parts.extend((TOKEN.sub(substitute, markup[end:tag.start()]), tag.group()))
        end = tag.end()
    parts.append(TOKEN.sub(substitute, markup[end:]))
    return "".join(parts)
