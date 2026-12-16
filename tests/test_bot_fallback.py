"""Тесты адаптера Bot API → интерфейс save_message (регрессия бага edit_date)."""
from datetime import datetime, timezone

from collector.bot_fallback import MsgAdapter, SenderAdapter
from db.models import Message, User
from sqlalchemy import select
from collector.store import save_message, upsert_chat, upsert_user


class FakeChat:
    def __init__(self, id_, title, type_="supergroup"):
        self.id = id_
        self.title = title
        self.full_name = title
        self.type = type_


class FakeBotUser:
    def __init__(self, id_, first="Иван", last="Петров", username="ivan", is_bot=False):
        self.id = id_
        self.first_name = first
        self.last_name = last
        self.username = username
        self.is_bot = is_bot


class FakeTgMessage:
    """Имитация aiogram Message: у обычного сообщения НЕТ поля edit_date."""

    def __init__(self, message_id, text, chat, from_user, reply_to_message=None):
        self.message_id = message_id
        self.text = text
        self.caption = None
        self.date = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
        self.chat = chat
        self.from_user = from_user
        self.reply_to_message = reply_to_message


async def test_msg_adapter_has_edit_date(session_factory, db_ready):
    """Регрессия: MsgAdapter должен отдавать edit_date, иначе save_message падает."""
    chat_obj = FakeChat(-100500, "Рабочая группа")
    user_obj = FakeBotUser(777)
    tg = FakeTgMessage(10, "Привет, коллеги!", chat_obj, user_obj)

    adapter = MsgAdapter(tg)
    assert adapter.edit_date is None
    assert adapter.text == "Привет, коллеги!"
    assert adapter.id == 10

    async with session_factory() as s:
        chat = await upsert_chat(s, chat_obj)
        user = await upsert_user(s, SenderAdapter(user_obj))
        assert await save_message(s, chat, user, adapter) is True
        await s.commit()

    async with session_factory() as s:
        stored = (await s.execute(select(Message))).scalar_one()
        assert stored.text == "Привет, коллеги!"
        assert stored.edited_at is None


async def test_msg_adapter_reply(session_factory, db_ready):
    parent = FakeTgMessage(5, "Исходное", FakeChat(-100501, "Чат"), FakeBotUser(1))
    reply = FakeTgMessage(6, "Ответ", FakeChat(-100501, "Чат"), FakeBotUser(2), reply_to_message=parent)
    adapter = MsgAdapter(reply)
    assert adapter.reply_to is not None
    assert adapter.reply_to.reply_to_msg_id == 5
