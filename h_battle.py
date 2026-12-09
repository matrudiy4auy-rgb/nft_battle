import asyncio
import json
import random
import re
import time
from urllib.parse import quote

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

import db
from emojis import btn, e
from ui import (back_btn, cancel_kb, check_channel_admin, esc, is_member, kb, post_url,
                resolve_chat, sender, show, when)

router = Router()

KIND = {
    "nft": ("NFT battle", "nft_create"),
    "ovoz": ("Ovoz battle", "vote_create"),
    "jang": ("Ovoz Jang", "vote_war"),
    "random": ("Random konkurs", "random_create"),
}
MEDALS = ["🥇", "🥈", "🥉"]
COLORS = {"blue": ("🔵 Ko'k", "primary"), "red": ("🔴 Qizil", "danger"), "green": ("🟢 Yashil", "success")}

# Har bir tur uchun so'raladigan maydonlar (tartib bilan) va ularning sharti
FIELDS = {
    "nft": [("hours", None)],
    "ovoz": [("hours", None)],
    "jang": [("endmode", None), ("hours", lambda d: d.get("endmode") == "time"), ("topn", None)],
    "random": [("winners", None), ("color", None), ("btntext", None), ("endmode", None),
               ("hours", lambda d: d.get("endmode") == "time"),
               ("maxp", lambda d: d.get("endmode") == "count")],
}
RANGE = {"hours": (0, 720), "topn": (1, 100), "winners": (1, 100), "maxp": (1, 100000)}


class Create(StatesGroup):
    chan = State()
    post = State()
    ask = State()


class Entry(StatesGroup):
    wait = State()


class Points(StatesGroup):
    num = State()
    amount = State()


class Check(StatesGroup):
    wait = State()


# ---------------------------------------------------------------- yordamchilar
async def getb(bid):
    return await db.fetchone("SELECT * FROM battles WHERE id=?", (bid,))


def cfg_of(b):
    return json.loads(b["cfg"] or "{}")


async def can_manage(b, uid):
    return b["owner_id"] == uid or await db.is_admin(uid)


async def counts(bid):
    p = (await db.fetchone("SELECT COUNT(*) c FROM participants WHERE battle_id=?", (bid,)))["c"]
    v = (await db.fetchone("SELECT COUNT(*) c FROM votes WHERE battle_id=?", (bid,)))["c"]
    return p, v


def person(r):
    name = esc(r["name"] or "—")
    return f"{name} (@{esc(r['username'])})" if r["username"] else name


def standings_text(rows, limit=10):
    lines = []
    for i, r in enumerate(rows[:limit], 1):
        mark = MEDALS[i - 1] if i <= 3 else f"{i}."
        lines.append(f"{mark} №{r['number']} {person(r)} — <b>{r['score']}</b>")
    return "\n".join(lines) or "Hozircha ishtirokchi yo'q."


def channel_kb(b, bot_username):
    cfg, bid = cfg_of(b), b["id"]
    base = f"https://t.me/{bot_username}?start="
    if b["kind"] == "random":
        style = COLORS.get(cfg.get("color", "green"), COLORS["green"])[1]
        top = [btn("random_create", cfg.get("btntext") or "KONKURSGA QO'SHILISH",
                   url=f"{base}j_{bid}", style=style)]
    else:
        top = [btn("join", "Qatnashish", url=f"{base}j_{bid}", style="success")]
    rows = [top, [btn("results", "Natijalar", callback_data=f"res:{bid}", style="primary"),
                  btn("finish", "Tugatish", callback_data=f"fin:{bid}", style="danger")]]
    if b["kind"] != "random":
        rows.append([btn("settings", "Sozlamalar", url=f"{base}m_{bid}"),
                     btn("add_points", "Ball qo'shish", url=f"{base}p_{bid}")])
    return kb(*rows)


async def send_post(bot, b, markup):
    ct, txt = b["content_type"], b["text"] or ""
    if ct == "text":
        return await bot.send_message(b["chat_id"], txt or "·", reply_markup=markup)
    send = {"photo": bot.send_photo, "video": bot.send_video,
            "animation": bot.send_animation, "document": bot.send_document}[ct]
    return await send(b["chat_id"], b["file_id"], caption=txt or None, reply_markup=markup)


# ------------------------------------------------------------ yaratish (wizard)
@router.callback_query(F.data.startswith("c:"))
async def c_start(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await state.update_data(kind=cb.data[2:])
    await cb.answer()
    await pick_channel(cb, state)


async def pick_channel(ev, state: FSMContext):
    chans = await db.fetchall("SELECT * FROM channels WHERE owner_id=?", (ev.from_user.id,))
    if not chans:
        await state.set_state(Create.chan)
        await state.update_data(then="create")
        await show(ev, f"{e('my_channel')} Qaysi kanalga joylaymiz?\n\nKanalning @username'ini yuboring "
                       f"yoki o'sha kanaldan postni forward qiling.\nBot ham, siz ham kanal admini bo'lishingiz kerak.",
                   cancel_kb())
        return
    rows = [[btn("my_channel", c["title"] or c["username"] or str(c["chat_id"]), callback_data=f"cc:{c['id']}")]
            for c in chans]
    rows.append([btn("plus", "Kanal qo'shish", callback_data="cc:new")])
    rows.append([btn("cancel", "Bekor qilish", callback_data="cx")])
    await show(ev, f"{e('my_channel')} Qaysi kanalga joylaymiz?", kb(*rows))


@router.callback_query(F.data == "cc:new")
async def cc_new(cb: CallbackQuery, state: FSMContext):
    await state.set_state(Create.chan)
    await state.update_data(then="create")
    await cb.answer()
    await show(cb, f"{e('my_channel')} Kanalning @username'ini yuboring yoki kanaldan postni forward qiling.",
               cancel_kb())


@router.callback_query(F.data.regexp(r"^cc:\d+$"))
async def cc_pick(cb: CallbackQuery, state: FSMContext):
    c = await db.fetchone("SELECT * FROM channels WHERE id=? AND owner_id=?",
                          (int(cb.data[3:]), cb.from_user.id))
    d = await state.get_data()
    if not c or "kind" not in d:
        await cb.answer("Qaytadan boshlang.", show_alert=True)
        return
    await state.update_data(chat_id=c["chat_id"], chat_title=c["title"], chat_username=c["username"])
    await state.set_state(Create.post)
    await cb.answer()
    kind = d["kind"]
    extra = {"nft": "Qatnashish, Natijalar, Tugatish, Sozlamalar va Ball qo'shish tugmalari avtomatik qo'shiladi.",
             "random": "Konkursga qo'shilish va Natijalar tugmalari avtomatik qo'shiladi."}.get(
        kind, "Qatnashish, Natijalar, Tugatish tugmalari avtomatik qo'shiladi.")
    await show(cb, f"{e(KIND[kind][1])} <b>{KIND[kind][0]} yaratish</b>\n\n"
                   f"Post yuboring (matn, rasm yoki video — sovg'alar, shartlar, g'oliblar).\n{extra}", cancel_kb())


@router.message(Create.chan)
async def chan_input(m: Message, state: FSMContext):
    try:
        chat = await resolve_chat(m.bot, m)
    except TelegramBadRequest:
        chat = None
    if chat is None:
        await m.answer(f"{e('cancel')} Kanal topilmadi. @username yuboring yoki kanaldan post forward qiling.",
                       reply_markup=cancel_kb())
        return
    err = await check_channel_admin(m.bot, chat, m.from_user.id, skip_user=await db.is_admin(m.from_user.id))
    if err:
        await m.answer(f"{e('cancel')} {esc(err)}", reply_markup=cancel_kb())
        return
    await db.execute("INSERT OR IGNORE INTO channels(owner_id,chat_id,username,title) VALUES(?,?,?,?)",
                     (m.from_user.id, chat.id, chat.username, chat.title))
    d = await state.get_data()
    await m.answer(f"{e('ok')} <b>{esc(chat.title)}</b> qo'shildi.")
    if d.get("then") == "create":
        await state.set_state(None)
        await pick_channel(m, state)
    else:
        await state.clear()
        await channels_list(m)


@router.message(Create.post, F.text | F.photo | F.video | F.animation | F.document)
async def got_post(m: Message, state: FSMContext):
    if m.photo:
        ct, fid = "photo", m.photo[-1].file_id
    elif m.video:
        ct, fid = "video", m.video.file_id
    elif m.animation:
        ct, fid = "animation", m.animation.file_id
    elif m.document:
        ct, fid = "document", m.document.file_id
    else:
        ct, fid = "text", None
    txt = m.html_text if (m.text or m.caption) else ""
    limit = 4000 if ct == "text" else 1000
    if len(m.text or m.caption or "") > limit:
        await m.answer(f"{e('cancel')} Matn juda uzun (maksimum {limit} belgi).", reply_markup=cancel_kb())
        return
    await state.update_data(content_type=ct, file_id=fid, text=txt)
    await advance(m, state)


def prompt(field, kind):
    c = cancel_kb().inline_keyboard[0]
    if field == "hours":
        if kind in ("nft", "ovoz"):
            return (f"{e('clock')} Battle necha soat davom etsin? (masalan: 24)\nQo'lda tugatish uchun 0.", kb(c))
        return f"{e('clock')} Necha soatdan keyin avtomatik tugasin? (1–720)", kb(c)
    if field == "endmode":
        rows = [[btn("finish", "Qo'lda", callback_data="cw:endmode:manual")],
                [btn("clock", "Soatli", callback_data="cw:endmode:time")]]
        if kind == "random":
            rows.append([btn("people", "Ishtirokchilar soni bo'yicha", callback_data="cw:endmode:count")])
        return f"{e('finish')} Qachon tugasin?", kb(*rows, c)
    if field == "topn":
        return f"{e('trophy')} Natijalarda nechta o'rin (TOP) ko'rsatilsin? (1–100)", kb(c)
    if field == "winners":
        return f"{e('trophy')} G'oliblar sonini yuboring (1–100):", kb(c)
    if field == "color":
        rows = [[btn(None, label, callback_data=f"cw:color:{k}")] for k, (label, _) in COLORS.items()]
        return "🎨 Tugma rangini tanlang:", kb(*rows, c)
    if field == "btntext":
        return ("🔤 Qatnashish tugmasida qanday matn yozilsin? (masalan: Qatnashish)",
                kb([btn("ok", "Standart matn", callback_data="cw:btntext:default")], c))
    if field == "maxp":
        return f"{e('people')} Nechta ishtirokchiga yetganda avtomatik tugasin? (1–100000)", kb(c)
    return "?", kb(c)


async def advance(ev, state: FSMContext):
    d = await state.get_data()
    for field, cond in FIELDS[d["kind"]]:
        if field in d or (cond and not cond(d)):
            continue
        await state.set_state(Create.ask)
        await state.update_data(ask=field)
        text, markup = prompt(field, d["kind"])
        await show(ev, text, markup)
        return
    await finalize(ev, state)


@router.callback_query(Create.ask, F.data.startswith("cw:"))
async def cw_choice(cb: CallbackQuery, state: FSMContext):
    _, field, value = cb.data.split(":")
    d = await state.get_data()
    if d.get("ask") != field:
        await cb.answer()
        return
    if field == "btntext":
        value = ""
    await state.update_data({field: value})
    await cb.answer()
    await advance(cb, state)


@router.message(Create.ask, F.text)
async def ask_text(m: Message, state: FSMContext):
    d = await state.get_data()
    f, t = d.get("ask"), m.text.strip()
    if f in RANGE:
        lo, hi = RANGE[f]
        if f == "hours" and d.get("endmode") == "time":
            lo = 1
        if not t.isdigit() or not lo <= int(t) <= hi:
            await m.answer(f"{e('cancel')} {lo} dan {hi} gacha son yuboring.", reply_markup=cancel_kb())
            return
        await state.update_data({f: int(t)})
    elif f == "btntext":
        await state.update_data(btntext=t[:40])
    else:
        return
    await advance(m, state)


async def finalize(ev, state: FSMContext):
    d = await state.get_data()
    await state.clear()
    kind = d["kind"]
    hours = int(d.get("hours") or 0)
    cfg = {k: d[k] for k in ("topn", "winners", "btntext", "color", "maxp", "endmode") if k in d}
    plain = re.sub(r"<[^>]+>", "", d.get("text") or "").strip()
    title = (plain.split("\n")[0] if plain else KIND[kind][0])[:60]
    now = int(time.time())
    bid = await db.execute(
        "INSERT INTO battles(kind,owner_id,chat_id,chat_title,chat_username,title,content_type,file_id,text,"
        "status,created_at,ends_at,cfg) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (kind, ev.from_user.id, d["chat_id"], d.get("chat_title"), d.get("chat_username"), title,
         d["content_type"], d.get("file_id"), d.get("text"), "active", now,
         now + hours * 3600 if hours else 0, json.dumps(cfg)))
    b = await getb(bid)
    try:
        uname = (await ev.bot.me()).username
        msg = await send_post(ev.bot, b, channel_kb(b, uname))
    except Exception as ex:
        await db.execute("DELETE FROM battles WHERE id=?", (bid,))
        await show(ev, f"{e('cancel')} Kanalga yuborib bo'lmadi: <code>{esc(ex)}</code>\n"
                       f"Bot kanalda admin ekanini tekshiring.", kb([back_btn()]))
        return
    await db.execute("UPDATE battles SET message_id=? WHERE id=?", (msg.message_id, bid))
    b = await getb(bid)
    rows = []
    if post_url(b):
        rows.append([btn("post_view", "Postni ko'rish", url=post_url(b))])
    rows.append([btn("settings", "Boshqarish", callback_data=f"bm:{bid}")])
    rows.append([back_btn("m:home", "Bosh menyu")])
    await show(ev, f"{e('ok')} <b>{KIND[kind][0]} kanalga joylandi!</b>", kb(*rows))


# ------------------------------------------------------------------ qatnashish
async def do_join(bot, user, send, state: FSMContext, bid: int):
    b = await getb(bid)
    if not b or b["status"] != "active":
        await send(f"{e('cancel')} Bu battle/konkurs topilmadi yoki tugagan.")
        return
    if not await is_member(bot, b["chat_id"], user.id):
        rows = []
        if b["chat_username"]:
            rows.append([btn("my_channel", "Kanalga o'tish", url=f"https://t.me/{b['chat_username']}")])
        rows.append([btn("ok", "Tekshirish", callback_data=f"jc:{bid}", style="success")])
        await send(f"{e('lock')} Qatnashish uchun avval <b>{esc(b['chat_title'])}</b> kanaliga a'zo bo'ling.",
                   kb(*rows))
        return
    p = await db.fetchone("SELECT * FROM participants WHERE battle_id=? AND user_id=?", (bid, user.id))
    if not p:
        n = (await db.fetchone("SELECT COALESCE(MAX(number),0)+1 n FROM participants WHERE battle_id=?",
                               (bid,)))["n"]
        await db.execute("INSERT INTO participants(battle_id,user_id,number,joined_at) VALUES(?,?,?,?)",
                         (bid, user.id, n, int(time.time())))
        p = await db.fetchone("SELECT * FROM participants WHERE battle_id=? AND user_id=?", (bid, user.id))
    cfg, kind = cfg_of(b), b["kind"]
    uname = (await bot.me()).username

    if kind == "random":
        await send(f"{e('ok')} <b>Siz konkursga qatnashdingiz!</b>\n\n🔢 Raqamingiz: №{p['number']}\n"
                   f"G'oliblar natijalar e'lon qilinganda tasodifiy tanlanadi.",
                   kb([btn("post_view", "Postni ko'rish", url=post_url(b))] if post_url(b) else []))
        if cfg.get("endmode") == "count":
            total, _ = await counts(bid)
            if total >= int(cfg.get("maxp", 10 ** 9)):
                await finish_battle(bot, bid)
        return

    if kind == "nft" and not p["entry_msg"]:
        await state.set_state(Entry.wait)
        await state.update_data(bid=bid)
        await send(f"{e('ok')} <b>Siz qatnashdingiz!</b> Raqamingiz: №{p['number']}\n\n"
                   f"🖼 Endi NFT'ingizni yuboring (rasm/video, xohlasangiz izoh bilan yoki oddiy matn). "
                   f"U kanalga joylanadi va odamlar shu yerda ovoz beradi.", cancel_kb())
        return

    link = f"https://t.me/{uname}?start=v_{bid}_{p['number']}"
    share = f"https://t.me/share/url?url={quote(link)}&text={quote('Menga ovoz bering! №' + str(p['number']))}"
    await send(f"{e('ok')} <b>Siz qatnashdingiz!</b>\n\n🔢 Raqamingiz: №{p['number']}\n"
               f"{e('link')} Sizning ovoz havolangiz:\n<code>{link}</code>\n\n"
               f"Ovoz yig'ish uchun «Ulashish» tugmasi orqali havolani do'stlaringizga yuboring.",
               kb([btn("share", "Ulashish", url=share, style="primary")],
                  [btn("results", "Natijalar", callback_data=f"br:{bid}")]))


@router.callback_query(F.data.startswith("jc:"))
async def join_check(cb: CallbackQuery, state: FSMContext):
    await cb.answer()
    await do_join(cb.bot, cb.from_user, sender(cb.message), state, int(cb.data[3:]))


@router.message(Entry.wait, F.text | F.photo | F.video | F.animation | F.document)
async def entry_got(m: Message, state: FSMContext):
    bid = (await state.get_data())["bid"]
    b = await getb(bid)
    p = await db.fetchone("SELECT * FROM participants WHERE battle_id=? AND user_id=?", (bid, m.from_user.id))
    if not b or b["status"] != "active" or not p:
        await state.clear()
        await m.answer(f"{e('cancel')} Battle tugagan.")
        return
    cap = f"<b>№{p['number']}</b> — {esc(m.from_user.full_name)}"
    body = m.html_text if (m.text or m.caption) else ""
    if body:
        cap += f"\n\n{body}"
    markup = kb([btn("vote", "Ovoz berish · 0", callback_data=f"nv:{bid}:{m.from_user.id}")])
    try:
        if m.photo:
            sent = await m.bot.send_photo(b["chat_id"], m.photo[-1].file_id, caption=cap,
                                          reply_markup=markup, reply_to_message_id=b["message_id"])
        elif m.video:
            sent = await m.bot.send_video(b["chat_id"], m.video.file_id, caption=cap,
                                          reply_markup=markup, reply_to_message_id=b["message_id"])
        elif m.animation:
            sent = await m.bot.send_animation(b["chat_id"], m.animation.file_id, caption=cap,
                                              reply_markup=markup, reply_to_message_id=b["message_id"])
        elif m.document:
            sent = await m.bot.send_document(b["chat_id"], m.document.file_id, caption=cap,
                                             reply_markup=markup, reply_to_message_id=b["message_id"])
        else:
            sent = await m.bot.send_message(b["chat_id"], cap, reply_markup=markup,
                                            reply_to_message_id=b["message_id"])
    except Exception as ex:
        await m.answer(f"{e('cancel')} Kanalga joylab bo'lmadi: <code>{esc(ex)}</code>")
        return
    await db.execute("UPDATE participants SET entry_msg=? WHERE battle_id=? AND user_id=?",
                     (sent.message_id, bid, m.from_user.id))
    await state.clear()
    chat_b = dict(b)
    chat_b["message_id"] = sent.message_id
    rows = [[btn("post_view", "NFT postim", url=post_url(chat_b))]] if post_url(chat_b) else []
    await m.answer(f"{e('ok')} NFT'ingiz kanalga joylandi!", reply_markup=kb(*rows, [back_btn("m:home", "Bosh menyu")]))


# --------------------------------------------------------------------- ovoz
async def do_vote(bot, user, send, bid: int, number: int):
    b = await getb(bid)
    if not b or b["status"] != "active" or b["kind"] not in ("ovoz", "jang"):
        await send(f"{e('cancel')} Bu battle topilmadi yoki tugagan.")
        return
    t = await db.fetchone("SELECT * FROM participants WHERE battle_id=? AND number=?", (bid, number))
    if not t:
        await send(f"{e('cancel')} Ishtirokchi topilmadi.")
        return
    if t["user_id"] == user.id:
        await send(f"{e('cancel')} O'zingizga ovoz bera olmaysiz.")
        return
    if not await is_member(bot, b["chat_id"], user.id):
        rows = [[btn("my_channel", "Kanalga o'tish", url=f"https://t.me/{b['chat_username']}")]] \
            if b["chat_username"] else []
        await send(f"{e('lock')} Ovoz berish uchun avval <b>{esc(b['chat_title'])}</b> kanaliga a'zo bo'ling, "
                   f"so'ng havolani qayta oching.", kb(*rows))
        return
    ok = await db.update("INSERT OR IGNORE INTO votes(battle_id,voter_id,target_id,created_at) VALUES(?,?,?,?)",
                         (bid, user.id, t["user_id"], int(time.time())))
    if not ok:
        await send(f"{e('cancel')} Siz bu battleda allaqachon ovoz bergansiz.")
        return
    n = (await db.fetchone("SELECT COUNT(*) c FROM votes WHERE battle_id=? AND target_id=?",
                           (bid, t["user_id"])))["c"]
    await send(f"{e('ok')} <b>Ovozingiz qabul qilindi!</b>\n№{number} ishtirokchida hozir {n} ta ovoz.")


@router.callback_query(F.data.startswith("nv:"))
async def nft_vote(cb: CallbackQuery):
    _, bid, tid = cb.data.split(":")
    bid, tid = int(bid), int(tid)
    b = await getb(bid)
    if not b or b["status"] != "active":
        await cb.answer("🏁 Battle tugagan.", show_alert=True)
        return
    if cb.from_user.id == tid:
        await cb.answer("O'zingizga ovoz bera olmaysiz.", show_alert=True)
        return
    if not await is_member(cb.bot, b["chat_id"], cb.from_user.id):
        await cb.answer("Avval kanalga a'zo bo'ling.", show_alert=True)
        return
    ok = await db.update("INSERT OR IGNORE INTO votes(battle_id,voter_id,target_id,created_at) VALUES(?,?,?,?)",
                         (bid, cb.from_user.id, tid, int(time.time())))
    if not ok:
        await cb.answer("Siz bu battleda allaqachon ovoz bergansiz.", show_alert=True)
        return
    n = (await db.fetchone("SELECT COUNT(*) c FROM votes WHERE battle_id=? AND target_id=?", (bid, tid)))["c"]
    try:
        await cb.message.edit_reply_markup(
            reply_markup=kb([btn("vote", f"Ovoz berish · {n}", callback_data=f"nv:{bid}:{tid}")]))
    except TelegramBadRequest:
        pass
    await cb.answer("✅ Ovoz qabul qilindi!")


# ------------------------------------------------------------- natijalar / tugatish
@router.callback_query(F.data.startswith("res:"))
async def res_alert(cb: CallbackQuery):
    b = await getb(int(cb.data[4:]))
    if not b:
        await cb.answer("Topilmadi.", show_alert=True)
        return
    rows = await db.fetchall(db.STANDINGS, (b["id"],))
    if b["kind"] == "random":
        text = f"👥 Ishtirokchilar: {len(rows)}"
    else:
        lines = [f"{i}. №{r['number']} {(r['name'] or '—')[:14]} — {r['score']}" for i, r in enumerate(rows[:5], 1)]
        text = "📊 TOP 5\n" + ("\n".join(lines) or "Hozircha ishtirokchi yo'q.")
    await cb.answer(text[:190], show_alert=True)


async def finish_battle(bot, bid: int):
    if not await db.update("UPDATE battles SET status='ended' WHERE id=? AND status='active'", (bid,)):
        return
    b = await getb(bid)
    cfg, kind = cfg_of(b), b["kind"]
    rows = await db.fetchall(db.STANDINGS, (bid,))
    if kind == "random":
        win = random.sample(list(rows), min(len(rows), int(cfg.get("winners", 1))))
        winners = [(i, r) for i, r in enumerate(win, 1)]
        body = "\n".join(f"{MEDALS[i - 1] if i <= 3 else str(i) + '.'} №{r['number']} {person(r)}"
                         for i, r in winners) or "Ishtirokchi bo'lmadi."
    else:
        top = int(cfg.get("topn", 10 if kind == "jang" else 3))
        winners = list(enumerate(rows[:top], 1))
        body = standings_text(rows, top)
    text = (f"🏁 <b>{KIND[kind][0]} yakunlandi!</b>\n\n{e('trophy')} <b>G'oliblar:</b>\n{body}\n\n"
            f"{e('people')} Ishtirokchilar: {len(rows)}")
    try:
        await bot.send_message(b["chat_id"], text, reply_to_message_id=b["message_id"])
    except Exception:
        try:
            await bot.send_message(b["chat_id"], text)
        except Exception:
            pass
    # Tugmalarni olib tashlash
    for mid in [b["message_id"]] + [r["entry_msg"] for r in rows if r["entry_msg"]]:
        try:
            await bot.edit_message_reply_markup(chat_id=b["chat_id"], message_id=mid, reply_markup=None)
        except Exception:
            pass
        await asyncio.sleep(0.04)
    try:
        await bot.send_message(b["owner_id"], f"{KIND[kind][0]} #{bid} natijalari:\n\n{text}")
    except Exception:
        pass
    for i, r in winners:
        try:
            await bot.send_message(r["user_id"], f"🎉 Tabriklaymiz! Siz «{esc(b['title'])}» da g'olib bo'ldingiz "
                                                 f"(№{r['number']}, {i}-o'rin).")
        except Exception:
            pass
        await asyncio.sleep(0.04)


@router.callback_query(F.data.startswith("fin:"))
async def fin_cb(cb: CallbackQuery):
    bid = int(cb.data[4:])
    b = await getb(bid)
    if not b:
        await cb.answer("Topilmadi.", show_alert=True)
        return
    if not await can_manage(b, cb.from_user.id):
        await cb.answer("⛔ Faqat battle egasi tugata oladi.", show_alert=True)
        return
    if b["status"] != "active":
        await cb.answer("Allaqachon tugagan.", show_alert=True)
        return
    await cb.answer("🏁 Tugatilmoqda...")
    await finish_battle(cb.bot, bid)
    if cb.message.chat.type == "private":
        await manage_view(cb, bid)


async def ticker(bot):
    """Vaqti tugagan battlelarni avtomatik yakunlaydi."""
    while True:
        try:
            rows = await db.fetchall("SELECT id FROM battles WHERE status='active' AND ends_at>0 AND ends_at<=?",
                                     (int(time.time()),))
            for r in rows:
                await finish_battle(bot, r["id"])
        except Exception as ex:
            print("ticker:", ex)
        await asyncio.sleep(20)


# -------------------------------------------------------------- ro'yxat / boshqarish
@router.callback_query(F.data.startswith("l:"))
async def my_list(cb: CallbackQuery):
    mode = cb.data[2:]
    q, args = "SELECT * FROM battles WHERE owner_id=?", [cb.from_user.id]
    if mode == "nft":
        q += " AND kind='nft'"
    elif mode == "ovoz":
        q += " AND kind IN ('ovoz','jang')"
    elif mode == "random":
        q += " AND kind='random'"
    elif mode == "fin":
        q += " AND status='active'"
    rows = await db.fetchall(q + " ORDER BY id DESC LIMIT 20", args)
    await cb.answer()
    if not rows:
        await show(cb, "Hozircha hech narsa yo'q.", kb([back_btn()]))
        return
    btns = []
    for b in rows:
        dot = "🟢" if b["status"] == "active" else "🔴"
        cbd = f"fin:{b['id']}" if mode == "fin" else f"bm:{b['id']}"
        btns.append([btn(KIND[b["kind"]][1], f"{dot} #{b['id']} {b['title'][:28]}", callback_data=cbd)])
    head = "🏁 Tugatmoqchi bo'lgan battleni tanlang:" if mode == "fin" else f"📁 Sizda {len(rows)} ta:"
    await show(cb, head, kb(*btns, [back_btn()]))


async def manage_view(ev, bid: int):
    b = await getb(bid)
    uid = ev.from_user.id
    if not b or not await can_manage(b, uid):
        await show(ev, f"{e('cancel')} Topilmadi yoki ruxsat yo'q.", kb([back_btn()]))
        return
    p, v = await counts(bid)
    st = "🟢 Faol" if b["status"] == "active" else "🔴 Tugagan"
    text = (f"{e(KIND[b['kind']][1])} <b>{KIND[b['kind']][0]}</b> #{bid}\n"
            f"{e('my_channel')} {esc(b['chat_title'])}\n"
            f"{e('people')} Ishtirokchilar: {p}\n🗳 Ovozlar: {v}\n"
            f"Holat: {st}\n{e('clock')} Tugash: {when(b['ends_at']) if b['ends_at'] else 'qo‘lda'}")
    rows = []
    if post_url(b):
        rows.append([btn("post_view", "Postni ko'rish", url=post_url(b))])
    rows.append([btn("results", "Natijalar", callback_data=f"br:{bid}")])
    if b["status"] == "active":
        rows.append([btn("finish", "Tugatish", callback_data=f"fin:{bid}", style="danger"),
                     btn("add_points", "Ball +/-", callback_data=f"pt:{bid}", style="primary")])
    rows.append([btn("trash", "O'chirish", callback_data=f"bd:{bid}")])
    rows.append([back_btn()])
    await show(ev, text, kb(*rows))


@router.callback_query(F.data.startswith("bm:"))
async def bm_cb(cb: CallbackQuery):
    await cb.answer()
    await manage_view(cb, int(cb.data[3:]))


@router.callback_query(F.data.startswith("br:"))
async def br_cb(cb: CallbackQuery):
    b = await getb(int(cb.data[3:]))
    if not b:
        await cb.answer("Topilmadi.", show_alert=True)
        return
    rows = await db.fetchall(db.STANDINGS, (b["id"],))
    body = (f"👥 Ishtirokchilar: {len(rows)}" if b["kind"] == "random" and not await can_manage(b, cb.from_user.id)
            else standings_text(rows, 20))
    await cb.answer()
    await show(cb, f"{e('results')} <b>{esc(b['title'])}</b> — natijalar\n\n{body}",
               kb([back_btn(f"bm:{b['id']}")]))


@router.callback_query(F.data.startswith("bd:"))
async def bd_cb(cb: CallbackQuery):
    b = await getb(int(cb.data[3:]))
    if not b or not await can_manage(b, cb.from_user.id):
        await cb.answer("⛔", show_alert=True)
        return
    await cb.answer()
    await show(cb, f"{e('trash')} #{b['id']} ni butunlay o'chiramizmi? Kanaldagi post ham o'chiriladi.",
               kb([btn("trash", "Ha, o'chirish", callback_data=f"bdy:{b['id']}", style="danger")],
                  [back_btn(f"bm:{b['id']}")]))


@router.callback_query(F.data.startswith("bdy:"))
async def bdy_cb(cb: CallbackQuery):
    b = await getb(int(cb.data[4:]))
    if not b or not await can_manage(b, cb.from_user.id):
        await cb.answer("⛔", show_alert=True)
        return
    rows = await db.fetchall("SELECT entry_msg FROM participants WHERE battle_id=?", (b["id"],))
    for mid in [b["message_id"]] + [r["entry_msg"] for r in rows if r["entry_msg"]]:
        try:
            await cb.bot.delete_message(b["chat_id"], mid)
        except Exception:
            pass
    for t in ("votes", "participants"):
        await db.execute(f"DELETE FROM {t} WHERE battle_id=?", (b["id"],))
    await db.execute("DELETE FROM battles WHERE id=?", (b["id"],))
    await cb.answer("🗑 O'chirildi")
    await show(cb, f"{e('ok')} O'chirildi.", kb([back_btn()]))


# ------------------------------------------------------------------- ball +/-
async def points_start(ev, state: FSMContext, bid: int):
    b = await getb(bid)
    if not b or not await can_manage(b, ev.from_user.id):
        await show(ev, f"{e('cancel')} Topilmadi yoki ruxsat yo'q.", kb([back_btn()]))
        return
    await state.set_state(Points.num)
    await state.update_data(bid=bid)
    await show(ev, f"{e('add_points')} <b>Ball qo'shish / ayirish</b> (#{bid})\n\n"
                   f"Ishtirokchi raqamini yuboring (masalan: 5).", cancel_kb())


@router.callback_query(F.data == "pt:pick")
async def pt_pick(cb: CallbackQuery):
    rows = await db.fetchall("SELECT * FROM battles WHERE owner_id=? AND status='active' AND kind!='random' "
                             "ORDER BY id DESC LIMIT 20", (cb.from_user.id,))
    await cb.answer()
    if not rows:
        await show(cb, "Ball qo'shish uchun faol battle yo'q.", kb([back_btn()]))
        return
    btns = [[btn(KIND[b["kind"]][1], f"#{b['id']} {b['title'][:30]}", callback_data=f"pt:{b['id']}")] for b in rows]
    await show(cb, f"{e('add_points')} Qaysi battleda ball o'zgartiramiz?", kb(*btns, [back_btn()]))


@router.callback_query(F.data.regexp(r"^pt:\d+$"))
async def pt_cb(cb: CallbackQuery, state: FSMContext):
    await cb.answer()
    await points_start(cb, state, int(cb.data[3:]))


@router.message(Points.num, F.text)
async def pt_num(m: Message, state: FSMContext):
    bid = (await state.get_data())["bid"]
    if not m.text.strip().isdigit():
        await m.answer("Raqam yuboring.", reply_markup=cancel_kb())
        return
    p = await db.fetchone("SELECT * FROM participants WHERE battle_id=? AND number=?", (bid, int(m.text)))
    if not p:
        await m.answer(f"{e('cancel')} Bunday raqamli ishtirokchi yo'q.", reply_markup=cancel_kb())
        return
    await state.update_data(num=int(m.text))
    await state.set_state(Points.amount)
    await m.answer(f"№{p['number']} uchun ball miqdorini yuboring:\n<code>+5</code> — qo'shish, <code>-3</code> — ayirish.",
                   reply_markup=cancel_kb())


@router.message(Points.amount, F.text)
async def pt_amount(m: Message, state: FSMContext):
    d = await state.get_data()
    t = m.text.strip()
    if not re.fullmatch(r"[+-]?\d{1,6}", t):
        await m.answer("Masalan: +5 yoki -3", reply_markup=cancel_kb())
        return
    await db.execute("UPDATE participants SET bonus=bonus+? WHERE battle_id=? AND number=?",
                     (int(t), d["bid"], d["num"]))
    rows = await db.fetchall(db.STANDINGS, (d["bid"],))
    r = next((x for x in rows if x["number"] == d["num"]), None)
    await state.clear()
    await m.answer(f"{e('ok')} Bajarildi. №{d['num']} hozirgi ball: <b>{r['score'] if r else '?'}</b>",
                   reply_markup=kb([back_btn("m:home", "Bosh menyu")]))


# ---------------------------------------------------------------- tekshirish
@router.callback_query(F.data.startswith("k:"))
async def check_start(cb: CallbackQuery, state: FSMContext):
    await state.set_state(Check.wait)
    await cb.answer()
    await show(cb, "🔎 Battle kanal postini menga forward qiling (yoki battle raqamini yuboring).", cancel_kb())


@router.message(Check.wait)
async def check_input(m: Message, state: FSMContext):
    b = None
    fo = getattr(m, "forward_origin", None)
    if fo is not None and getattr(fo, "chat", None) is not None and hasattr(fo, "message_id"):
        b = await db.fetchone("SELECT * FROM battles WHERE chat_id=? AND message_id=?", (fo.chat.id, fo.message_id))
        if not b:
            r = await db.fetchone("SELECT battle_id FROM participants WHERE entry_msg=?", (fo.message_id,))
            b = await getb(r["battle_id"]) if r else None
    elif (m.text or "").strip().isdigit():
        b = await getb(int(m.text))
    if not b:
        await m.answer(f"{e('cancel')} Topilmadi. Boshqa post yuboring yoki /cancel.", reply_markup=cancel_kb())
        return
    if not await can_manage(b, m.from_user.id):
        await m.answer(f"{e('lock')} Bu battle sizniki emas.", reply_markup=cancel_kb())
        return
    await state.clear()
    await manage_view(m, b["id"])


# ----------------------------------------------------------- Mening kanalim
async def channels_list(ev):
    chans = await db.fetchall("SELECT * FROM channels WHERE owner_id=?", (ev.from_user.id,))
    if not chans:
        text = f"{e('my_channel')} <b>Mening kanalim</b>\n\nHozircha kanal qo'shilmagan."
    else:
        lst = "\n".join(f"{i}. {esc(c['title'])}" for i, c in enumerate(chans, 1))
        text = f"{e('my_channel')} <b>Mening kanalim</b>\n\nTanlangan kanallaringiz:\n{lst}"
    rows = [[btn("my_channel", (c["title"] or "kanal")[:30], callback_data="noop"),
             btn("trash", "O'chirish", callback_data=f"chd:{c['id']}")] for c in chans]
    rows.append([btn("plus", "Kanal qo'shish", callback_data="ch:add")])
    rows.append([back_btn("m:home", "Bosh menyu")])
    await show(ev, text, kb(*rows))


@router.callback_query(F.data == "ch:list")
async def ch_list(cb: CallbackQuery):
    await cb.answer()
    await channels_list(cb)


@router.callback_query(F.data == "ch:add")
async def ch_add(cb: CallbackQuery, state: FSMContext):
    await state.set_state(Create.chan)
    await state.update_data(then="list")
    await cb.answer()
    await show(cb, f"{e('my_channel')} Kanal username'ini yuboring (masalan: @kanal_nomi) yoki o'sha kanaldan "
                   f"postni forward qiling.\n\nKanal qo'shish uchun siz ham, bot ham admin bo'lishingiz kerak.",
               cancel_kb())


@router.callback_query(F.data.startswith("chd:"))
async def ch_del(cb: CallbackQuery):
    await db.execute("DELETE FROM channels WHERE id=? AND owner_id=?", (int(cb.data[4:]), cb.from_user.id))
    await cb.answer("🗑 O'chirildi")
    await channels_list(cb)
