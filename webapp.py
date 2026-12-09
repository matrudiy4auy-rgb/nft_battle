"""
Admin Mini App (Telegram Web App) uchun veb-server.
  GET  /health        — Render / UptimeRobot uchun
  GET  /admin-app     — Mini App sahifasi
  *    /api/...       — faqat adminlar uchun (Telegram initData imzosi bilan tekshiriladi)
"""
import asyncio
import hashlib
import hmac
import json
import re
import time
from pathlib import Path
from urllib.parse import parse_qsl

from aiohttp import web

import db
import emojis
import h_battle
import services
from config import BOT_TOKEN
from ui import resolve_chat

HTML_PATH = Path(__file__).parent / "webapp" / "admin.html"
_tasks: set = set()


def verify_init_data(init_data: str, token: str, max_age: int = 86400):
    """Telegram Web App initData imzosini tekshiradi. To'g'ri bo'lsa user dict, aks holda None."""
    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True))
        got = pairs.pop("hash", "")
        check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
        secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
        calc = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
        if not got or not hmac.compare_digest(calc, got):
            return None
        if time.time() - int(pairs.get("auth_date", "0")) > max_age:
            return None
        return json.loads(pairs["user"])
    except Exception:
        return None


@web.middleware
async def auth_mw(request: web.Request, handler):
    if not request.path.startswith("/api/"):
        return await handler(request)
    init = request.headers.get("Authorization", "")
    user = verify_init_data(init[4:] if init.startswith("tma ") else "", BOT_TOKEN)
    if not user or not await db.is_admin(int(user["id"])):
        return web.json_response({"error": "Ruxsat yo'q"}, status=403)
    request["user"] = user
    try:
        return await handler(request)
    except web.HTTPException:
        raise
    except Exception as ex:  # foydalanuvchiga tushunarli xato
        return web.json_response({"error": f"{type(ex).__name__}: {ex}"}, status=500)


def J(data, status=200):
    return web.json_response(data, status=status, dumps=lambda o: json.dumps(o, default=str))


async def body(request) -> dict:
    try:
        return await request.json()
    except Exception:
        return {}


def make_app(bot) -> web.Application:
    app = web.Application(middlewares=[auth_mw])
    r = web.RouteTableDef()

    @r.get("/")
    async def root(_):
        return web.Response(text="NFT Battle Bot is running")

    @r.get("/health")
    async def health(_):
        return web.Response(text="ok")

    @r.get("/admin-app")
    async def page(_):
        return web.Response(text=HTML_PATH.read_text(encoding="utf-8"), content_type="text/html",
                            headers={"Cache-Control": "no-store"})

    # ---------------------------------------------------------------- umumiy
    @r.get("/api/me")
    async def me(request):
        u = request["user"]
        return J({"id": u["id"], "name": u.get("first_name", "")})

    @r.get("/api/stats")
    async def stats(_):
        return J(await services.collect_stats())

    # ----------------------------------------------------------- foydalanuvchilar
    @r.get("/api/users")
    async def users(request):
        page_no = max(0, int(request.query.get("page", "0")))
        return J(await services.list_users(page_no, request.query.get("q", ""), 20))

    @r.post("/api/users/ban")
    async def ban(request):
        d = await body(request)
        uid, banned = int(d["id"]), bool(d.get("banned"))
        if banned and await db.is_admin(uid):
            return J({"error": "Adminni bloklab bo'lmaydi"}, 400)
        await db.execute("UPDATE users SET banned=? WHERE id=?", (1 if banned else 0, uid))
        return J({"ok": True})

    # ------------------------------------------------------- majburiy / zayafka
    @r.get("/api/channels")
    async def channels(_):
        return J(await services.force_channels_info())

    @r.post("/api/channels")
    async def channel_add(request):
        d = await body(request)
        kind = "request" if d.get("kind") == "request" else "sub"
        raw = str(d.get("chat", "")).strip()

        class _M:  # resolve_chat Message o'rniga oddiy matn oladi
            forward_origin = None
            text = raw
        try:
            chat = await resolve_chat(bot, _M())
        except Exception:
            chat = None
        if chat is None:
            return J({"error": "Kanal topilmadi. @username yoki -100... ID yozing."}, 400)
        ok, msg = await services.add_force_channel(bot, chat, kind)
        return J({"ok": True, "title": msg}) if ok else J({"error": msg}, 400)

    @r.delete("/api/channels/{cid}")
    async def channel_del(request):
        await services.remove_force_channel(int(request.match_info["cid"]))
        return J({"ok": True})

    @r.post("/api/channels/{cid}/auto")
    async def channel_auto(request):
        d = await body(request)
        await db.execute("UPDATE force_channels SET auto_approve=? WHERE chat_id=?",
                         (1 if d.get("value") else 0, int(request.match_info["cid"])))
        return J({"ok": True})

    @r.post("/api/channels/{cid}/approve")
    async def channel_approve(request):
        cid, admin_id = int(request.match_info["cid"]), int(request["user"]["id"])

        async def run():
            ok, fail = await services.approve_all(bot, cid)
            try:
                await bot.send_message(admin_id, f"✅ Zayafkalar qabul qilindi: {ok}, xato: {fail}")
            except Exception:
                pass
        t = asyncio.create_task(run())
        _tasks.add(t)
        t.add_done_callback(_tasks.discard)
        return J({"ok": True, "started": True})

    # ---------------------------------------------------------------- adminlar
    @r.get("/api/admins")
    async def admins(_):
        from config import SUPER_ADMINS
        rows = await db.fetchall("SELECT a.id, u.name FROM admins a LEFT JOIN users u ON u.id=a.id")
        out = [{"id": i, "name": "", "super": True} for i in sorted(SUPER_ADMINS)]
        out += [{"id": x["id"], "name": x["name"] or "", "super": False} for x in rows]
        return J(out)

    @r.post("/api/admins")
    async def admin_add(request):
        d = await body(request)
        raw = str(d.get("id", "")).strip().lstrip("@")
        if raw.lstrip("-").isdigit():
            uid = int(raw)
        else:
            row = await db.fetchone("SELECT id FROM users WHERE lower(username)=?", (raw.lower(),))
            if not row:
                return J({"error": "Foydalanuvchi topilmadi (botga /start bosgan bo'lishi kerak)"}, 400)
            uid = row["id"]
        await db.execute("INSERT OR IGNORE INTO admins(id,added_by,added_at) VALUES(?,?,?)",
                         (uid, int(request["user"]["id"]), int(time.time())))
        return J({"ok": True})

    @r.delete("/api/admins/{uid}")
    async def admin_del(request):
        from config import SUPER_ADMINS
        uid = int(request.match_info["uid"])
        if uid in SUPER_ADMINS:
            return J({"error": "Super adminni o'chirib bo'lmaydi"}, 400)
        await db.execute("DELETE FROM admins WHERE id=?", (uid,))
        return J({"ok": True})

    # ----------------------------------------------------------------- emojilar
    @r.get("/api/emojis")
    async def emoji_list(_):
        rows = await db.fetchall("SELECT key,label,default_emoji,premium_id,custom FROM emojis ORDER BY key")
        return J({"items": [dict(x) for x in rows], "premium_on": emojis.premium_enabled()})

    @r.post("/api/emojis")
    async def emoji_set(request):
        d = await body(request)
        key, pid = str(d.get("key", "")), str(d.get("premium_id") or "").strip()
        if not await db.fetchone("SELECT 1 FROM emojis WHERE key=?", (key,)):
            return J({"error": "Slot topilmadi"}, 404)
        if pid and not re.fullmatch(r"\d{5,25}", pid):
            return J({"error": "ID faqat raqamlardan iborat bo'lishi kerak"}, 400)
        await db.execute("UPDATE emojis SET premium_id=? WHERE key=?", (pid or None, key))
        await emojis.load()
        return J({"ok": True})

    @r.post("/api/emojis/toggle")
    async def emoji_toggle(request):
        d = await body(request)
        await db.set_setting("premium_on", "1" if d.get("value") else "0")
        await emojis.load()
        return J({"ok": True})

    # ----------------------------------------------------------------- battlelar
    @r.get("/api/battles")
    async def battles(_):
        rows = await db.fetchall(
            "SELECT b.id,b.kind,b.title,b.status,b.chat_title,b.created_at,b.ends_at,b.owner_id,"
            "(SELECT COUNT(*) FROM participants p WHERE p.battle_id=b.id) AS participants,"
            "(SELECT COUNT(*) FROM votes v WHERE v.battle_id=b.id) AS votes "
            "FROM battles b ORDER BY b.id DESC LIMIT 40")
        return J([dict(x) for x in rows])

    @r.post("/api/battles/{bid}/finish")
    async def battle_finish(request):
        await h_battle.finish_battle(bot, int(request.match_info["bid"]))
        return J({"ok": True})

    # ------------------------------------------------------------ xabar yuborish
    @r.post("/api/broadcast")
    async def broadcast(request):
        d = await body(request)
        text = str(d.get("text", "")).strip()
        if not text:
            return J({"error": "Matn bo'sh"}, 400)
        t = asyncio.create_task(services.broadcast_text(bot, int(request["user"]["id"]), text))
        _tasks.add(t)
        t.add_done_callback(_tasks.discard)
        return J({"ok": True, "started": True})

    app.add_routes(r)
    return app
