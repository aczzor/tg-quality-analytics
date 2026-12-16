"""Запросы к БД для команд админ-бота."""
from datetime import datetime

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Chat, Issue, Message, User


def history_query(
    chat_id: int | None = None,
    user_tg_id: int | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    keyword: str | None = None,
    limit: int = 200,
) -> Select:
    """Собирает фильтруемый запрос истории сообщений."""
    stmt = (
        select(Message, Chat, User)
        .join(Chat, Message.chat_id == Chat.id)
        .outerjoin(User, Message.sender_id == User.id)
        .order_by(Message.sent_at)
        .limit(limit)
    )
    conds = []
    if chat_id is not None:
        conds.append(Chat.tg_chat_id == chat_id)
    if user_tg_id is not None:
        conds.append(User.tg_user_id == user_tg_id)
    if date_from is not None:
        conds.append(Message.sent_at >= date_from)
    if date_to is not None:
        conds.append(Message.sent_at <= date_to)
    if keyword:
        kw = f"%{keyword.lower()}%"
        conds.append(or_(func.lower(Message.text).like(kw), func.lower(Message.text).like(kw)))
    if conds:
        stmt = stmt.where(and_(*conds))
    return stmt


async def list_chats(session: AsyncSession) -> list[Chat]:
    res = await session.execute(select(Chat).order_by(Chat.title))
    return list(res.scalars())


async def format_history(session: AsyncSession, stmt: Select) -> str:
    """Форматирует историю в текст для отправки администратору."""
    res = await session.execute(stmt)
    rows = res.all()
    if not rows:
        return "Ничего не найдено по заданным фильтрам."
    lines = []
    for msg, chat, user in rows:
        who = user.display_name if user else "неизвестный"
        when = msg.sent_at.strftime("%d.%m %H:%M")
        edited = " (изменено)" if msg.edited_at else ""
        text = (msg.text or "[без текста]").replace("\n", " ")
        if len(text) > 120:
            text = text[:117] + "…"
        lines.append(f"[{when}] {chat.title} / {who}{edited}: {text}")
    return "\n".join(lines)


def issues_query(
    severity: str | None = None,
    issue_type: str | None = None,
    limit: int = 100,
) -> Select:
    stmt = (
        select(Issue, Message, Chat)
        .join(Message, Issue.message_id == Message.id)
        .join(Chat, Message.chat_id == Chat.id)
        .order_by(Issue.created_at.desc())
        .limit(limit)
    )
    conds = []
    if severity:
        conds.append(Issue.severity == severity)
    if issue_type:
        conds.append(Issue.issue_type == issue_type)
    if conds:
        stmt = stmt.where(and_(*conds))
    return stmt
