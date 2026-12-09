import asyncio
import re
import time

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message, WebAppInfo

import db
import emojis
import services
from config import BASE_URL, SUPER_ADMINS
from emojis import btn, e
from h_battle import KIND
from h_user import WELCOME_DEFAULT
from ui import back_btn, check_channel_admin, esc, kb, resolve_chat, show, when

router = Router()
PAGE = 8
_tasks: set = set()


class AdmAdd(StatesGroup):
    id = State()


class Bc(StatesGroup):
    msg = State()


class EmoSet(StatesGroup):
    pid = State()
    dflt = State()


class EmoNew(StatesGroup):
    key = State()
    emoji = State()


class UserFind(StatesGroup):
    q = State()


class FcAdd(StatesGroup):
    chat = State()


class SetWelcome(StatesGroup):
    text = State()


def acancel():
    return kb([btn("cancel", "Bekor qilish", callback_data="adm:home")])


def abtn(text="Admin panel"):
    return back_btn("adm:home", text)


async def deny(ev) -> bool:
    """Admin bo'lmasa True qaytaradi (va rad javobini beradi)."""
    if await db.is_admin(ev.from_user.id):
        return False
    if isinstance(ev, CallbackQuery):
        await ev.answer("⛔ Ruxsat yo'q", show_alert=True)
    return True


# ------------------------------------------------------------------- bosh menyu
async def admin_home(ev):
    rows = [
        [btn("stats", "Statistika", callback_data="adm:stats"),
         btn("broadcast", "Xabar yuborish", callback_data="adm:bc")],
        [btn("crown", "Adminlar", callback_data="adm:admins"),
         btn("emoji", "Premium emojilar", callback_data="adm:emo:0")],
        [btn("finish", "Battlelar", callback_data="adm:bat"),
         btn("user", "Foydalanuvchilar", callback_data="adm:ul:0")],
        [btn("pin", "Majburiy obuna", callback_data="adm:fc"),
         btn("settings", "Sozlamalar", callback_data="adm:set")],
    ]
    if BASE_URL.startswith("https://"):
        rows.append([btn("stats", "Web App (to'liq panel)", web_app=WebAppInfo(url=f"{BASE_URL}/admin-app"),
                         style="primary")])
    rows.append([back_btn("m:home", "Bosh menyu")])
    await show(ev, f"{e('admin')} <b>Admin panel</b>\n\nKerakli bo'limni tanlang:", kb(*rows))


@router.message(Command("admin"))
async def admin_cmd(m: Message, state: FSMContext):
    if await deny(m):
        return
    await state.clear()
    await admin_home(m)


@router.callback_query(F.data == "adm:home")
async def adm_home(cb: CallbackQuery, state: FSMContext):
    if await deny(cb):
        return
    await state.clear()
    await cb.answer()
    await admin_home(cb)


# ------------------------------------------------------------------ statistika
@router.callback_query(F.data == "adm:stats")
async def adm_stats(cb: CallbackQuery):
    if await deny(cb):
        return
    st = await services.collect_stats()
    kinds = "\n".join(f"{e(KIND[k][1])} {v['name']}: <b>{v['total']}</b> (faol: {v['active']})"
                      for k, v in st["kinds"].items())
    days = "\n".join(f"{d['day']}  {'█' * min(d['count'], 20) or '·'} {d['count']}" for d in st["daily"])
    await cb.answer()
    await show(cb, f"{e('stats')} <b>Statistika</b>\n\n"
                   f"{e('people')} Foydalanuvchilar: <b>{st['users']}</b>\n"
                   f"   bugun: +{st['today']} · 7 kunda: +{st['week']}\n"
                   f"{e('ban')} Bloklangan: {st['banned']}\n{e('crown')} Adminlar: {st['admins']}\n"
                   f"{e('my_channel')} Foydalanuvchi kanallari: {st['owner_channels']}\n"
                   f"{e('pin')} Majburiy kanallar: {st['force_sub']} · zayafka: {st['force_request']} "
                   f"(kutayotgan so'rov: {st['pending_requests']})\n\n{kinds}\n\n"
                   f"👥 Ishtirokchilar: {st['participants']}\n🗳 Ovozlar: {st['votes']}\n\n"
                   f"<b>Oxirgi 7 kun (yangi foydalanuvchilar)</b>\n<code>{days}</code>", kb([abtn()]))


# ---------------------------------------------------------------------- adminlar
async def admins_view(ev):
    rows = await db.fetchall("SELECT a.id, u.name FROM admins a LEFT JOIN users u ON u.id=a.id")
    lines = [f"{e('crown')} <code>{i}</code> — super admin" for i in sorted(SUPER_ADMINS)]
    lines += [f"{e('user')} <code>{r['id']}</code> — {esc(r['name'] or '—')}" for r in rows]
    btns = [[btn("minus", f"{r['id']} ni olib tashlash", callback_data=f"adm:adel:{r['id']}", style="danger")]
            for r in rows if r["id"] not in SUPER_ADMINS]
    btns.append([btn("plus", "Admin qo'shish", callback_data="adm:aadd", style="success")])
    btns.append([abtn()])
    await show(ev, f"{e('crown')} <b>Adminlar</b>\n\n" + "\n".join(lines), kb(*btns))


@router.callback_query(F.data == "adm:admins")
async def adm_admins(cb: CallbackQuery, state: FSMContext):
    if await deny(cb):
        return
    await state.clear()
    await cb.answer()
    await admins_view(cb)


@router.callback_query(F.data == "adm:aadd")
async def adm_aadd(cb: CallbackQuery, state: FSMContext):
    if await deny(cb):
        return
    await state.set_state(AdmAdd.id)
    await cb.answer()
    await show(cb, "Yangi adminning <b>Telegram ID</b> raqamini yuboring, @username yozing yoki uning "
                   "xabarini forward qiling.\n(Foydalanuvchi botga kamida bir marta /start bosgan bo'lishi kerak.)",
               kb([btn("cancel", "Bekor qilish", callback_data="adm:admins")]))


@router.message(AdmAdd.id)
async def adm_aadd_in(m: Message, state: FSMContext):
    if await deny(m):
        return
    uid = None
    fo = getattr(m, "forward_origin", None)
    if fo is not None and getattr(fo, "sender_user", None) is not None:
        uid = fo.sender_user.id
    t = (m.text or "").strip()
    if uid is None and t.lstrip("-").isdigit():
        uid = int(t)
    if uid is None and t.startswith("@"):
        r = await db.fetchone("SELECT id FROM users WHERE lower(username)=?", (t[1:].lower(),))
        uid = r["id"] if r else None
    if uid is None:
        await m.answer(f"{e('cancel')} Foydalanuvchi topilmadi. ID yuboring.", reply_markup=acancel())
        return
    await db.execute("INSERT OR IGNORE INTO admins(id,added_by,added_at) VALUES(?,?,?)",
                     (uid, m.from_user.id, int(time.time())))
    await state.clear()
    try:
        await m.bot.send_message(uid, f"{e('crown')} Siz botda admin qilindingiz! /admin")
    except Exception:
        pass
    await m.answer(f"{e('ok')} <code>{uid}</code> admin qilindi.", reply_markup=kb([back_btn("adm:admins")]))


@router.callback_query(F.data.startswith("adm:adel:"))
async def adm_adel(cb: CallbackQuery):
    if await deny(cb):
        return
    uid = int(cb.data.split(":")[2])
    if uid in SUPER_ADMINS:
        await cb.answer("Super adminni o'chirib bo'lmaydi.", show_alert=True)
        return
    await db.execute("DELETE FROM admins WHERE id=?", (uid,))
    await cb.answer("➖ Olib tashlandi")
    await admins_view(cb)


# ------------------------------------------------------------ premium emojilar
def parse_pid(m: Message):
    """Premium emoji ID sini xabardan oladi: emoji o'zi, yoki 'premium emoji:123', yoki shunchaki raqam."""
    for ent in (m.entities or []):
        if ent.type == "custom_emoji":
            return ent.custom_emoji_id
    mm = re.search(r"\d{5,}", m.text or "")
    return mm.group(0) if mm else None


@router.callback_query(F.data.regexp(r"^adm:emo:\d+$"))
async def emo_list(cb: CallbackQuery, state: FSMContext):
    if await deny(cb):
        return
    await state.clear()
    await cb.answer()
    await emo_page(cb, int(cb.data.split(":")[2]))


async def emo_page(ev, page: int):
    total = (await db.fetchone("SELECT COUNT(*) c FROM emojis"))["c"]
    rows = await db.fetchall("SELECT * FROM emojis ORDER BY custom, key LIMIT ? OFFSET ?", (PAGE, page * PAGE))
    lines = []
    for r in rows:
        pid = f"<code>{r['premium_id']}</code>" if r["premium_id"] else "—"
        lines.append(f"{r['default_emoji']} <code>{r['key']}</code> ({esc(r['label'])})\n    premium emoji: {pid}")
    btns = []
    for r in rows:
        mark = "✅ " if r["premium_id"] else ""
        btns.append([btn(r["key"], f"{mark}{r['label']}"[:40], callback_data=f"adm:es:{r['key']}")])
    nav = []
    if page > 0:
        nav.append(btn("back", "Oldingi", callback_data=f"adm:emo:{page - 1}"))
    if (page + 1) * PAGE < total:
        nav.append(btn(None, "Keyingi ➡️", callback_data=f"adm:emo:{page + 1}"))
    if nav:
        btns.append(nav)
    btns.append([btn("plus", "Yangi emoji slot qo'shish", callback_data="adm:enew", style="success")])
    btns.append([abtn()])
    await show(ev, f"{e('emoji')} <b>Premium emojilar</b> ({page * PAGE + 1}–{page * PAGE + len(rows)} / {total})\n\n"
                   f"Slotni tanlab, unga <b>premium emoji ID</b> qo'shing. ID bo'lmasa — oddiy emoji ko'rinadi. "
                   f"✅ — premium biriktirilgan.\n\n" + "\n".join(lines), kb(*btns))


async def emo_detail(ev, key: str):
    r = await db.fetchone("SELECT * FROM emojis WHERE key=?", (key,))
    if not r:
        await show(ev, "Slot topilmadi.", kb([back_btn("adm:emo:0")]))
        return
    pid = r["premium_id"]
    pid_line = (f"premium emoji: <code>{pid}</code>" if pid
                else "premium emoji: yo'q (oddiy emoji ko'rinadi)")
    text = (f"{e(key)} <b>{esc(r['label'])}</b>  (<code>{key}</code>)\n\n"
            f"oddiy emoji: {r['default_emoji']}\n{pid_line}\n\n"
            f"Matnlarda ishlatish: <code>{{e:{key}}}</code>")
    rows = [[btn("plus", "Premium ID qo'shish", callback_data=f"adm:ep:{key}", style="success")]]
    if pid:
        rows.append([btn("minus", "Premium ID ni o'chirish", callback_data=f"adm:ed:{key}", style="danger")])
    rows.append([btn("edit", "Oddiy emojini o'zgartirish", callback_data=f"adm:ec:{key}")])
    if r["custom"]:
        rows.append([btn("trash", "Slotni o'chirish", callback_data=f"adm:ex:{key}")])
    rows.append([back_btn("adm:emo:0")])
    await show(ev, text, kb(*rows))


@router.callback_query(F.data.startswith("adm:es:"))
async def emo_show(cb: CallbackQuery, state: FSMContext):
    if await deny(cb):
        return
    await state.clear()
    await cb.answer()
    await emo_detail(cb, cb.data[7:])


@router.callback_query(F.data.startswith("adm:ep:"))
async def emo_pid_ask(cb: CallbackQuery, state: FSMContext):
    if await deny(cb):
        return
    key = cb.data[7:]
    await state.set_state(EmoSet.pid)
    await state.update_data(key=key)
    await cb.answer()
    await show(cb, f"➕ <b>{key}</b> uchun premium emojini yuboring:\n\n"
                   f"• premium emojining o'zini yuboring (ID avtomatik olinadi), yoki\n"
                   f"• ID raqamini yozing, masalan: <code>123456789</code> yoki <code>premium emoji:123456789</code>",
               kb([btn("cancel", "Bekor qilish", callback_data=f"adm:es:{key}")]))


@router.message(EmoSet.pid)
async def emo_pid_in(m: Message, state: FSMContext):
    if await deny(m):
        return
    key = (await state.get_data())["key"]
    pid = parse_pid(m)
    if not pid:
        await m.answer(f"{e('cancel')} ID topilmadi. Premium emoji yoki raqam yuboring.")
        return
    await db.execute("UPDATE emojis SET premium_id=? WHERE key=?", (pid, key))
    await emojis.load()
    await state.clear()
    await m.answer(f"{e('ok')} Premium emoji qo'shildi: <code>{pid}</code>")
    await emo_detail(m, key)


@router.callback_query(F.data.startswith("adm:ed:"))
async def emo_pid_del(cb: CallbackQuery):
    if await deny(cb):
        return
    key = cb.data[7:]
    await db.execute("UPDATE emojis SET premium_id=NULL WHERE key=?", (key,))
    await emojis.load()
    await cb.answer("➖ Premium ID o'chirildi — endi oddiy emoji ko'rinadi")
    await emo_detail(cb, key)


@router.callback_query(F.data.startswith("adm:ec:"))
async def emo_dflt_ask(cb: CallbackQuery, state: FSMContext):
    if await deny(cb):
        return
    key = cb.data[7:]
    await state.set_state(EmoSet.dflt)
    await state.update_data(key=key)
    await cb.answer()
    await show(cb, f"✏️ <b>{key}</b> uchun yangi oddiy emojini yuboring:",
               kb([btn("cancel", "Bekor qilish", callback_data=f"adm:es:{key}")]))


@router.message(EmoSet.dflt, F.text)
async def emo_dflt_in(m: Message, state: FSMContext):
    if await deny(m):
        return
    key = (await state.get_data())["key"]
    val = m.text.strip()
    for ent in (m.entities or []):
        if ent.type == "custom_emoji":
            val = ent.extract_from(m.text)
            break
    if not val or len(val) > 10:
        await m.answer(f"{e('cancel')} Bitta emoji yuboring.")
        return
    await db.execute("UPDATE emojis SET default_emoji=? WHERE key=?", (val, key))
    await emojis.load()
    await state.clear()
    await emo_detail(m, key)


@router.callback_query(F.data.startswith("adm:ex:"))
async def emo_slot_del(cb: CallbackQuery):
    if await deny(cb):
        return
    await db.execute("DELETE FROM emojis WHERE key=? AND custom=1", (cb.data[7:],))
    await emojis.load()
    await cb.answer("🗑 Slot o'chirildi")
    await emo_page(cb, 0)


@router.callback_query(F.data == "adm:enew")
async def emo_new(cb: CallbackQuery, state: FSMContext):
    if await deny(cb):
        return
    await state.set_state(EmoNew.key)
    await cb.answer()
    await show(cb, "➕ Yangi emoji slot nomini yozing (lotin harf, raqam, _; masalan: <code>gift2</code>).\n"
                   "Keyin uni matnlarda <code>{e:gift2}</code> deb ishlatasiz.",
               kb([btn("cancel", "Bekor qilish", callback_data="adm:emo:0")]))


@router.message(EmoNew.key, F.text)
async def emo_new_key(m: Message, state: FSMContext):
    if await deny(m):
        return
    key = m.text.strip().lower()
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,19}", key):
        await m.answer(f"{e('cancel')} Faqat lotin harf, raqam va _ (2–20 belgi).")
        return
    if await db.fetchone("SELECT 1 FROM emojis WHERE key=?", (key,)):
        await m.answer(f"{e('cancel')} Bu nom band.")
        return
    await state.update_data(key=key)
    await state.set_state(EmoNew.emoji)
    await m.answer("Endi emojini yuboring: <b>premium emoji</b> yuborsangiz ID avtomatik olinadi, "
                   "oddiy emoji yuborsangiz ID siz saqlanadi (ID ni keyin qo'shishingiz mumkin).")


@router.message(EmoNew.emoji, F.text)
async def emo_new_emoji(m: Message, state: FSMContext):
    if await deny(m):
        return
    key = (await state.get_data())["key"]
    dflt, pid = m.text.strip()[:10], None
    for ent in (m.entities or []):
        if ent.type == "custom_emoji":
            pid, dflt = ent.custom_emoji_id, ent.extract_from(m.text)
            break
    await db.execute("INSERT INTO emojis(key,label,default_emoji,premium_id,custom) VALUES(?,?,?,?,1)",
                     (key, key, dflt, pid))
    await emojis.load()
    await state.clear()
    await m.answer(f"{e('ok')} Slot qo'shildi.")
    await emo_detail(m, key)


# ------------------------------------------------------------ xabar yuborish
@router.callback_query(F.data == "adm:bc")
async def bc_ask(cb: CallbackQuery, state: FSMContext):
    if await deny(cb):
        return
    await state.set_state(Bc.msg)
    await cb.answer()
    await show(cb, f"{e('broadcast')} Hamma foydalanuvchilarga yuboriladigan xabarni yuboring "
                   f"(matn, rasm, video — nima bo'lsa).", acancel())


@router.message(Bc.msg)
async def bc_msg(m: Message, state: FSMContext):
    if await deny(m):
        return
    n = (await db.fetchone("SELECT COUNT(*) c FROM users WHERE banned=0"))["c"]
    await state.update_data(src_chat=m.chat.id, src_id=m.message_id)
    await m.answer(f"☝️ Shu xabar <b>{n}</b> ta foydalanuvchiga yuboriladi.",
                   reply_markup=kb([btn("ok", "Yuborish", callback_data="adm:bcgo", style="success")],
                                   [btn("cancel", "Bekor qilish", callback_data="adm:home")]))


@router.callback_query(F.data == "adm:bcgo")
async def bc_go(cb: CallbackQuery, state: FSMContext):
    if await deny(cb):
        return
    d = await state.get_data()
    await state.clear()
    if "src_id" not in d:
        await cb.answer("Xabar topilmadi.", show_alert=True)
        return
    await cb.answer("Yuborish boshlandi")
    await show(cb, f"{e('broadcast')} Yuborish boshlandi. Tugagach xabar beraman.", kb([abtn()]))
    t = asyncio.create_task(run_broadcast(cb.bot, cb.from_user.id, d["src_chat"], d["src_id"]))
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)


async def run_broadcast(bot, admin_id, src_chat, src_id):
    ids = [r["id"] for r in await db.fetchall("SELECT id FROM users WHERE banned=0")]
    ok = fail = 0
    for uid in ids:
        for _ in range(2):
            try:
                await bot.copy_message(uid, src_chat, src_id)
                ok += 1
                break
            except TelegramRetryAfter as ex:
                await asyncio.sleep(ex.retry_after + 1)
            except Exception:
                fail += 1
                break
        await asyncio.sleep(0.04)
    try:
        await bot.send_message(admin_id, f"{e('broadcast')} Yuborish tugadi: ✅ {ok}  ❌ {fail}")
    except Exception:
        pass


# ---------------------------------------------------------------- battlelar
@router.callback_query(F.data == "adm:bat")
async def adm_bat(cb: CallbackQuery):
    if await deny(cb):
        return
    rows = await db.fetchall("SELECT * FROM battles ORDER BY id DESC LIMIT 15")
    await cb.answer()
    if not rows:
        await show(cb, "Hozircha battle yo'q.", kb([abtn()]))
        return
    btns = [[btn(KIND[b["kind"]][1], f"{'🟢' if b['status'] == 'active' else '🔴'} #{b['id']} {b['title'][:26]}",
                 callback_data=f"bm:{b['id']}")] for b in rows]
    await show(cb, f"{e('finish')} <b>Oxirgi 15 ta battle / konkurs</b>\nBoshqarish uchun tanlang "
                   f"(tugatish, ball +/-, o'chirish):", kb(*btns, [abtn()]))


# ------------------------------------------------------------ foydalanuvchilar
USERS_PER = 8


async def users_page(ev, page: int = 0):
    data = await services.list_users(page, "", USERS_PER)
    total = data["total"]
    btns = [[btn("user", f"{(u['name'] or '—')[:20]} · {u['id']}{' 🚫' if u['banned'] else ''}",
                 callback_data=f"adm:uc:{u['id']}")] for u in data["items"]]
    nav = []
    if page > 0:
        nav.append(btn("back", "Oldingi", callback_data=f"adm:ul:{page - 1}"))
    if (page + 1) * USERS_PER < total:
        nav.append(btn(None, "Keyingi ➡️", callback_data=f"adm:ul:{page + 1}"))
    if nav:
        btns.append(nav)
    btns.append([btn("stats", "Qidirish (ID yoki @username)", callback_data="adm:usr")])
    btns.append([abtn()])
    start = page * USERS_PER + 1 if total else 0
    await show(ev, f"{e('user')} <b>Foydalanuvchilar</b> ({start}–{page * USERS_PER + len(data['items'])} / {total})\n"
                   f"Yangilari birinchi. Batafsil ko'rish uchun tanlang.", kb(*btns))


@router.callback_query(F.data.regexp(r"^adm:ul:\d+$"))
async def usr_list(cb: CallbackQuery, state: FSMContext):
    if await deny(cb):
        return
    await state.clear()
    await cb.answer()
    await users_page(cb, int(cb.data.split(":")[2]))


@router.callback_query(F.data == "adm:usr")
async def usr_ask(cb: CallbackQuery, state: FSMContext):
    if await deny(cb):
        return
    await state.set_state(UserFind.q)
    await cb.answer()
    await show(cb, f"{e('user')} Foydalanuvchi ID raqami yoki @username'ini yuboring:",
               kb([btn("cancel", "Bekor qilish", callback_data="adm:ul:0")]))


async def user_card(ev, uid):
    u = await db.fetchone("SELECT * FROM users WHERE id=?", (uid,))
    if not u:
        await show(ev, f"{e('cancel')} Topilmadi.", kb([back_btn("adm:ul:0")]))
        return
    nb = (await db.fetchone("SELECT COUNT(*) AS c FROM battles WHERE owner_id=?", (uid,)))["c"]
    text = (f"{e('user')} <b>{esc(u['name'])}</b>\nID: <code>{uid}</code>\n"
            f"Username: {'@' + esc(u['username']) if u['username'] else '—'}\n"
            f"Qo'shilgan: {when(u['joined_at'])}\nReferallar: {u['ref_count']}\nBattlelari: {nb}\n"
            f"Holat: {'🚫 bloklangan' if u['banned'] else '✅ faol'}")
    act = (btn("ok", "Blokdan chiqarish", callback_data=f"adm:uu:{uid}", style="success") if u["banned"]
           else btn("ban", "Bloklash", callback_data=f"adm:ub:{uid}", style="danger"))
    await show(ev, text, kb([act], [back_btn("adm:ul:0")]))


@router.callback_query(F.data.regexp(r"^adm:uc:\d+$"))
async def usr_card_cb(cb: CallbackQuery):
    if await deny(cb):
        return
    await cb.answer()
    await user_card(cb, int(cb.data.split(":")[2]))


@router.message(UserFind.q, F.text)
async def usr_find(m: Message, state: FSMContext):
    if await deny(m):
        return
    data = await services.list_users(0, m.text, 1)
    await state.clear()
    if not data["items"]:
        await m.answer(f"{e('cancel')} Foydalanuvchi topilmadi.", reply_markup=kb([back_btn("adm:ul:0")]))
        return
    await user_card(m, data["items"][0]["id"])


@router.callback_query(F.data.regexp(r"^adm:u[bu]:\d+$"))
async def usr_ban(cb: CallbackQuery):
    if await deny(cb):
        return
    _, act, uid = cb.data.split(":")
    uid = int(uid)
    if act == "ub" and await db.is_admin(uid):
        await cb.answer("Adminni bloklab bo'lmaydi.", show_alert=True)
        return
    await db.execute("UPDATE users SET banned=? WHERE id=?", (1 if act == "ub" else 0, uid))
    await cb.answer("Bajarildi")
    await user_card(cb, uid)


# ----------------------------------------------- majburiy obuna + zayafka kanallar
async def fc_view(ev):
    rows = await services.force_channels_info()
    btns = []
    for r in rows:
        icon = "📨" if r["kind"] == "request" else "📌"
        extra = f" ({r['pending']})" if r["kind"] == "request" and r["pending"] else ""
        btns.append([btn(None, f"{icon} {(r['title'] or '')[:30]}{extra}", callback_data=f"adm:fcm:{r['chat_id']}")])
    btns.append([btn("plus", "Majburiy kanal", callback_data="adm:fca:sub", style="success"),
                 btn("plus", "Zayafka kanal", callback_data="adm:fca:request", style="success")])
    btns.append([abtn()])
    await show(ev, f"{e('pin')} <b>Majburiy obuna kanallari</b>\n\n"
                   f"📌 <b>Majburiy kanal</b> — foydalanuvchi a'zo bo'lishi shart.\n"
                   f"📨 <b>Zayafka kanal</b> — a'zolikka so'rov yuborsa ham o'tadi (qavsda: kutayotgan so'rovlar).\n\n"
                   + ("Kanallar:" if rows else "Hozircha kanal yo'q."), kb(*btns))


async def fc_detail(ev, chat_id: int):
    r = next((x for x in await services.force_channels_info() if x["chat_id"] == chat_id), None)
    if not r:
        await show(ev, "Topilmadi.", kb([back_btn("adm:fc")]))
        return
    req = r["kind"] == "request"
    lines = [f"{'📨 Zayafka kanal' if req else '📌 Majburiy kanal'}: <b>{esc(r['title'])}</b>",
             f"Manzil: {'@' + esc(r['username']) if r['username'] else 'private'}"]
    if r["invite_link"]:
        lines.append(f"Havola: {esc(r['invite_link'])}")
    rows = []
    if req:
        lines.append(f"So'rovlar: jami {r['total_requests']}, kutayotgan <b>{r['pending']}</b>")
        lines.append(f"Avto-qabul: {'✅ yoqilgan' if r['auto_approve'] else '❌ o‘chiq'}")
        rows.append([btn("ok", f"Avto-qabul: {'o‘chirish' if r['auto_approve'] else 'yoqish'}",
                         callback_data=f"adm:fct:{chat_id}")])
        if r["pending"]:
            rows.append([btn("ok", f"Hammasini qabul qilish ({r['pending']})", callback_data=f"adm:fcap:{chat_id}",
                             style="success")])
    rows.append([btn("trash", "Olib tashlash", callback_data=f"adm:fcd:{chat_id}", style="danger")])
    rows.append([back_btn("adm:fc")])
    await show(ev, "\n".join(lines), kb(*rows))


@router.callback_query(F.data == "adm:fc")
async def fc_list(cb: CallbackQuery, state: FSMContext):
    if await deny(cb):
        return
    await state.clear()
    await cb.answer()
    await fc_view(cb)


@router.callback_query(F.data.regexp(r"^adm:fcm:-?\d+$"))
async def fc_open(cb: CallbackQuery):
    if await deny(cb):
        return
    await cb.answer()
    await fc_detail(cb, int(cb.data.split(":")[2]))


@router.callback_query(F.data.regexp(r"^adm:fct:-?\d+$"))
async def fc_toggle(cb: CallbackQuery):
    if await deny(cb):
        return
    cid = int(cb.data.split(":")[2])
    await db.execute("UPDATE force_channels SET auto_approve=1-COALESCE(auto_approve,0) WHERE chat_id=?", (cid,))
    await cb.answer("Bajarildi")
    await fc_detail(cb, cid)


async def _approve_bg(bot, admin_id, cid):
    ok, fail = await services.approve_all(bot, cid)
    try:
        await bot.send_message(admin_id, f"{e('ok')} Zayafkalar qabul qilindi: ✅ {ok}  ❌ {fail}")
    except Exception:
        pass


@router.callback_query(F.data.regexp(r"^adm:fcap:-?\d+$"))
async def fc_approve(cb: CallbackQuery):
    if await deny(cb):
        return
    cid = int(cb.data.split(":")[2])
    t = asyncio.create_task(_approve_bg(cb.bot, cb.from_user.id, cid))
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)
    await cb.answer("Qabul qilish boshlandi. Tugagach xabar beraman.", show_alert=True)


@router.callback_query(F.data.regexp(r"^adm:fcd:-?\d+$"))
async def fc_del(cb: CallbackQuery):
    if await deny(cb):
        return
    await services.remove_force_channel(int(cb.data.split(":")[2]))
    await cb.answer("➖ Olib tashlandi")
    await fc_view(cb)


@router.callback_query(F.data.regexp(r"^adm:fca:(sub|request)$"))
async def fc_add_ask(cb: CallbackQuery, state: FSMContext):
    if await deny(cb):
        return
    kind = cb.data.split(":")[2]
    await state.set_state(FcAdd.chat)
    await state.update_data(kind=kind)
    await cb.answer()
    extra = ("\nBotga «Foydalanuvchilarni taklif qilish» huquqi kerak. Kanalda «Yangi a'zolarni tasdiqlash» "
             "yoqilgan bo'lsa so'rovlar yig'iladi." if kind == "request" else "")
    await show(cb, f"Kanal @username'ini yuboring, -100... ID yuboring yoki kanaldan postni forward qiling.\n"
                   f"Bot o'sha kanalda admin bo'lishi shart.{extra}",
               kb([btn("cancel", "Bekor qilish", callback_data="adm:fc")]))


@router.message(FcAdd.chat)
async def fc_add_in(m: Message, state: FSMContext):
    if await deny(m):
        return
    kind = (await state.get_data()).get("kind", "sub")
    try:
        chat = await resolve_chat(m.bot, m)
    except TelegramBadRequest:
        chat = None
    if chat is None:
        await m.answer(f"{e('cancel')} Kanal topilmadi.")
        return
    ok, msg = await services.add_force_channel(m.bot, chat, kind)
    if not ok:
        await m.answer(f"{e('cancel')} {esc(msg)}")
        return
    await state.clear()
    await m.answer(f"{e('ok')} Qo'shildi: <b>{esc(msg)}</b>")
    await fc_view(m)


# --------------------------------------------------------------- sozlamalar
async def settings_view(ev):
    prem = emojis.premium_enabled()
    maint = (await db.get_setting("maint", "0")) == "1"
    prem_kw = {"style": "success" if prem else "danger"}
    maint_kw = {"style": "danger"} if maint else {}
    rows = [
        [btn("edit", "Start matnini o'zgartirish", callback_data="adm:wel")],
        [btn("back", "Start matnini tiklash", callback_data="adm:welreset")],
        [btn("emoji", f"Premium emoji: {'YOQILGAN' if prem else 'O‘CHIRILGAN'}", callback_data="adm:tprem", **prem_kw)],
        [btn("lock", f"Texnik rejim: {'YOQILGAN' if maint else 'o‘chiq'}", callback_data="adm:tmaint", **maint_kw)],
        [abtn()],
    ]
    await show(ev, f"{e('settings')} <b>Sozlamalar</b>\n\n"
                   f"• Premium emoji o'chirilsa, hamma joyda oddiy emoji ko'rinadi.\n"
                   f"• Texnik rejimda botdan faqat adminlar foydalana oladi.", kb(*rows))


@router.callback_query(F.data == "adm:set")
async def adm_set(cb: CallbackQuery, state: FSMContext):
    if await deny(cb):
        return
    await state.clear()
    await cb.answer()
    await settings_view(cb)


@router.callback_query(F.data == "adm:tprem")
async def adm_tprem(cb: CallbackQuery):
    if await deny(cb):
        return
    await db.set_setting("premium_on", "0" if emojis.premium_enabled() else "1")
    await emojis.load()
    await cb.answer("Bajarildi")
    await settings_view(cb)


@router.callback_query(F.data == "adm:tmaint")
async def adm_tmaint(cb: CallbackQuery):
    if await deny(cb):
        return
    cur = (await db.get_setting("maint", "0")) == "1"
    await db.set_setting("maint", "0" if cur else "1")
    await cb.answer("Bajarildi")
    await settings_view(cb)


@router.callback_query(F.data == "adm:wel")
async def adm_wel(cb: CallbackQuery, state: FSMContext):
    if await deny(cb):
        return
    await state.set_state(SetWelcome.text)
    await cb.answer()
    cur = await db.get_setting("welcome", WELCOME_DEFAULT)
    await show(cb, "✏️ Yangi start matnini yuboring. Formatlash (qalin, havola) va premium emojilar saqlanadi.\n"
                   "Slotdagi emojini qo'yish uchun <code>{e:nomi}</code> yozing (masalan <code>{e:hello}</code>).\n\n"
                   "Hozirgi matn:\n\n<blockquote>" + esc(cur)[:2500] + "</blockquote>",
               kb([btn("cancel", "Bekor qilish", callback_data="adm:set")]))


@router.message(SetWelcome.text, F.text)
async def adm_wel_in(m: Message, state: FSMContext):
    if await deny(m):
        return
    await db.set_setting("welcome", m.html_text)
    await state.clear()
    await m.answer(f"{e('ok')} Saqlandi.", reply_markup=kb([back_btn("adm:set")]))


@router.callback_query(F.data == "adm:welreset")
async def adm_welreset(cb: CallbackQuery):
    if await deny(cb):
        return
    await db.execute("DELETE FROM settings WHERE key='welcome'")
    await cb.answer("Tiklandi")
    await settings_view(cb)
