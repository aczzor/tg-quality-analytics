"""Сквозная проверка: демо-данные → пайплайн → команды бота (без Telegram).

Запуск: python demo_check.py
"""
import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text

from bot.analytics import build_stats, format_issues, format_stats, issues_filter_query
from bot.queries import format_history, history_query
from db.models import Chat, Message, User
from db.session import init_db, make_engine, make_sessionmaker
from pipeline.runner import run_once

T0 = datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)


async def seed(factory):
    async with factory() as s:
        await s.execute(text("TRUNCATE message_revisions, analyses, issues, messages, users, chats RESTART IDENTITY CASCADE"))
        chat = Chat(tg_chat_id=-1001234567890, title="Команда поддержки", type="group")
        s.add(chat)
        await s.flush()
        alice = User(tg_user_id=501, display_name="Алиса (клиент)")
        bob = User(tg_user_id=502, display_name="Боб (менеджер)")
        s.add_all([alice, bob])
        await s.flush()
        demo = [
            (alice, "Добрый день! Подскажите, когда будет готова заявка №42?", 0),
            (bob, "Здравствуйте! Проверю и отвечу через час, спасибо", 3),
            (alice, "Когда ответите? Прошло уже очень много времени", 70),
            (bob, "Заткнись, я занят, дурак", 190),  # ответ лишь через 2 часа — slow_response
            (alice, "Это неприемлемо. Прошу передать руководителю.", 200),
            (bob, "Извините за резкость, сейчас всё передам.", 205),
            (alice, "Какой срок решения по моей заявке? Она критична для нас.", 300),
            # на последний вопрос ответа нет вовсе — unanswered_question
        ]
        for i, (user, txt_, mins) in enumerate(demo, start=1):
            s.add(Message(chat_id=chat.id, sender_id=user.id, tg_message_id=i,
                          text=txt_, sent_at=T0 + timedelta(minutes=mins)))
        await s.commit()


async def main():
    await init_db()
    engine = make_engine()
    factory = make_sessionmaker(engine)
    await seed(factory)
    print("== Пайплайн ==")
    created = await run_once(factory)
    print("Создано issues:", created)

    async with factory() as s:
        print("\n== /history ==")
        print(await format_history(s, history_query(limit=10)))
        print("\n== /issues ==")
        print(await format_issues(s, issues_filter_query(limit=10)))
        print("\n== /stats ==")
        print(format_stats(await build_stats(s)))
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
