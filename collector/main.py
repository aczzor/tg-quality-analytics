"""Точка входа Collector'а: live-подписка на сообщения и backfill истории.

Запуск:
    python -m collector.main

Первый запуск запросит код подтверждения Telegram (отправится в аккаунт) и создаст
файл сессии collector.session. Дальнейшие запуски — без интерактива.
"""
import asyncio
import logging

from telethon import TelegramClient, events

from collector.store import apply_edit, save_message, upsert_chat, upsert_user
from config import get_settings
from db.session import init_db, make_engine, make_sessionmaker

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("collector")


def build_client() -> TelegramClient:
    s = get_settings()
    if not s.telegram_api_id or not s.telegram_api_hash:
        raise SystemExit("Заполните TELEGRAM_API_ID и TELEGRAM_API_HASH в .env")
    return TelegramClient("collector.session", s.telegram_api_id, s.telegram_api_hash)


async def backfill_history(client: TelegramClient, session_factory) -> int:
    """Догружает историю всех диалогов. Возвращает число сохранённых сообщений."""
    s = get_settings()
    saved_total = 0
    async with session_factory() as session:
        dialogs = await client.get_dialogs()
        for dialog in dialogs:
            chat = await upsert_chat(session, dialog)
            count = 0
            async for msg in client.iter_messages(dialog.entity, limit=s.backfill_limit or None):
                sender = await upsert_user(session, await msg.get_sender())
                if await save_message(session, chat, sender, msg):
                    count += 1
                if count % 100 == 0:
                    await session.commit()
            await session.commit()
            saved_total += count
            logger.info("Backfill %r: +%d сообщений", chat.title, count)
    return saved_total


async def run_live(client: TelegramClient, session_factory) -> None:
    @client.on(events.NewMessage())
    async def on_new_message(event: events.NewMessage.Event) -> None:
        msg = event.message
        async with session_factory() as session:
            dialog = await event.get_chat()
            chat = await upsert_chat(session, dialog)
            sender = await upsert_user(session, await msg.get_sender())
            saved = await save_message(session, chat, sender, msg)
            await session.commit()
            if saved:
                logger.info("Новое сообщение в %r (id=%s)", chat.title, msg.id)

    @client.on(events.MessageEdited())
    async def on_message_edited(event: events.MessageEdited.Event) -> None:
        """П.2 (замечание ревьюера): пользователь мог изменить сохранённое сообщение."""
        msg = event.message
        async with session_factory() as session:
            dialog = await event.get_chat()
            chat = await upsert_chat(session, dialog)
            changed = await apply_edit(session, chat, msg)
            await session.commit()
            if changed:
                logger.info("Правка сообщения в %r (id=%s) применена", chat.title, msg.id)

    logger.info("Live-режим запущен, ожидаю сообщения…")
    await client.run_until_disconnected()


async def main() -> None:
    s = get_settings()
    await init_db()
    engine = make_engine()
    session_factory = make_sessionmaker(engine)
    client = build_client()
    await client.start(phone=s.telegram_phone or None)

    if s.collector_mode in ("backfill", "both"):
        total = await backfill_history(client, session_factory)
        logger.info("Backfill завершён: сохранено %d новых сообщений", total)
    if s.collector_mode in ("live", "both"):
        await run_live(client, session_factory)

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
