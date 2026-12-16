"""Коллектор на Bot API (aiogram) — отдельный бот, собирающий сообщения из групп.

Работает на ОТДЕЛЬНОМ токене (COLLECTOR_BOT_TOKEN), отличном от админ-бота:
Telegram отдаёт обновления (getUpdates) только одному процессу на токен, поэтому
один бот не может одновременно собирать сообщения и обслуживать команды.

Ограничения по сравнению с MTProto-версией:
- видит только сообщения, пришедшие ПОСЛЕ добавления бота в чат (история недоступна);
- в группах сообщения ботов по умолчанию скрыты privacy mode — он должен быть
  отключён у бота в @BotFather (/mybots → Bot Settings → Group Privacy → Turn off),
  либо бот должен быть админом чата.

Запуск:
    python -m collector.bot_fallback

Использует ту же схему БД и функции сохранения, что и MTProto-коллектор,
поэтому переход на MTProto позже пройдёт без смены схемы.
"""
import asyncio
import logging

from aiogram import Bot, Dispatcher, F
from aiogram.types import Message
from sqlalchemy import select

from collector.store import save_message, upsert_chat, upsert_user
from config import get_settings
from db.models import Chat
from db.session import init_db, make_engine, make_sessionmaker

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("collector.bot_fallback")


async def get_or_create_chat(session, chat_data) -> Chat:
    """Для Bot API chat-объекты приходят из сообщения (нет dialog)."""
    tg_chat_id = chat_data.id
    res = await session.execute(select(Chat).where(Chat.tg_chat_id == tg_chat_id))
    chat = res.scalar_one_or_none()
    if chat is None:
        chat = Chat(
            tg_chat_id=tg_chat_id,
            title=chat_data.title or chat_data.full_name or "",
            type="channel" if chat_data.type == "channel" else ("private" if chat_data.type == "private" else "group"),
        )
        session.add(chat)
        await session.flush()
        logger.info("Добавлен чат: id=%s title=%r", tg_chat_id, chat.title)
    return chat


class SenderAdapter:
    """Адаптер: объект пользователя Bot API → интерфейс, ожидаемый upsert_user."""

    def __init__(self, user):
        self.id = user.id
        self.first_name = user.first_name or ""
        self.last_name = user.last_name or ""
        self.username = user.username or ""
        self.bot = user.is_bot


class MsgAdapter:
    """Адаптер: сообщение Bot API → интерфейс, ожидаемый save_message."""

    def __init__(self, message: Message):
        self.id = message.message_id
        self.text = message.text or message.caption or ""
        self.caption = ""
        self.action = None  # сервисные сообщения Bot API фильтруем отдельно
        self.date = message.date
        # Bot API отдаёт edit_date только для edited_message-апдейтов; в обычном
        # новом сообщении поля нет. save_message/apply_edit ожидают атрибут всегда.
        self.edit_date = getattr(message, "edit_date", None)
        self.reply_to_msg_id = None
        if message.reply_to_message is not None:
            self.reply_to_msg_id = message.reply_to_message.message_id
        # Имитируем объект reply_to Telethon: у него есть reply_to_msg_id
        self.reply_to = None
        if self.reply_to_msg_id is not None:
            self.reply_to = _FakeReply(self.reply_to_msg_id)


class _FakeReply:
    """Минимальная заглушка Telethon-reply_to для save_message."""

    def __init__(self, reply_to_msg_id: int):
        self.reply_to_msg_id = reply_to_msg_id


async def handle_message(message: Message, session_factory) -> None:
    # Сервисные сообщения (вход в чат, закрепление) пропускаем
    if message.text is None and message.caption is None:
        return
    async with session_factory() as session:
        try:
            chat = await get_or_create_chat(session, message.chat)
            sender = None
            if message.from_user is not None:
                sender = await upsert_user(session, SenderAdapter(message.from_user))
            saved = await save_message(session, chat, sender, MsgAdapter(message))
            await session.commit()
            if saved:
                logger.info("Новое сообщение в %r (id=%s)", chat.title, message.message_id)
        except Exception:
            # Одно проблемное сообщение не должно ронять коллектор и терять чат
            await session.rollback()
            logger.exception("Не удалось сохранить сообщение id=%s", message.message_id)


async def main() -> None:
    s = get_settings()
    # Коллектор должен работать на ОТДЕЛЬНОМ боте: иначе он «съест» обновления
    # админ-бота (Telegram отдаёт getUpdates только одному процессу на токен).
    if not s.collector_bot_token:
        raise SystemExit(
            "Заполните COLLECTOR_BOT_TOKEN в .env — токен ОТДЕЛЬНОГО бота от @BotFather.\n"
            "Использовать тот же токен, что у админ-бота, нельзя: команды бота перестанут работать.\n"
            "Не забудьте выключить privacy mode у этого бота: /mybots → Bot Settings → Group Privacy → Turn off"
        )
    if s.collector_bot_token == s.admin_bot_token:
        raise SystemExit(
            "COLLECTOR_BOT_TOKEN совпадает с ADMIN_BOT_TOKEN. Создайте отдельного бота "
            "в @BotFather для сбора сообщений."
        )
    await init_db()
    engine = make_engine()
    session_factory = make_sessionmaker(engine)

    bot = Bot(token=s.collector_bot_token)
    dp = Dispatcher()

    @dp.message(F.text | F.caption)
    async def on_message(message: Message) -> None:
        await handle_message(message, session_factory)

    me = await bot.me()
    logger.info("Коллектор запущен как @%s (только новые сообщения).", me.username)
    await dp.start_polling(bot)
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
