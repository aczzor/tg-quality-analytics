"""Тесты сохранения сообщений: дедупликация и обработка правок (спринт 1–2)."""
from collector.store import apply_edit, save_message, upsert_chat, upsert_user
from db.models import Chat, Message, MessageRevision, User
from sqlalchemy import select


class FakeDialog:
    def __init__(self, id_, name, is_channel=False):
        self.id = id_
        self.name = name
        self.is_channel = is_channel


class FakeUser:
    def __init__(self, id_, first_name="", last_name="", username="", bot=False):
        self.id = id_
        self.first_name = first_name
        self.last_name = last_name
        self.username = username
        self.bot = bot


class FakeMsg:
    def __init__(self, id_, text, dt, reply_to=None, edit_date=None, action=None):
        self.id = id_
        self.text = text
        self.caption = None
        self.date = dt
        self.reply_to = reply_to
        self.edit_date = edit_date
        self.action = action


class FakeReply:
    def __init__(self, reply_to_msg_id):
        self.reply_to_msg_id = reply_to_msg_id


async def test_dedup_and_edit(session_factory, db_ready):
    async with session_factory() as s:
        chat = await upsert_chat(s, FakeDialog(111, "Тестовый чат"))
        user = await upsert_user(s, FakeUser(42, "Иван", "Петров"))
        await s.commit()

        msg = FakeMsg(1, "Исходный текст", __import__("datetime").datetime.now())
        assert await save_message(s, chat, user, msg) is True
        # Повторное сохранение — дубликат
        assert await save_message(s, chat, user, msg) is False
        await s.commit()

        # Правка: текст обновился, история сохранена
        edited = FakeMsg(
            1,
            "Исправленный текст",
            msg.date,
            edit_date=__import__("datetime").datetime.now(),
        )
        assert await apply_edit(s, chat, edited) is True
        await s.commit()

    async with session_factory() as s:
        res = await s.execute(select(Message).where(Message.tg_message_id == 1))
        stored = res.scalar_one()
        assert stored.text == "Исправленный текст"
        assert stored.edited_at is not None
        revs = (await s.execute(select(MessageRevision))).scalars().all()
        assert len(revs) == 1
        assert revs[0].old_text == "Исходный текст"


async def test_bots_not_saved_as_users(session_factory, db_ready):
    async with session_factory() as s:
        assert await upsert_user(s, FakeUser(1, "Bot", bot=True)) is None
