import hashlib
import os
from datetime import timedelta, timezone

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
SUPER_ADMINS = {int(x) for x in os.getenv("ADMINS", "").replace(" ", "").split(",") if x.isdigit()}
TZ = timezone(timedelta(hours=int(os.getenv("TZ_OFFSET", "5"))))

# Ma'lumotlar bazasi: DATABASE_URL berilsa Postgres, bo'lmasa SQLite fayl
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
DB_PATH = os.getenv("DB_PATH", "bot.db")

# Veb-server va Mini App
PORT = int(os.getenv("PORT", "8080"))
RENDER_URL = os.getenv("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
BASE_URL = (os.getenv("BASE_URL", "").strip() or RENDER_URL).rstrip("/")   # https://... (Mini App uchun shart)
USE_WEBHOOK = bool(RENDER_URL) or os.getenv("USE_WEBHOOK", "0") == "1"       # Render'da avtomatik webhook
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "").strip() or hashlib.sha256(BOT_TOKEN.encode()).hexdigest()[:32]
