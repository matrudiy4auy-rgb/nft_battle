"""
Ma'lumotlar bazasi qatlami. Bitta interfeys, ikki backend:
  - DATABASE_URL berilsa  -> PostgreSQL (asyncpg)   (Render uchun)
  - aks holda             -> SQLite (aiosqlite)     (kompyuterda)
So'rovlar SQLite uslubida (? belgisi) yoziladi, Postgres uchun avtomatik o'giriladi.
"""
import re
import time

import aiosqlite

try:
    import asyncpg
except ImportError:  # SQLite bilan ishlash uchun shart emas
    asyncpg = None

from config import SUPER_ADMINS

IS_PG = False
_lite: aiosqlite.Connection | None = None
_pool = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
    id INTEGER PRIMARY KEY, username TEXT, name TEXT, joined_at INTEGER,
    banned INTEGER DEFAULT 0, ref_by INTEGER, ref_count INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS admins(id INTEGER PRIMARY KEY, added_by INTEGER, added_at INTEGER);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS emojis(
    key TEXT PRIMARY KEY, label TEXT, default_emoji TEXT, premium_id TEXT, custom INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS channels(
    id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER, chat_id INTEGER,
    username TEXT, title TEXT, UNIQUE(owner_id, chat_id));
CREATE TABLE IF NOT EXISTS force_channels(
    chat_id INTEGER PRIMARY KEY, username TEXT, title TEXT,
    kind TEXT DEFAULT 'sub', invite_link TEXT, auto_approve INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS join_requests(
    chat_id INTEGER, user_id INTEGER, created_at INTEGER, approved INTEGER DEFAULT 0,
    PRIMARY KEY(chat_id, user_id));
CREATE TABLE IF NOT EXISTS battles(
    id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, owner_id INTEGER, chat_id INTEGER,
    chat_title TEXT, chat_username TEXT, title TEXT, content_type TEXT, file_id TEXT, text TEXT,
    message_id INTEGER, status TEXT DEFAULT 'active', created_at INTEGER,
    ends_at INTEGER DEFAULT 0, cfg TEXT DEFAULT '{}');
CREATE TABLE IF NOT EXISTS participants(
    battle_id INTEGER, user_id INTEGER, number INTEGER, bonus INTEGER DEFAULT 0,
    entry_msg INTEGER, joined_at INTEGER, PRIMARY KEY(battle_id, user_id));
CREATE TABLE IF NOT EXISTS votes(
    battle_id INTEGER, voter_id INTEGER, target_id INTEGER, created_at INTEGER,
    PRIMARY KEY(battle_id, voter_id));
"""

# Eski bazalarni yangilash (ustun mavjud bo'lsa xato e'tiborsiz qoldiriladi)
MIGRATIONS = [
    "ALTER TABLE force_channels ADD COLUMN kind TEXT DEFAULT 'sub'",
    "ALTER TABLE force_channels ADD COLUMN invite_link TEXT",
    "ALTER TABLE force_channels ADD COLUMN auto_approve INTEGER DEFAULT 0",
]

STANDINGS = """
SELECT p.*, u.name, u.username,
  (SELECT COUNT(*) FROM votes v WHERE v.battle_id=p.battle_id AND v.target_id=p.user_id) + p.bonus AS score
FROM participants p LEFT JOIN users u ON u.id=p.user_id
WHERE p.battle_id=? ORDER BY score DESC, p.number ASC
"""


def _pg_schema(s: str) -> str:
    return s.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY").replace("INTEGER", "BIGINT")


_pg_cache: dict[str, str] = {}


def to_pg(sql: str) -> str:
    """SQLite uslubidagi so'rovni PostgreSQL ga o'giradi."""
    if sql in _pg_cache:
        return _pg_cache[sql]
    ignore = bool(re.match(r"\s*INSERT OR IGNORE", sql, re.I))
    out = re.sub(r"INSERT OR IGNORE", "INSERT", sql, count=1, flags=re.I) if ignore else sql
    n = 0

    def rep(_):
        nonlocal n
        n += 1
        return f"${n}"

    out = re.sub(r"\?", rep, out)
    if ignore:
        out += " ON CONFLICT DO NOTHING"
    _pg_cache[sql] = out
    return out


async def init(path: str, dsn: str = ""):
    global IS_PG, _lite, _pool
    if dsn:
        if asyncpg is None:
            raise RuntimeError("asyncpg o'rnatilmagan: pip install asyncpg")
        IS_PG = True
        _pool = await asyncpg.create_pool(dsn, min_size=1, max_size=5, statement_cache_size=0)
        await _pool.execute(_pg_schema(SCHEMA))
        for m in MIGRATIONS:
            try:
                await _pool.execute(_pg_schema(m))
            except Exception:
                pass
    else:
        IS_PG = False
        _lite = await aiosqlite.connect(path)
        _lite.row_factory = aiosqlite.Row
        await _lite.executescript(SCHEMA)
        for m in MIGRATIONS:
            try:
                await _lite.execute(m)
            except Exception:
                pass
        await _lite.commit()


async def close():
    if _pool is not None:
        await _pool.close()
    if _lite is not None:
        await _lite.close()


async def fetchall(sql, args=()):
    if IS_PG:
        return await _pool.fetch(to_pg(sql), *args)
    async with _lite.execute(sql, args) as c:
        return await c.fetchall()


async def fetchone(sql, args=()):
    if IS_PG:
        return await _pool.fetchrow(to_pg(sql), *args)
    async with _lite.execute(sql, args) as c:
        return await c.fetchone()


async def execute(sql, args=()):
    """Yozadi. battles/channels ga INSERT bo'lsa yangi qator id sini qaytaradi."""
    if IS_PG:
        q = to_pg(sql)
        if re.match(r"\s*INSERT INTO (battles|channels)\b", q, re.I):
            return await _pool.fetchval(q + " RETURNING id", *args)
        await _pool.execute(q, *args)
        return None
    async with _lite.execute(sql, args) as c:
        lid = c.lastrowid
    await _lite.commit()
    return lid


async def update(sql, args=()):
    """Yozadi va ta'sirlangan qatorlar sonini qaytaradi."""
    if IS_PG:
        status = await _pool.execute(to_pg(sql), *args)   # masalan "UPDATE 1", "INSERT 0 1"
        return int(status.split()[-1])
    async with _lite.execute(sql, args) as c:
        rc = c.rowcount
    await _lite.commit()
    return rc


async def get_setting(key, default=None):
    r = await fetchone("SELECT value FROM settings WHERE key=?", (key,))
    return r["value"] if r else default


async def set_setting(key, value):
    await execute(
        "INSERT INTO settings(key,value) VALUES(?,?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))


async def is_admin(uid: int) -> bool:
    if uid in SUPER_ADMINS:
        return True
    return bool(await fetchone("SELECT 1 FROM admins WHERE id=?", (uid,)))


async def ensure_user(u) -> bool:
    """Foydalanuvchini ro'yxatga oladi/yangilaydi. Yangi bo'lsa True."""
    r = await fetchone("SELECT name, username FROM users WHERE id=?", (u.id,))
    if r is None:
        await execute("INSERT INTO users(id,username,name,joined_at) VALUES(?,?,?,?)",
                      (u.id, u.username, u.full_name, int(time.time())))
        return True
    if r["name"] != u.full_name or r["username"] != u.username:
        await execute("UPDATE users SET name=?, username=? WHERE id=?", (u.full_name, u.username, u.id))
    return False
