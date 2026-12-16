"""Сборка спринтов 5: запросы для /issues, /stats и алертов."""
from datetime import datetime

from sqlalchemy import Float, Select, and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Analysis, Chat, Issue, Message, User

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def issues_filter_query(
    severity: str | None = None,
    issue_type: str | None = None,
    chat_id: int | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    limit: int = 50,
) -> Select:
    stmt = (
        select(Issue, Message, Chat, User)
        .join(Message, Issue.message_id == Message.id)
        .join(Chat, Message.chat_id == Chat.id)
        .outerjoin(User, Message.sender_id == User.id)
        .order_by(Issue.created_at.desc())
        .limit(limit)
    )
    conds = []
    if severity:
        conds.append(Issue.severity == severity)
    if issue_type:
        conds.append(Issue.issue_type == issue_type)
    if chat_id is not None:
        conds.append(Chat.tg_chat_id == chat_id)
    if date_from is not None:
        conds.append(Message.sent_at >= date_from)
    if date_to is not None:
        conds.append(Message.sent_at <= date_to)
    if conds:
        stmt = stmt.where(and_(*conds))
    return stmt


async def format_issues(session: AsyncSession, stmt: Select) -> str:
    rows = (await session.execute(stmt)).all()
    if not rows:
        return "Проблем не найдено по заданным фильтрам."
    lines = ["Проблемы качества:"]
    # Проблемы скорости ответа привязаны к вопросу, но относятся к коммуникации:
    # в пояснении явно пишем, что это задержка ответа (а не «проблема автора вопроса»).
    timing_types = {"slow_response", "unanswered_question"}
    for issue, msg, chat, user in rows:
        who = user.display_name if user else "?"
        when = msg.sent_at.strftime("%d.%m %H:%M")
        icon = {"high": "🔴", "medium": "🟠", "low": "🟡"}.get(issue.severity, "•")
        if issue.issue_type in timing_types:
            label = "вопрос остался без ответа" if issue.issue_type == "unanswered_question" else "медленный ответ"
            lines.append(
                f"{icon} [{issue.severity}] {label} — {chat.title} ({when})\n"
                f"    Вопрос: «{issue.excerpt[:140]}»"
            )
        else:
            lines.append(
                f"{icon} [{issue.severity}] {issue.issue_type} — {chat.title} / {who} ({when})\n"
                f"    «{issue.excerpt[:140]}»"
            )
    return "\n".join(lines)


async def build_stats(session: AsyncSession, chat_id: int | None = None) -> dict:
    """Сводные метрики: сообщения, вопросы, токсичность, вежливость, проблемы."""
    msg_q = select(func.count(Message.id))
    if chat_id is not None:
        msg_q = msg_q.join(Chat, Message.chat_id == Chat.id).where(Chat.tg_chat_id == chat_id)
    total_messages = (await session.execute(msg_q)).scalar_one()

    issue_q = (
        select(Issue.severity, func.count(Issue.id))
        .group_by(Issue.severity)
    )
    if chat_id is not None:
        issue_q = issue_q.join(Message, Issue.message_id == Message.id).join(
            Chat, Message.chat_id == Chat.id
        ).where(Chat.tg_chat_id == chat_id)
    by_sev = {sev: cnt for sev, cnt in (await session.execute(issue_q)).all()}

    # Средняя вежливость по LLM-вердиктам (только если они есть в базе)
    verdicts = (
        await session.execute(select(Analysis.llm_verdict).where(Analysis.llm_verdict.isnot(None)))
    ).scalars().all()
    pol_values = [
        float(v["politeness"])
        for v in verdicts
        if isinstance(v, dict) and v.get("politeness") is not None
    ]
    avg_politeness = sum(pol_values) / len(pol_values) if pol_values else None

    # Распределение типов проблем
    type_q = select(Issue.issue_type, func.count(Issue.id)).group_by(Issue.issue_type)
    if chat_id is not None:
        type_q = type_q.join(Message, Issue.message_id == Message.id).join(
            Chat, Message.chat_id == Chat.id
        ).where(Chat.tg_chat_id == chat_id)
    by_type = {t: c for t, c in (await session.execute(type_q)).all()}

    return {
        "messages": total_messages,
        "issues_by_severity": by_sev,
        "issues_by_type": by_type,
        "avg_politeness": round(avg_politeness, 2) if avg_politeness is not None else None,
    }


def format_stats(stats: dict) -> str:
    sev = stats["issues_by_severity"]
    lines = [
        "📊 Статистика качества коммуникаций",
        f"Сообщений в базе: {stats['messages']}",
        f"Проблем: высоких 🔴 {sev.get('high', 0)}, средних 🟠 {sev.get('medium', 0)}, низких 🟡 {sev.get('low', 0)}",
    ]
    if stats["issues_by_type"]:
        lines.append("По типам: " + ", ".join(f"{k}={v}" for k, v in stats["issues_by_type"].items()))
    if stats["avg_politeness"] is not None:
        lines.append(f"Средняя вежливость (LLM): {stats['avg_politeness']}")
    else:
        lines.append("LLM-оценка отключена (нет кредов Yandex Cloud).")
    return "\n".join(lines)


async def send_critical_alerts(bot, session: AsyncSession, admin_ids: list[int]) -> int:
    """Рассылает администраторам новые high-проблемы. Возвращает число алертов."""
    rows = (
        await session.execute(
            issues_filter_query(severity="high", limit=20)
        )
    ).all()
    sent = 0
    for issue, msg, chat, user in rows:
        who = user.display_name if user else "?"
        text = (
            "⚠️ Критичная проблема качества\n"
            f"Чат: {chat.title}\n"
            f"Тип: {issue.issue_type}\n"
            f"Автор: {who}\n"
            f"Текст: «{issue.excerpt[:200]}»"
        )
        for admin_id in admin_ids:
            try:
                await bot.send_message(admin_id, text)
                sent += 1
            except Exception:
                pass
    return sent
