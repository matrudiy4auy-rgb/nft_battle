import asyncio
import logging

from aiogram import BaseMiddleware, Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import CallbackQuery
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web

import db
import emojis
import h_admin
import h_battle
import h_user
import webapp
from config import BASE_URL, BOT_TOKEN, DATABASE_URL, DB_PATH, PORT, USE_WEBHOOK, WEBHOOK_SECRET


class Guard(BaseMiddleware):
    """Foydalanuvchini ro'yxatga oladi, ban va texnik rejimni tekshiradi."""

    async def __call__(self, handler, event, data):
        u = data.get("event_from_user")
        if u is None or u.is_bot:
            return await handler(event, data)
        data["new_user"] = await db.ensure_user(u)
        if not await db.is_admin(u.id):
            row = await db.fetchone("SELECT banned FROM users WHERE id=?", (u.id,))
            text = None
            if row and row["banned"]:
                text = "🚫 Siz bloklangansiz."
            elif (await db.get_setting("maint", "0")) == "1":
                text = "🛠 Bot vaqtincha texnik ishlar rejimida. Keyinroq urinib ko'ring."
            if text:
                if isinstance(event, CallbackQuery):
                    await event.answer(text, show_alert=True)
                else:
                    await event.answer(text)
                return None
        return await handler(event, data)


async def main():
    if not BOT_TOKEN:
        raise SystemExit("BOT_TOKEN topilmadi. .env faylini to'ldiring (.env.example ga qarang).")
    if USE_WEBHOOK and not BASE_URL:
        raise SystemExit("Webhook rejimi uchun BASE_URL (https://...) kerak.")
    logging.basicConfig(level=logging.INFO)
    await db.init(DB_PATH, DATABASE_URL)
    logging.info("Baza: %s", "PostgreSQL" if db.IS_PG else f"SQLite ({DB_PATH})")
    await emojis.load()

    bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML, link_preview_is_disabled=True))
    bot.session.middleware(emojis.PremiumFallback())

    dp = Dispatcher(storage=MemoryStorage())
    dp.message.outer_middleware(Guard())
    dp.callback_query.outer_middleware(Guard())
    # Tartib muhim: /start, /cancel avval; admin FSM; keyin battle FSM
    dp.include_router(h_user.router)
    dp.include_router(h_admin.router)
    dp.include_router(h_battle.router)
    allowed = dp.resolve_used_update_types()

    app = webapp.make_app(bot)           # /health, /admin-app, /api/*
    if USE_WEBHOOK:
        SimpleRequestHandler(dispatcher=dp, bot=bot, secret_token=WEBHOOK_SECRET).register(app, path="/webhook")
        setup_application(app, dp, bot=bot)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()
    logging.info("Veb-server: port %s", PORT)

    ticker = asyncio.create_task(h_battle.ticker(bot))
    try:
        if USE_WEBHOOK:
            await bot.set_webhook(f"{BASE_URL}/webhook", secret_token=WEBHOOK_SECRET, allowed_updates=allowed)
            logging.info("Webhook: %s/webhook", BASE_URL)
            await asyncio.Event().wait()
        else:
            await bot.delete_webhook(drop_pending_updates=False)
            await dp.start_polling(bot, allowed_updates=allowed)
    finally:
        ticker.cancel()
        await runner.cleanup()
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
