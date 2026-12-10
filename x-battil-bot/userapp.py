"""X battil — foydalanuvchilar uchun Mini Web App (/app) va uning API'si.

Barcha so'rovlar Telegram initData imzosi bilan tekshiriladi (X-Init-Data sarlavhasi).
Bot tugmalaridagi hamma imkoniyat shu yerda ham bor: battle/konkurs, bonuslar, do'kon,
promokod, profil, til, murojaat, reyting.
"""
import html
import json
import logging
import os
import random
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from aiohttp import web

import games
import settings
import webapp

HERE = os.path.dirname(os.path.abspath(__file__))
log = logging.getLogger("userapp")
UZ = timezone(timedelta(hours=5))
LANGS = ("uz", "ru", "en")


class ApiError(Exception):
    def __init__(self, code, status=400, msg=None):
        super().__init__(code)
        self.code, self.status, self.msg = code, status, msg


def setup(app: web.Application, bot, token: str, *, db, admin_ids: set, get_user, register, add_points,
          today, gate_bad):

    def one(sql, *a):
        return db.execute(sql, a).fetchone()[0]

    def uname(u):
        return " ".join(x for x in (u.get("first_name"), u.get("last_name")) if x) or "User"

    # ---------- umumiy o'rama ----------
    def api(fn, gated=True, feat=None):
        async def handler(request: web.Request):
            u = webapp.check_init_data(request.headers.get("X-Init-Data", ""), token)
            if not u or "id" not in u:
                return web.json_response({"ok": False, "error": "auth"}, status=403)
            try:
                body = await request.json() if request.can_read_body else {}
            except Exception:
                body = {}
            body = body if isinstance(body, dict) else {}
            uid, name = u["id"], uname(u)
            ref = body.get("ref")
            ref = int(ref) if isinstance(ref, (int, str)) and str(ref).isdigit() else None
            try:
                is_new_ref = register(SimpleNamespace(id=uid, full_name=name), ref)
                if is_new_ref and ref:
                    try:
                        b = settings.num("ref_bonus") if settings.is_on("referral") else 0
                        await bot.send_message(ref, "🎁 Do'stingiz qo'shildi!" + (f" +{b} ball" if b else ""))
                    except Exception:
                        pass
                db.execute("UPDATE users SET name=? WHERE id=? AND name!=?", (name, uid, name))
                db.commit()
                row = get_user(uid)
                if row and row["banned"] and uid not in admin_ids:
                    return web.json_response({"ok": False, "error": "banned"}, status=403)
                if uid not in admin_ids and settings.is_on("maintenance"):
                    return web.json_response({"ok": False, "error": "maint"}, status=503)
                if feat and not settings.is_on(feat):
                    return web.json_response({"ok": False, "error": "off"}, status=403)
                if gated:
                    bad = await gate_bad(uid)
                    if bad:
                        return web.json_response({"ok": False, "error": "gate", "gate": bad}, status=403)
                res = await fn(u, row, body)
            except ApiError as e:
                return web.json_response({"ok": False, "error": e.code, "msg": e.msg}, status=e.status)
            except Exception:
                log.exception("app API xatosi: %s", fn.__name__)
                return web.json_response({"ok": False, "error": "server"}, status=500)
            return web.json_response({"ok": True, **res})
        return handler

    async def page(_):
        with open(os.path.join(HERE, "app.html"), encoding="utf-8") as f:
            text = f.read()
        return web.Response(text=text, content_type="text/html", headers={"Cache-Control": "no-store"})

    # ---------- profil ----------
    async def me(u, row, body):
        uid = row["id"]
        bad = await gate_bad(uid)
        username = (await bot.me()).username
        return {
            "id": uid, "name": row["name"], "points": row["points"], "lang": row["lang"] or "uz",
            "admin": uid in admin_ids, "bot": username,
            "refs": one("SELECT COUNT(*) FROM users WHERE ref_by=?", uid),
            "rank": 1 + one("SELECT COUNT(*) FROM users WHERE banned=0 AND points>?", row["points"]),
            "daily_ready": row["last_bonus"] != today(),
            "quiz_ready": not db.execute("SELECT 1 FROM quiz_done WHERE user_id=? AND day=?", (uid, today())).fetchone(),
            "my_battles": games.q1("SELECT COUNT(*) c FROM battles WHERE owner=?", uid)["c"],
            "my_contests": games.q1("SELECT COUNT(*) c FROM contests WHERE owner=?", uid)["c"],
            "votes_cast": games.q1("SELECT COUNT(*) c FROM b_votes WHERE voter=?", uid)["c"],
            "ref_bonus": settings.num("ref_bonus") if settings.is_on("referral") else 0,
            "quiz_reward": settings.num("quiz_reward"), "daily_min": settings.num("daily_min"),
            "daily_max": settings.num("daily_max"), "features": settings.features(),
            "gate": bad,
        }

    async def set_lang(u, row, body):
        lang = str(body.get("lang", ""))
        if lang not in LANGS:
            raise ApiError("data")
        db.execute("UPDATE users SET lang=? WHERE id=?", (lang, row["id"]))
        db.commit()
        return {"lang": lang}

    async def support(u, row, body):
        text = str(body.get("text", "")).strip()[:1000]
        if len(text) < 3:
            raise ApiError("short")
        sent = 0
        for a in list(admin_ids):
            try:
                await bot.send_message(a, f"📝 Murojaat (Web App): {html.escape(row['name'] or '')} "
                                          f"(<code>{row['id']}</code>)\n\n{html.escape(text)}")
                sent += 1
            except Exception:
                pass
        return {"sent": sent}

    # ---------- bonuslar ----------
    async def daily(u, row, body):
        if row["last_bonus"] == today():
            raise ApiError("daily_done")
        lo, hi = sorted((settings.num("daily_min"), settings.num("daily_max")))
        n = random.randint(lo, hi)
        db.execute("UPDATE users SET last_bonus=? WHERE id=?", (today(), row["id"]))
        add_points(row["id"], n)
        return {"added": n, "points": get_user(row["id"])["points"]}

    async def quiz_get(u, row, body):
        if db.execute("SELECT 1 FROM quiz_done WHERE user_id=? AND day=?", (row["id"], today())).fetchone():
            return {"done": True}
        q = db.execute("SELECT * FROM quiz ORDER BY RANDOM() LIMIT 1").fetchone()
        if not q:
            return {"empty": True}
        return {"id": q["id"], "question": q["question"], "options": json.loads(q["options"])}

    async def quiz_answer(u, row, body):
        try:
            qid, idx = int(body.get("id")), int(body.get("idx"))
        except (TypeError, ValueError):
            raise ApiError("data")
        try:
            db.execute("INSERT INTO quiz_done VALUES(?,?)", (row["id"], today()))
        except Exception:
            raise ApiError("quiz_done")
        db.commit()
        q = db.execute("SELECT * FROM quiz WHERE id=?", (qid,)).fetchone()
        if not q:
            raise ApiError("data")
        opts = json.loads(q["options"])
        ok = idx == q["correct"]
        reward = settings.num("quiz_reward")
        if ok:
            add_points(row["id"], reward)
        return {"correct": ok, "right": q["correct"], "right_text": opts[q["correct"]],
                "reward": reward if ok else 0, "points": get_user(row["id"])["points"]}

    async def shop_list(u, row, body):
        items = db.execute("SELECT * FROM shop ORDER BY id").fetchall()
        return {"items": [{"id": i["id"], "title": i["title"], "price": i["price"]} for i in items],
                "points": row["points"]}

    async def shop_buy(u, row, body):
        item = db.execute("SELECT * FROM shop WHERE id=?", (body.get("id"),)).fetchone()
        if not item:
            raise ApiError("no_item", 404)
        if row["points"] < item["price"]:
            raise ApiError("no_points")
        add_points(row["id"], -item["price"])
        for a in list(admin_ids):
            try:
                await bot.send_message(a, f"🛒 Yangi buyurtma (Web App)\n{html.escape(item['title'])} ({item['price']} ball)\n"
                                          f"Kim: {html.escape(row['name'] or '')} (<code>{row['id']}</code>)")
            except Exception:
                pass
        return {"title": item["title"], "points": get_user(row["id"])["points"]}

    async def promo(u, row, body):
        code = str(body.get("code", "")).strip().upper()[:64]
        p = db.execute("SELECT * FROM promos WHERE code=?", (code,)).fetchone()
        if not p or p["used"] >= p["max_uses"]:
            raise ApiError("promo_bad")
        try:
            db.execute("INSERT INTO promo_uses VALUES(?,?)", (code, row["id"]))
        except Exception:
            raise ApiError("promo_used")
        db.execute("UPDATE promos SET used=used+1 WHERE code=?", (code,))
        add_points(row["id"], p["points"])
        return {"added": p["points"], "points": get_user(row["id"])["points"]}

    async def leaderboard(u, row, body):
        rows = db.execute("SELECT id,name,points FROM users WHERE banned=0 ORDER BY points DESC, id ASC LIMIT 20").fetchall()
        return {"top": [{"id": r["id"], "name": (r["name"] or "User")[:24], "points": r["points"]} for r in rows],
                "me": row["id"]}

    # ---------- battle / konkurs ----------
    def post_link(username, msg):
        if not username:
            return None
        return f"https://t.me/{username}/{msg}" if msg else f"https://t.me/{username}"

    def battle_info(b):
        d = {"id": b["id"], "name": b["name"], "prize": b["prize"], "status": b["status"],
             "channel": b["channel_username"], "title": b["channel_title"],
             "end_kind": b["end_kind"], "end_at": b["end_at"], "end_votes": b["end_votes"],
             "parts": games.q1("SELECT COUNT(*) c FROM b_part WHERE battle_id=?", b["id"])["c"],
             "votes": games.q1("SELECT COUNT(*) c FROM b_votes WHERE battle_id=?", b["id"])["c"],
             "link": post_link(b["channel_username"], b["post_msg"])}
        d["top"] = [{"uid": p["uid"], "name": p["name"], "username": p["username"], "votes": p["votes"]}
                    for p in games.standings(b["id"])[:30]]
        return d

    def contest_info(c):
        return {"id": c["id"], "title": c["channel_title"], "channel": c["channel_username"], "status": c["status"],
                "winners": c["winners"], "end_kind": c["end_kind"], "end_at": c["end_at"], "end_count": c["end_count"],
                "parts": games.q1("SELECT COUNT(*) c FROM contest_users WHERE contest_id=?", c["id"])["c"],
                "link": post_link(c["channel_username"], c["post_msg"])}

    def own_battle(row, bid):
        b = games.q1("SELECT * FROM battles WHERE id=?", bid)
        if not b or (b["owner"] != row["id"] and row["id"] not in admin_ids):
            raise ApiError("not_found", 404)
        return b

    def own_contest(row, cid):
        c = games.q1("SELECT * FROM contests WHERE id=?", cid)
        if not c or (c["owner"] != row["id"] and row["id"] not in admin_ids):
            raise ApiError("not_found", 404)
        return c

    def num(body, key="id"):
        try:
            return int(body.get(key))
        except (TypeError, ValueError):
            raise ApiError("data")

    async def my_battles(u, row, body):
        rows = games.qa("""SELECT b.id,b.name,b.status,b.channel_username ch,
            (SELECT COUNT(*) FROM b_part WHERE battle_id=b.id) parts,
            (SELECT COUNT(*) FROM b_votes WHERE battle_id=b.id) votes
            FROM battles b WHERE owner=? ORDER BY id DESC LIMIT 40""", row["id"])
        return {"rows": [dict(r) for r in rows]}

    async def my_contests(u, row, body):
        rows = games.qa("""SELECT c.id,c.channel_title title,c.status,c.channel_username ch,
            (SELECT COUNT(*) FROM contest_users WHERE contest_id=c.id) parts
            FROM contests c WHERE owner=? ORDER BY id DESC LIMIT 40""", row["id"])
        return {"rows": [dict(r) for r in rows]}

    async def battle_detail(u, row, body):
        return {"b": battle_info(own_battle(row, num(body)))}

    async def battle_public(u, row, body):
        b = games.q1("SELECT * FROM battles WHERE id=?", num(body))
        if not b:
            raise ApiError("not_found", 404)
        d = battle_info(b)
        d["voted"] = bool(games.q1("SELECT 1 FROM b_votes WHERE battle_id=? AND voter=?", b["id"], row["id"]))
        return {"b": d}

    async def battle_stop(u, row, body):
        b = own_battle(row, num(body))
        await games.battle_finish(bot, b["id"])
        return {"b": battle_info(games.q1("SELECT * FROM battles WHERE id=?", b["id"]))}

    async def contest_detail(u, row, body):
        return {"c": contest_info(own_contest(row, num(body)))}

    async def contest_stop(u, row, body):
        c = own_contest(row, num(body))
        await games.contest_finish(bot, c["id"])
        return {"c": contest_info(games.q1("SELECT * FROM contests WHERE id=?", c["id"]))}

    async def channel_check(uid, raw):
        un = str(raw or "").strip()
        un = un.replace("https://t.me/", "").replace("t.me/", "").lstrip("@").strip("/")
        if not un or not all(ch.isalnum() or ch == "_" for ch in un):
            raise ApiError("chan_format")
        try:
            chat = await bot.get_chat("@" + un)
        except Exception:
            raise ApiError("chan_missing")
        res = await games.check_channel(bot, chat, uid)
        if isinstance(res, str):
            raise ApiError("chan_msg", 400, res.replace("❌", "").strip())
        return res

    async def battle_create(u, row, body):
        name = str(body.get("name", "")).strip()[:100]
        prize = str(body.get("prize", "")).strip()[:300] or "-"
        if not name:
            raise ApiError("name")
        kind = body.get("end_kind")
        end_at = end_votes = None
        if kind == "time":
            try:
                end_at = int(datetime.strptime(str(body.get("end_local", "")), "%Y-%m-%dT%H:%M")
                             .replace(tzinfo=UZ).timestamp())
            except ValueError:
                raise ApiError("time_fmt")
            if end_at <= games.now_ts():
                raise ApiError("time_past")
        elif kind == "votes":
            try:
                end_votes = int(body.get("end_votes"))
            except (TypeError, ValueError):
                raise ApiError("votes_fmt")
            if not 1 <= end_votes <= 1000000:
                raise ApiError("votes_fmt")
        else:
            raise ApiError("data")
        lang = body.get("lang") if body.get("lang") in games.LANGS else "uz"
        main = await channel_check(row["id"], body.get("channel"))
        extra, seen = [], {main["id"]}
        for raw in (body.get("extra") or [])[:5]:
            r = await channel_check(row["id"], raw)
            if r["id"] not in seen:
                seen.add(r["id"])
                extra.append(r)
        cur = games.ex("""INSERT INTO battles(owner,name,prize,end_kind,end_at,end_votes,lang,channel_id,channel_title,
            channel_username,extra,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                       row["id"], name, prize, kind, end_at, end_votes, lang, main["id"], main["title"],
                       main["username"], json.dumps(extra), games.now_ts())
        bid = cur.lastrowid
        b = games.q1("SELECT * FROM battles WHERE id=?", bid)
        me_un = (await bot.me()).username
        try:
            post = await bot.send_message(main["id"], games.battle_text(b, me_un), reply_markup=games.battle_markup(b, me_un))
        except Exception as e:
            games.ex("DELETE FROM battles WHERE id=?", bid)
            raise ApiError("post_fail", 400, str(e)[:200])
        games.ex("UPDATE battles SET post_msg=? WHERE id=?", post.message_id, bid)
        end = f"{end_votes} ta ovoz yig'ilganda" if kind == "votes" else f"{games.fmt_ts(end_at)} da"
        try:
            await bot.send_message(row["id"], "⭐ <b>Battle yaratildi!</b>\n\n"
                                              f"📝 Nomi: {games.esc(name)}\n📢 Kanal: @{main['username']}\n🎁 Sovrin: {games.esc(prize)}\n"
                                              f"🎯 Batl tugashi: {end}\n🌐 Post tili: {games.LANGS[lang]}")
        except Exception:
            pass
        return {"id": bid, "link": post_link(main["username"], post.message_id)}

    routes = (("me", me, False, None), ("lang", set_lang, True, "lang"), ("support", support, True, "support"),
              ("daily", daily, True, "daily"), ("quiz", quiz_get, True, "quiz"), ("quiz/answer", quiz_answer, True, "quiz"),
              ("shop", shop_list, True, "shop"), ("shop/buy", shop_buy, True, "shop"), ("promo", promo, True, "promo"),
              ("top", leaderboard, True, None),
              ("battles", my_battles, True, "my_battles"), ("battles/detail", battle_detail, True, "my_battles"),
              ("battles/public", battle_public, True, None), ("battles/stop", battle_stop, True, "my_battles"),
              ("battles/create", battle_create, True, "battle"),
              ("contests", my_contests, True, "my_contests"), ("contests/detail", contest_detail, True, "my_contests"),
              ("contests/stop", contest_stop, True, "my_contests"))
    app.router.add_get("/app", page)
    for path, fn, gated, feat in routes:
        app.router.add_post(f"/api/app/{path}", api(fn, gated, feat))
