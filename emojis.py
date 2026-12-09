"""
Emoji tizimi.

Har bir emoji "slot" (key) ga ega. Slotga premium emoji ID biriktirilsa:
  - xabar matnida  <tg-emoji emoji-id="ID">🙂</tg-emoji>  ko'rinadi
  - tugmada        icon_custom_emoji_id=ID  ko'rinadi
ID biriktirilmagan bo'lsa, oddiy (default) emoji ko'rsatiladi.
"""
import re

from aiogram.client.session.middlewares.base import BaseRequestMiddleware
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

import db

# (key, nomi, oddiy emoji)
DEFAULTS = [
    ("hello", "Salomlashuv", "👋"), ("bot", "Bot", "🤖"), ("ok", "Tasdiq", "✅"),
    ("cancel", "Bekor / xato", "❌"), ("lock", "Qulf", "🔒"), ("clock", "Vaqt", "⏳"),
    ("back", "Orqaga", "⬅️"), ("home", "Bosh menyu", "🏠"),
    ("plus", "Qo'shish (+)", "➕"), ("minus", "Ayirish (-)", "➖"),
    ("trash", "O'chirish", "🗑"), ("edit", "Tahrirlash", "✏️"),
    ("nft_create", "NFT battle yaratish", "🖼"), ("my_nft", "Mening NFT battlelarim", "📁"),
    ("vote_create", "Ovoz battle yaratish", "🗳"), ("my_vote", "Mening ovoz battlelarim", "📂"),
    ("vote_war", "Ovoz Jang", "⚔️"), ("check_vote", "Ovoz battle tekshirish", "🔎"),
    ("check_war", "Ovoz Jang tekshirish", "🛡"), ("random_create", "Random konkurs", "🎲"),
    ("my_random", "Mening random konkurslarim", "🎁"), ("my_channel", "Mening kanalim", "📢"),
    ("top", "Top reytinglar", "🏆"), ("settings", "Sozlamalar", "⚙️"),
    ("add_points", "Ball qo'shish", "🎯"), ("finish", "Tugatish", "🏁"),
    ("referral", "Referal", "👥"), ("link", "Havola", "🔗"), ("crown", "Toj", "👑"),
    ("join", "Qatnashish", "📝"), ("results", "Natijalar", "📊"), ("post_view", "Postni ko'rish", "👁"),
    ("share", "Ulashish", "📤"), ("vote", "Ovoz berish", "👍"), ("trophy", "Kubok", "🏆"),
    ("people", "Ishtirokchilar", "👥"), ("fire", "Olov", "🔥"),
    ("admin", "Admin panel", "🛠"), ("stats", "Statistika", "📈"), ("broadcast", "Xabar yuborish", "📣"),
    ("emoji", "Emojilar", "😀"), ("ban", "Ban", "🚫"), ("pin", "Majburiy obuna", "📌"),
    ("user", "Foydalanuvchi", "👤"),
]

_cache: dict[str, tuple[str, str | None]] = {}
_premium_on = True
_PH = re.compile(r"\{e:([a-z0-9_]+)\}")
_TGE = re.compile(r'<tg-emoji emoji-id="\d+">(.*?)</tg-emoji>', re.S)


async def load():
    """DB dan keshni yangilaydi (yetishmayotgan standart slotlarni qo'shadi)."""
    global _cache, _premium_on
    for k, label, d in DEFAULTS:
        await db.execute(
            "INSERT OR IGNORE INTO emojis(key,label,default_emoji,custom) VALUES(?,?,?,0)", (k, label, d))
    rows = await db.fetchall("SELECT key, default_emoji, premium_id FROM emojis")
    _cache = {r["key"]: (r["default_emoji"], r["premium_id"]) for r in rows}
    _premium_on = (await db.get_setting("premium_on", "1")) == "1"


def premium_enabled() -> bool:
    return _premium_on


def get(key: str):
    return _cache.get(key, ("▪️", None))


def e(key: str) -> str:
    """Matn (HTML) ichida ishlatiladigan emoji."""
    d, pid = get(key)
    if pid and _premium_on:
        return f'<tg-emoji emoji-id="{pid}">{d}</tg-emoji>'
    return d


def render(text: str) -> str:
    """Matndagi {e:key} belgilarini emojiga almashtiradi."""
    return _PH.sub(lambda m: e(m.group(1)), text or "")


def btn(key: str | None, text: str, **kw) -> InlineKeyboardButton:
    """Emojili tugma. Premium ID bo'lsa ikonka, bo'lmasa oddiy emoji matn oldida."""
    d, pid = get(key) if key else ("", None)
    if pid and _premium_on:
        return InlineKeyboardButton(text=text, icon_custom_emoji_id=pid, **kw)
    return InlineKeyboardButton(text=f"{d} {text}".strip(), **kw)


def default_for_id(pid: str) -> str:
    for d, p in _cache.values():
        if p == pid:
            return d
    return "▪️"


def strip_premium(method) -> bool:
    """So'rovdan premium emojilarni olib tashlaydi (oddiy emojiga qaytaradi)."""
    changed = False
    for attr in ("text", "caption"):
        v = getattr(method, attr, None)
        if isinstance(v, str) and "<tg-emoji" in v:
            setattr(method, attr, _TGE.sub(r"\1", v))
            changed = True
    rm = getattr(method, "reply_markup", None)
    if isinstance(rm, InlineKeyboardMarkup):
        rows = []
        for row in rm.inline_keyboard:
            nr = []
            for b in row:
                pid = getattr(b, "icon_custom_emoji_id", None)
                if pid:
                    data = b.model_dump(exclude_none=True)
                    data.pop("icon_custom_emoji_id", None)
                    data["text"] = f"{default_for_id(pid)} {data['text']}".strip()
                    nr.append(InlineKeyboardButton(**data))
                    changed = True
                else:
                    nr.append(b)
            rows.append(nr)
        method.reply_markup = InlineKeyboardMarkup(inline_keyboard=rows)
    return changed


class PremiumFallback(BaseRequestMiddleware):
    """Telegram premium emojini qabul qilmasa, so'rov oddiy emoji bilan qayta yuboriladi."""

    async def __call__(self, make_request, bot, method):
        try:
            return await make_request(bot, method)
        except TelegramBadRequest as ex:
            msg = str(ex).lower()
            if any(w in msg for w in ("emoji", "icon", "document_invalid", "entit")) and strip_premium(method):
                return await make_request(bot, method)
            raise
