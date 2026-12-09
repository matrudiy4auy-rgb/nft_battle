import html
import re
from datetime import datetime

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, InlineKeyboardMarkup

import db
from config import TZ
from emojis import btn


def kb(*rows) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[list(r) for r in rows if r])


def esc(s) -> str:
    return html.escape(str(s if s is not None else ""))


def when(ts) -> str:
    return datetime.fromtimestamp(ts, TZ).strftime("%d.%m.%Y %H:%M") if ts else "—"


def back_btn(cb="m:home", text="Orqaga"):
    return btn("back", text, callback_data=cb)


def cancel_kb():
    return kb([btn("cancel", "Bekor qilish", callback_data="cx")])


def post_url(b):
    if b["chat_username"]:
        return f"https://t.me/{b['chat_username']}/{b['message_id']}"
    cid = str(b["chat_id"])
    if cid.startswith("-100"):
        return f"https://t.me/c/{cid[4:]}/{b['message_id']}"
    return None


def sender(msg):
    """msg.answer ni (matn, tugmalar) ko'rinishidagi oddiy funksiyaga o'raydi."""
    async def _send(text, markup=None):
        await msg.answer(text, reply_markup=markup)
    return _send


async def show(ev, text, markup=None):
    """Callback bo'lsa xabarni tahrirlaydi, bo'lmasa yangi xabar yuboradi."""
    if isinstance(ev, CallbackQuery):
        try:
            await ev.message.edit_text(text, reply_markup=markup)
            return
        except TelegramBadRequest as ex:
            if "not modified" in str(ex).lower():
                return
        await ev.message.answer(text, reply_markup=markup)
    else:
        await ev.answer(text, reply_markup=markup)


def main_menu(admin: bool):
    rows = [
        [btn("nft_create", "NFT battle yaratish", callback_data="c:nft", style="primary"),
         btn("my_nft", "Mening NFT battlelarim", callback_data="l:nft")],
        [btn("vote_create", "Ovoz battle yaratish", callback_data="c:ovoz", style="primary"),
         btn("my_vote", "Mening ovoz battlelarim", callback_data="l:ovoz")],
        [btn("vote_war", "Ovoz Jang", callback_data="c:jang", style="primary")],
        [btn("check_vote", "Ovoz Battle tekshirish", callback_data="k:ovoz")],
        [btn("check_war", "Ovoz Jang tekshirish", callback_data="k:jang")],
        [btn("random_create", "Random konkurs yaratish", callback_data="c:random", style="primary"),
         btn("my_random", "Mening random konkurslarim", callback_data="l:random")],
        [btn("my_channel", "Mening kanalim", callback_data="ch:list")],
        [btn("top", "Top Reytinglar", callback_data="top")],
        [btn("settings", "Sozlamalar", callback_data="l:all"),
         btn("add_points", "Ball qo'shish", callback_data="pt:pick", style="primary")],
        [btn("finish", "Battle / konkursni tugatish", callback_data="l:fin", style="danger")],
        [btn("referral", "Referal va reyting", callback_data="ref")],
    ]
    if admin:
        rows.append([btn("admin", "Admin panel", callback_data="adm:home", style="success")])
    return kb(*rows)


# ---------- kanal yordamchilari ----------
async def resolve_chat(bot, m):
    """Forward qilingan post, @username, t.me havola yoki -100... ID dan chatni topadi."""
    fo = getattr(m, "forward_origin", None)
    if fo is not None and getattr(fo, "chat", None) is not None:
        return await bot.get_chat(fo.chat.id)
    t = (m.text or "").strip()
    mm = re.search(r"(?:@|t\.me/)([A-Za-z0-9_]{4,})", t)
    if mm:
        return await bot.get_chat("@" + mm.group(1))
    if re.fullmatch(r"-100\d+", t):
        return await bot.get_chat(int(t))
    return None


async def check_channel_admin(bot, chat, user_id, skip_user=False):
    """Xato matnini qaytaradi, hammasi joyida bo'lsa None."""
    try:
        bm = await bot.get_chat_member(chat.id, bot.id)
    except Exception:
        return "Bot kanalda topilmadi. Avval botni kanalga admin qiling."
    if bm.status not in ("administrator", "creator"):
        return "Bot kanalda admin emas. Botni admin qiling."
    if getattr(bm, "can_post_messages", True) is False:
        return "Botga kanalga xabar yuborish huquqini bering."
    if not skip_user:
        try:
            um = await bot.get_chat_member(chat.id, user_id)
        except Exception:
            return "Siz bu kanalda topilmadingiz."
        if um.status not in ("administrator", "creator"):
            return "Siz bu kanalda admin emassiz."
    return None


async def is_member(bot, chat_id, uid, strict=False) -> bool:
    """A'zomi? strict=False bo'lsa tekshirib bo'lmaganda to'smaydi."""
    try:
        mm = await bot.get_chat_member(chat_id, uid)
    except Exception:
        return not strict
    return mm.status not in ("left", "kicked")


async def force_unsubscribed(bot, uid):
    """Foydalanuvchi o'tmagan majburiy kanallar. Zayafka kanalda so'rov yuborgan ham o'tgan hisoblanadi."""
    out = []
    for c in await db.fetchall("SELECT * FROM force_channels"):
        is_req = c["kind"] == "request"
        if await is_member(bot, c["chat_id"], uid, strict=is_req):
            continue
        if is_req and await db.fetchone("SELECT 1 FROM join_requests WHERE chat_id=? AND user_id=?",
                                        (c["chat_id"], uid)):
            continue
        out.append(c)
    return out
