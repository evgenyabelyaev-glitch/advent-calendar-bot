import asyncio
import logging
from datetime import datetime, timedelta
from aiogram import Bot, Dispatcher
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web
from bot.config import Config, load_config
from bot.content import END_DAY, QUESTS, START_DAY, TARGET_MONTH
from bot.db import Database
from bot.handlers import build_router
from bot.keyboards import main_menu_kb


async def send_catchup_reminder_if_needed(bot: Bot, db: Database, config: Config) -> None:
    now = datetime.now(config.tz)
    day_key = now.strftime("%Y-%m-%d")
    is_active_day = (
        now.month == TARGET_MONTH
        and START_DAY <= now.day <= END_DAY
        and now.day in QUESTS
        and QUESTS[now.day].body.strip()
    )

    if now.hour < 9 or not is_active_day:
        return

    if await db.was_reminder_sent(day_key):
        return

    user_ids = await db.list_user_ids()
    for uid in user_ids:
        if uid == config.admin_id:
            continue
        try:
            await bot.send_message(
                uid,
                "Доброе утро! Пора получить задание дня и заработать баллы.",
                reply_markup=main_menu_kb(),
            )
        except Exception as exc:
            logging.warning("Не удалось отправить напоминание %s: %s", uid, exc)

    await db.mark_reminder_sent(day_key)


async def daily_reminder_loop(bot: Bot, db: Database, config: Config) -> None:
    while True:
        try:
            await send_catchup_reminder_if_needed(bot, db, config)
        except Exception as exc:
            logging.warning("Ошибка в цикле напоминаний: %s", exc)

        now = datetime.now(config.tz)
        next_minute = (now + timedelta(minutes=1)).replace(second=0, microsecond=0)
        sleep_seconds = max(1.0, (next_minute - now).total_seconds())
        await asyncio.sleep(sleep_seconds)


async def run_polling(bot: Bot, dp: Dispatcher) -> None:
    await bot.delete_webhook(drop_pending_updates=False)
    await dp.start_polling(bot)


async def run_webhook(
    bot: Bot,
    dp: Dispatcher,
    webhook_url: str,
    webhook_path: str,
    port: int,
) -> None:
    full_url = webhook_url.rstrip("/") + webhook_path

    async def on_startup() -> None:
        await bot.set_webhook(full_url)

    async def on_shutdown() -> None:
        await bot.delete_webhook()

    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)

    app = web.Application()
    setup_application(app, dp, bot=bot)
    SimpleRequestHandler(dispatcher=dp, bot=bot).register(app, path=webhook_path)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logging.info("Webhook запущен на %s", full_url)

    try:
        while True:
            await asyncio.sleep(3600)
    finally:
        await runner.cleanup()


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    config = load_config()

    dsn = config.database_url or config.db_path
    db = Database(dsn)
    await db.init()

    bot = Bot(token=config.bot_token)
    dp = Dispatcher()
    dp.include_router(build_router(config, db))

    reminder_task = asyncio.create_task(daily_reminder_loop(bot, db, config))

    try:
        if config.webhook_url:
            await run_webhook(bot, dp, config.webhook_url, config.webhook_path, config.port)
        else:
            await run_polling(bot, dp)
    finally:
        reminder_task.cancel()
        await asyncio.gather(reminder_task, return_exceptions=True)
        await db.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
