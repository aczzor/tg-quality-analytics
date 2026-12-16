"""Admin-бот: /start, /chats, /history, /issues, /stats. Только для администраторов.

Все ответы отправляются ТОЛЬКО в личный чат администратора (п.3 замечаний
ревьюера): см. bot/responses.py. Если ЛС недоставлено — в группу не публикуем ничего.
"""
import asyncio
import logging
from datetime import datetime

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

from bot.analytics import build_stats, format_issues, format_stats, issues_filter_query
from bot.queries import format_history, history_query, list_chats
from bot.responses import reply_via_dm
from config import get_settings
from db.session import init_db, make_engine, make_sessionmaker

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("admin_bot")


def build_bot() -> tuple[Bot, Dispatcher]:
    s = get_settings()
    if not s.admin_bot_token:
        raise SystemExit("Заполните ADMIN_BOT_TOKEN в .env")
    allowed = set(s.admin_ids)
    dp = Dispatcher()

    def is_admin(message: Message) -> bool:
        return message.from_user is not None and message.from_user.id in allowed

    @dp.message(Command("start"), F.func(is_admin))
    async def cmd_start(message: Message) -> None:
        await reply_via_dm(
            message,
            "Admin-бот анализа качества коммуникаций.\n"
            "Команды:\n"
            "/chats — список отслеживаемых чатов\n"
            "/history [chat_id] [дд.мм.гггг-дд.мм.гггг] [автор_tg_id] [слово] — история\n"
            "/issues [severity] [тип] — распознанные проблемы\n"
            "/stats [chat_id] — сводные метрики качества",
        )

    @dp.message(Command("start"))
    async def cmd_start_denied(message: Message) -> None:
        # Не администратор — молча игнорируем (или короткий отказ в ЛС).
        await reply_via_dm(message, "Доступ только для администраторов.")

    @dp.message(Command("chats"), F.func(is_admin))
    async def cmd_chats(message: Message) -> None:
        async with session_factory() as session:
            chats = await list_chats(session)
            if not chats:
                text = "Чаты пока не добавлены. Добавьте коллектора в группу."
            else:
                lines = [f"• {c.tg_chat_id} — {c.title} ({c.type})" for c in chats]
                text = "Отслеживаемые чаты:\n" + "\n".join(lines)
        await reply_via_dm(message, text)

    @dp.message(Command("history"), F.func(is_admin))
    async def cmd_history(message: Message, command: CommandObject) -> None:
        args = (command.args or "").split()
        chat_id = int(args[0]) if args and args[0].lstrip("-").isdigit() else None
        date_from = date_to = None
        if len(args) > 1 and "-" in args[1]:
            try:
                d1, d2 = args[1].split("-")
                date_from = datetime.strptime(d1, "%d.%m.%Y")
                date_to = datetime.strptime(d2, "%d.%m.%Y").replace(hour=23, minute=59)
            except ValueError:
                pass
        author = int(args[2]) if len(args) > 2 and args[2].lstrip("-").isdigit() else None
        keyword = args[3] if len(args) > 3 else None
        async with session_factory() as session:
            stmt = history_query(chat_id, author, date_from, date_to, keyword)
            text = await format_history(session, stmt)
        await reply_via_dm(message, text[:4000] if len(text) > 4000 else text)

    @dp.message(Command("issues"), F.func(is_admin))
    async def cmd_issues(message: Message, command: CommandObject) -> None:
        args = (command.args or "").split()
        severity = args[0] if args and args[0] in ("high", "medium", "low") else None
        issue_type = args[1] if len(args) > 1 else (args[0] if args and severity is None else None)
        async with session_factory() as session:
            stmt = issues_filter_query(severity=severity, issue_type=issue_type, limit=30)
            text = await format_issues(session, stmt)
        await reply_via_dm(message, text[:4000])

    @dp.message(Command("stats"), F.func(is_admin))
    async def cmd_stats(message: Message, command: CommandObject) -> None:
        args = (command.args or "").split()
        chat_id = int(args[0]) if args and args[0].lstrip("-").isdigit() else None
        async with session_factory() as session:
            stats = await build_stats(session, chat_id)
        await reply_via_dm(message, format_stats(stats))

    return Bot(token=s.admin_bot_token), dp


async def main() -> None:
    await init_db()
    engine = make_engine()
    global session_factory  # noqa: PLW0603 — простой скоуп для хендлеров
    session_factory = make_sessionmaker(engine)
    bot, dp = build_bot()
    logger.info("Admin-бот запущен.")
    await dp.start_polling(bot)
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
