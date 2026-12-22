import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web
from bot.config import load_config
from bot.db import Database
from bot.handlers import build_router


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

    try:
        if config.webhook_url:
            await run_webhook(bot, dp, config.webhook_url, config.webhook_path, config.port)
        else:
            await run_polling(bot, dp)
    finally:
        await db.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
