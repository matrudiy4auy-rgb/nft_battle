"""Bot admin paneli ham, Mini App ham ishlatadigan umumiy mantiq."""
import asyncio
import time
from datetime import datetime, timezone

from aiogram.exceptions import TelegramRetryAfter

import db
from config import SUPER_ADMINS, TZ
from ui import check_channel_admin

KIND_NAMES = {"nft": "NFT battle", "ovoz": "Ovoz battle", "jang": "Ovoz Jang", "random": "Random konkurs"}


async def _count(sql, args=()):
    return (await db.fetchone(sql, args))["c"]


async def collect_stats() -> dict:
    now = int(time.time())
    off = int(TZ.utcoffset(None).total_seconds())
    since = now - 7 * 86400
    rows = await db.fetchall(
        "SELECT (joined_at + ?)/86400 AS d, COUNT(*) AS c FROM users WHERE joined_at>=? GROUP BY 1",
        (off, since - 86400))
    by_day = {int(r["d"]): r["c"] for r in rows}
    today_idx = (now + off) // 86400
    daily = []
    for i in range(6, -1, -1):
        idx = today_idx - i
        label = datetime.fromtimestamp(idx * 86400, timezone.utc).strftime("%d.%m")
        daily.append({"day": label, "count": by_day.get(idx, 0)})

    kinds = {}
    for k, name in KIND_NAMES.items():
        kinds[k] = {"name": name,
                    "total": await _count("SELECT COUNT(*) AS c FROM battles WHERE kind=?", (k,)),
                    "active": await _count("SELECT COUNT(*) AS c FROM battles WHERE kind=? AND status='active'", (k,))}
    admin_ids = SUPER_ADMINS | {r["id"] for r in await db.fetchall("SELECT id FROM admins")}
    return {
        "users": await _count("SELECT COUNT(*) AS c FROM users"),
        "today": await _count("SELECT COUNT(*) AS c FROM users WHERE joined_at>=?", (now - 86400,)),
        "week": await _count("SELECT COUNT(*) AS c FROM users WHERE joined_at>=?", (since,)),
        "banned": await _count("SELECT COUNT(*) AS c FROM users WHERE banned=1"),
        "admins": len(admin_ids),
        "owner_channels": await _count("SELECT COUNT(*) AS c FROM channels"),
        "force_sub": await _count("SELECT COUNT(*) AS c FROM force_channels WHERE kind<>'request'"),
        "force_request": await _count("SELECT COUNT(*) AS c FROM force_channels WHERE kind='request'"),
        "pending_requests": await _count("SELECT COUNT(*) AS c FROM join_requests WHERE approved=0"),
        "participants": await _count("SELECT COUNT(*) AS c FROM participants"),
        "votes": await _count("SELECT COUNT(*) AS c FROM votes"),
        "kinds": kinds,
        "daily": daily,
    }


async def list_users(page: int = 0, q: str = "", size: int = 10) -> dict:
    q = (q or "").strip().lstrip("@")
    where, args = "1=1", []
    if q.isdigit():
        where, args = "id=?", [int(q)]
    elif q:
        like = f"%{q.lower()}%"
        where, args = "(lower(name) LIKE ? OR lower(username) LIKE ?)", [like, like]
    total = await _count(f"SELECT COUNT(*) AS c FROM users WHERE {where}", args)
    rows = await db.fetchall(
        f"SELECT id, name, username, joined_at, banned, ref_count FROM users WHERE {where} "
        f"ORDER BY joined_at DESC LIMIT ? OFFSET ?", args + [size, page * size])
    return {"total": total, "items": [dict(r) for r in rows]}


async def add_force_channel(bot, chat, kind: str):
    """Majburiy obuna ('sub') yoki zayafka ('request') kanalini qo'shadi. (ok, xabar) qaytaradi."""
    err = await check_channel_admin(bot, chat, 0, skip_user=True)
    if err:
        return False, err
    link = None
    try:
        if kind == "request":
            link = (await bot.create_chat_invite_link(chat.id, name="bot", creates_join_request=True)).invite_link
        elif not chat.username:
            link = (await bot.create_chat_invite_link(chat.id, name="bot")).invite_link
    except Exception as ex:
        return False, ("Taklif havolasini yaratib bo'lmadi. Botga «Foydalanuvchilarni taklif qilish» "
                       f"huquqini bering. ({ex})")
    await db.execute(
        "INSERT INTO force_channels(chat_id,username,title,kind,invite_link,auto_approve) VALUES(?,?,?,?,?,0) "
        "ON CONFLICT(chat_id) DO UPDATE SET username=excluded.username, title=excluded.title, "
        "kind=excluded.kind, invite_link=excluded.invite_link",
        (chat.id, chat.username, chat.title, kind, link))
    return True, chat.title


async def remove_force_channel(chat_id: int):
    await db.execute("DELETE FROM force_channels WHERE chat_id=?", (chat_id,))
    await db.execute("DELETE FROM join_requests WHERE chat_id=?", (chat_id,))


async def force_channels_info() -> list[dict]:
    rows = await db.fetchall(
        "SELECT f.*, (SELECT COUNT(*) FROM join_requests j WHERE j.chat_id=f.chat_id AND j.approved=0) AS pending, "
        "(SELECT COUNT(*) FROM join_requests j WHERE j.chat_id=f.chat_id) AS total_requests "
        "FROM force_channels f ORDER BY f.title")
    return [dict(r) for r in rows]


async def approve_all(bot, chat_id: int):
    """Kutayotgan hamma zayafkalarni qabul qiladi. (muvaffaqiyatli, xato) qaytaradi."""
    rows = await db.fetchall("SELECT user_id FROM join_requests WHERE chat_id=? AND approved=0", (chat_id,))
    ok = fail = 0
    for r in rows:
        for _ in range(2):
            try:
                await bot.approve_chat_join_request(chat_id, r["user_id"])
                ok += 1
                break
            except TelegramRetryAfter as ex:
                await asyncio.sleep(ex.retry_after + 1)
            except Exception:
                fail += 1
                break
        await db.execute("UPDATE join_requests SET approved=1 WHERE chat_id=? AND user_id=?",
                         (chat_id, r["user_id"]))
        await asyncio.sleep(0.05)
    return ok, fail


async def broadcast_text(bot, admin_id: int, text: str):
    ids = [r["id"] for r in await db.fetchall("SELECT id FROM users WHERE banned=0")]
    ok = fail = 0
    for uid in ids:
        for _ in range(2):
            try:
                await bot.send_message(uid, text)
                ok += 1
                break
            except TelegramRetryAfter as ex:
                await asyncio.sleep(ex.retry_after + 1)
            except Exception:
                fail += 1
                break
        await asyncio.sleep(0.04)
    try:
        await bot.send_message(admin_id, f"📣 Yuborish tugadi: ✅ {ok}  ❌ {fail}")
    except Exception:
        pass
