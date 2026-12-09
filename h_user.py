import re
import time

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, ChatJoinRequest, Message

import db
import emojis
import h_battle
from emojis import btn, e
from ui import back_btn, esc, force_unsubscribed, kb, main_menu, sender, show

router = Router()

WELCOME_DEFAULT = (
    "{e:hello} <b>BOTIMIZGA XUSH KELIBSIZ!</b>\n\n"
    "{e:bot} Botimiz orqali kanalingizda NFT Battle, Ovoz Battle va Random Konkurslar tashkil qilishingiz mumkin!\n\n"
    "{e:ok} Boshlash: botni kanalingizga admin qiling, so'ng pastdagi tugmalardan birini tanlang.\n\n"
    "{e:lock} Konkursni boshlash, natijalar, sozlamalar va ball qo'shish — faqat kanal egasi/adminlari uchun."
)


async def welcome(ev):
    text = emojis.render(await db.get_setting("welcome", WELCOME_DEFAULT))
    await show(ev, text, main_menu(await db.is_admin(ev.from_user.id)))


async def gate(ev) -> bool:
    """Majburiy obunani tekshiradi. O'tsa True."""
    miss = await force_unsubscribed(ev.bot, ev.from_user.id)
    if not miss:
        return True
    rows = []
    for c in miss:
        url = c["invite_link"] or (f"https://t.me/{c['username']}" if c["username"] else None)
        if url:
            label = ("So'rov yuborish: " if c["kind"] == "request" else "") + (c["title"] or c["username"] or "Kanal")
            rows.append([btn("pin", label[:40], url=url)])
    rows.append([btn("ok", "Tekshirish", callback_data="sub:ok", style="success")])
    text = f"{e('lock')} Botdan foydalanish uchun quyidagi kanallarga a'zo bo'ling:"
    await show(ev, text, kb(*rows))
    return False


@router.message(CommandStart())
async def start(m: Message, command: CommandObject, state: FSMContext, new_user: bool = False):
    await state.clear()
    arg = (command.args or "").strip()
    uid = m.from_user.id
    if arg.startswith("ref_") and new_user and arg[4:].isdigit() and int(arg[4:]) != uid:
        ref = int(arg[4:])
        if await db.fetchone("SELECT 1 FROM users WHERE id=?", (ref,)):
            await db.execute("UPDATE users SET ref_by=? WHERE id=?", (ref, uid))
            await db.execute("UPDATE users SET ref_count=ref_count+1 WHERE id=?", (ref,))
            try:
                await m.bot.send_message(ref, f"{e('referral')} Sizning havolangiz orqali yangi foydalanuvchi qo'shildi!")
            except Exception:
                pass
    if not await gate(m):
        return
    mt = re.fullmatch(r"(j|m|p)_(\d+)", arg) or re.fullmatch(r"(v)_(\d+)_(\d+)", arg)
    if mt:
        kind, bid = mt.group(1), int(mt.group(2))
        if kind == "j":
            return await h_battle.do_join(m.bot, m.from_user, sender(m), state, bid)
        if kind == "v":
            return await h_battle.do_vote(m.bot, m.from_user, sender(m), bid, int(mt.group(3)))
        if kind == "m":
            return await h_battle.manage_view(m, bid)
        return await h_battle.points_start(m, state, bid)
    await welcome(m)


@router.message(Command("cancel"))
async def cancel_cmd(m: Message, state: FSMContext):
    await state.clear()
    await m.answer(f"{e('cancel')} Bekor qilindi.")
    await welcome(m)


@router.callback_query(F.data == "cx")
async def cancel_cb(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await cb.answer("Bekor qilindi")
    await welcome(cb)


@router.callback_query(F.data == "m:home")
async def home_cb(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await cb.answer()
    await welcome(cb)


@router.callback_query(F.data == "sub:ok")
async def sub_ok(cb: CallbackQuery):
    if await force_unsubscribed(cb.bot, cb.from_user.id):
        await cb.answer("❌ Hali hamma kanalga a'zo bo'lmadingiz.", show_alert=True)
        return
    await cb.answer("✅")
    await welcome(cb)


@router.callback_query(F.data == "noop")
async def noop(cb: CallbackQuery):
    await cb.answer()


@router.callback_query(F.data == "top")
async def top_cb(cb: CallbackQuery):
    rows = await db.fetchall("SELECT id,name,ref_count FROM users WHERE ref_count>0 "
                             "ORDER BY ref_count DESC LIMIT 10")
    medals = ["🥇", "🥈", "🥉"]
    lines = [f"{medals[i - 1] if i <= 3 else str(i) + '.'} {esc(r['name'])} — <b>{r['ref_count']}</b>"
             for i, r in enumerate(rows, 1)]
    await cb.answer()
    await show(cb, f"{e('top')} <b>Top Reytinglar</b> (referallar bo'yicha)\n\n"
                   + ("\n".join(lines) or "Hozircha bo'sh."), kb([back_btn()]))


@router.callback_query(F.data == "ref")
async def ref_cb(cb: CallbackQuery):
    me = await db.fetchone("SELECT ref_count FROM users WHERE id=?", (cb.from_user.id,))
    cnt = me["ref_count"] if me else 0
    rank = (await db.fetchone("SELECT COUNT(*)+1 r FROM users WHERE ref_count>?", (cnt,)))["r"]
    uname = (await cb.bot.me()).username
    link = f"https://t.me/{uname}?start=ref_{cb.from_user.id}"
    await cb.answer()
    await show(cb, f"{e('hello')} Salom, <b>{esc(cb.from_user.first_name)}</b>!\n\n"
                   f"{e('referral')} Referallaringiz: <b>{cnt}</b>\n{e('trophy')} Reyting: <b>#{rank}</b>\n\n"
                   f"{e('link')} Havolangiz:\n<code>{link}</code>",
               kb([btn("top", "Top Reytinglar", callback_data="top")], [back_btn()]))


@router.chat_join_request()
async def on_join_request(req: ChatJoinRequest):
    """Zayafka kanalga so'rov yuborilganda: yozib qo'yamiz (obuna sifatida hisoblanadi), ixtiyoriy avto-qabul."""
    c = await db.fetchone("SELECT * FROM force_channels WHERE chat_id=? AND kind='request'", (req.chat.id,))
    if not c:
        return
    await db.execute("INSERT OR IGNORE INTO join_requests(chat_id,user_id,created_at,approved) VALUES(?,?,?,0)",
                     (req.chat.id, req.from_user.id, int(time.time())))
    if c["auto_approve"]:
        try:
            await req.approve()
            await db.execute("UPDATE join_requests SET approved=1 WHERE chat_id=? AND user_id=?",
                             (req.chat.id, req.from_user.id))
        except Exception:
            pass
    try:
        await req.bot.send_message(
            req.user_chat_id, f"{e('ok')} So'rovingiz qabul qilindi. Botdan foydalanish uchun /start bosing.")
    except Exception:
        pass
