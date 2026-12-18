"""Admin paneldan boshqariladigan sozlamalar.

Bazada (settings jadvali) saqlanadi va xotirada keshlanadi. Bot, Web App va admin panel
bir xil jarayonda ishlagani uchun o'zgarish darhol hammaga ko'rinadi.
"""
import sqlite3

from dbpath import DB_PATH

# (kalit, nomi, guruh, standart holat). «Tizim» guruhidagi maintenance: yoqilsa — texnik rejim.
G_MAIN, G_BONUS, G_SYS = "Asosiy menyu tugmalari", "Bonus menyu tugmalari", "Tizim"
FEATURES = [
    ("battle", "⚔️ Battle yaratish", G_MAIN, True),
    ("contest", "🏆 Konkurs yaratish", G_MAIN, True),
    ("my_battles", "📋 Mening battlelarim", G_MAIN, True),
    ("my_contests", "🗂 Mening konkurslarim", G_MAIN, True),
    ("profile", "👤 Profil", G_MAIN, True),
    ("lang", "🌐 Til", G_MAIN, True),
    ("support", "💬 Murojaat", G_MAIN, True),
    ("guide", "📖 Qo'llanma", G_MAIN, True),
    ("menu", "🎁 Bonus menyu", G_MAIN, True),
    ("top", "🏅 Reyting (top-10)", G_MAIN, True),
    ("quiz", "❓ Kunlik viktorina", G_BONUS, True),
    ("daily", "🎁 Kunlik bonus", G_BONUS, True),
    ("spin", "🎰 Omad o'yini", G_BONUS, True),
    ("shop", "🛒 Ball do'koni", G_BONUS, True),
    ("promo", "🎟 Promokod", G_BONUS, True),
    ("share", "🔗 Do'stlarga ulashish", G_BONUS, True),
    ("referral", "👥 Do'st taklif qilganda ball berish", G_SYS, True),
    ("maintenance", "🛠 Texnik rejim (bot to'xtatilgan)", G_SYS, False),
]
DEFAULTS = {k: d for k, _, _, d in FEATURES}
BUTTON_KEYS = [k for k, _, g, _ in FEATURES if g in (G_MAIN, G_BONUS)]

# kalit: (standart, eng kam, eng ko'p, nomi)
NUMS = {
    "daily_min": (5, 0, 100000, "Kunlik bonus: eng kam ball"),
    "daily_max": (25, 0, 100000, "Kunlik bonus: eng ko'p ball"),
    "ref_bonus": (20, 0, 100000, "Do'st taklif qilganda ball"),
    "quiz_reward": (10, 0, 100000, "Viktorina: to'g'ri javob uchun ball"),
    "streak_step": (3, 0, 1000, "Seriya: har keyingi kun uchun qo'shimcha ball (6 kungacha)"),
    "streak_week": (50, 0, 100000, "Seriya: 7 kunlik sovg'a (har 7-kunda)"),
    "spin_base": (5, 0, 100000, "Omad o'yini: oddiy natija uchun ball"),
    "spin_win": (40, 0, 100000, "Omad o'yini: 3 ta bir xil uchun ball"),
    "spin_jackpot": (150, 0, 100000, "Omad o'yini: JACKPOT (777) uchun ball"),
}

_cache: dict = {}


def _conn():
    c = sqlite3.connect(DB_PATH, timeout=10)
    c.execute("CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT)")
    return c


def _load():
    try:
        c = _conn()
        _cache.update({k: v for k, v in c.execute("SELECT key, value FROM settings")})
        c.commit()
        c.close()
    except Exception:
        pass


_load()


def get(key, default=None):
    return _cache.get(key, default)


def set(key, value):
    value = str(value)
    c = _conn()
    c.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", (key, value))
    c.commit()
    c.close()
    _cache[key] = value


def delete(key):
    c = _conn()
    c.execute("DELETE FROM settings WHERE key=?", (key,))
    c.commit()
    c.close()
    _cache.pop(key, None)


def is_on(key) -> bool:
    v = _cache.get(key)
    if v is None:
        return DEFAULTS.get(key, True)
    return v == "1"


def num(key) -> int:
    default = NUMS[key][0]
    try:
        return int(_cache.get(key, default))
    except (TypeError, ValueError):
        return default


def features() -> dict:
    """Web App uchun: {kalit: yoqilgan_mi} (faqat tugmalar va referral)."""
    return {k: is_on(k) for k in BUTTON_KEYS + ["referral"]}
