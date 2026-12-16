"""Сохранение сообщений Telethon в БД с дедупликацией."""
import logging

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from telethon.tl.custom.message import Message as TgMessage

from db.models import Chat, Message, MessageRevision, User
from db.session import AsyncSession

logger = logging.getLogger(__name__)


async def upsert_chat(session: AsyncSession, dialog) -> Chat:
    """Создаёт/обновляет запись чата по объекту dialog Telethon."""
    tg_chat_id = dialog.id
    res = await session.execute(select(Chat).where(Chat.tg_chat_id == tg_chat_id))
    chat = res.scalar_one_or_none()
    title = getattr(dialog, "name", "") or ""
    chat_type = "channel" if getattr(dialog, "is_channel", False) else "group"
    if chat is None:
        chat = Chat(tg_chat_id=tg_chat_id, title=title, type=chat_type)
        session.add(chat)
        await session.flush()
        logger.info("Добавлен чат: id=%s title=%r", tg_chat_id, title)
    elif chat.title != title:
        chat.title = title
    return chat


async def upsert_user(session: AsyncSession, sender) -> User | None:
    """Создаёт/обновляет запись пользователя."""
    if sender is None or not getattr(sender, "id", None):
        return None
    tg_user_id = sender.id
    res = await session.execute(select(User).where(User.tg_user_id == tg_user_id))
    user = res.scalar_one_or_none()
    if getattr(sender, "bot", False):
        return user  # ботов не сохраняем как участников
    name = " ".join(
        p for p in (getattr(sender, "first_name", ""), getattr(sender, "last_name", "")) if p
    ) or getattr(sender, "username", "") or str(tg_user_id)
    if user is None:
        user = User(tg_user_id=tg_user_id, display_name=name)
        session.add(user)
        await session.flush()
    elif user.display_name != name:
        user.display_name = name
    return user


async def save_message(session: AsyncSession, chat: Chat, sender: User | None, msg: TgMessage) -> bool:
    """Сохраняет сообщение. Возвращает True, если запись новая (не дубликат)."""
    text = msg.text or msg.caption or ""
    is_service = not text and msg.action is not None
    stmt = (
        pg_insert(Message)
        .values(
            chat_id=chat.id,
            sender_id=sender.id if sender else None,
            tg_message_id=msg.id,
            text=text,
            sent_at=msg.date,
            edited_at=msg.edit_date,
            reply_to_id=getattr(msg.reply_to, "reply_to_msg_id", None)
            if msg.reply_to is not None
            else None,
            is_service_msg=is_service,
        )
        .on_conflict_do_nothing(constraint="uq_message_per_chat")
        .returning(Message.id)
    )
    res = await session.execute(stmt)
    saved = res.scalar_one_or_none() is not None
    return saved


async def apply_edit(session: AsyncSession, chat: Chat, msg: TgMessage) -> bool:
    """Обрабатывает правку уже сохранённого сообщения (п.2 замечаний ревьюера).

    Предыдущая версия текста сохраняется в message_revisions, затем текст и
    edited_at обновляются. Возвращает True, если правка применена.
    """
    if msg.edit_date is None:
        return False
    res = await session.execute(
        select(Message).where(
            Message.chat_id == chat.id, Message.tg_message_id == msg.id
        )
    )
    stored = res.scalar_one_or_none()
    if stored is None:
        return False  # правка сообщения, которого нет в БД, — ничего не делаем
    new_text = msg.text or msg.caption or ""
    if stored.text != new_text:
        if stored.text:  # пустые версии (медиа-заглушки) в историю правок не пишем
            session.add(MessageRevision(message_id=stored.id, old_text=stored.text))
        stored.text = new_text
    stored.edited_at = msg.edit_date
    return True
