"""Периодическая рассылка алертов администраторам о критичных проблемах (спринт 5)."""
import argparse
import asyncio
import logging

from aiogram import Bot

from bot.analytics import send_critical_alerts
from config import get_settings
from db.session import init_db, make_engine, make_sessionmaker

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("alerts")


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--loop", action="store_true", help="периодический режим")
    parser.add_argument("--interval", type=int, default=300, help="интервал опроса, сек")
    args = parser.parse_args()

    s = get_settings()
    if not s.admin_bot_token or not s.admin_ids:
        raise SystemExit("Нужны ADMIN_BOT_TOKEN и ADMIN_TG_IDS в .env")

    await init_db()
    engine = make_engine()
    session_factory = make_sessionmaker(engine)
    bot = Bot(token=s.admin_bot_token)

    async def one_pass() -> None:
        async with session_factory() as session:
            sent = await send_critical_alerts(bot, session, s.admin_ids)
            logger.info("Отправлено алертов: %d", sent)

    if args.loop:
        while True:
            await one_pass()
            await asyncio.sleep(args.interval)
    else:
        await one_pass()

    await bot.session.close()
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
