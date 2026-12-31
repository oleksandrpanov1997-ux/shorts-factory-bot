from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from config import get_settings
from handlers import setup_routers
from worker import JobQueue

logger = logging.getLogger(__name__)


async def main() -> None:
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    if not settings.bot_token.strip():
        raise SystemExit("BOT_TOKEN is required to start the Telegram bot")

    settings.work_dir.mkdir(parents=True, exist_ok=True)
    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    queue = JobQueue(bot, settings)
    dispatcher = Dispatcher()
    dispatcher["job_queue"] = queue
    dispatcher.include_router(setup_routers())

    queue.start()
    logger.info("bot started")
    try:
        await dispatcher.start_polling(bot)
    finally:
        await queue.stop()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
