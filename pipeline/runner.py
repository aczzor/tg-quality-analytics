"""Пайплайн анализа качества.

Двухэтапный процесс:
1. Правила (детерминированные метрики) — pipeline/rules.py.
2. YandexGPT (если креды заданы) — pipeline/llm.py.

Результаты: analyses (metrics_json, llm_verdict) и issues (найденные проблемы).

CLI:
    python -m pipeline.runner            # обработать новые сообщения, выйти
    python -m pipeline.runner --loop     # периодический режим
"""
from __future__ import annotations

import argparse
import asyncio
import logging
from dataclasses import asdict
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from db.models import Analysis, Chat, Issue, Message, User
from db.session import init_db, make_engine, make_sessionmaker
from pipeline.llm import PROMPT_VERSION, LlmDisabled, analyze_transcript
from pipeline.rules import (
    MessageView,
    RuleFinding,
    check_message,
    dialog_metrics,
    response_times,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("pipeline")


def to_view(msg: Message, user: User | None) -> MessageView:
    return MessageView(
        tg_message_id=msg.tg_message_id,
        text=msg.text or "",
        sent_at=msg.sent_at,
        sender_tg_id=user.tg_user_id if user else None,
    )


async def analyze_one(session: AsyncSession, msg: Message, user: User | None) -> list[RuleFinding]:
    """Правила (+опционально LLM) для одного сообщения; пишет Analysis."""
    view = to_view(msg, user)
    findings = check_message(view)
    analysis = Analysis(
        message_id=msg.id,
        metrics_json={
            "metrics": dialog_metrics([view]),
            "rules": [asdict(f) for f in findings],
            "prompt_version": PROMPT_VERSION,
            "analyzed_at": datetime.now(timezone.utc).isoformat(),
        },
    )

    if msg.text and len(msg.text.strip()) >= 5:
        try:
            verdict = await analyze_transcript(f"[{msg.sent_at:%d.%m %H:%M}] {msg.text}")
            analysis.llm_verdict = {
                "politeness": verdict.politeness,
                "toxicity": verdict.toxicity,
                "style_score": verdict.style_score,
                "standards_violations": verdict.standards_violations,
                "summary": verdict.summary,
            }
            # Проблемы, найденные LLM, тоже становятся issues
            for v in verdict.standards_violations:
                findings.append(
                    RuleFinding(
                        issue_type=str(v.get("type", "standard_violation")),
                        severity=str(v.get("severity", "medium")),
                        excerpt=str(v.get("quote", msg.text))[:200],
                        detail={"source": "llm"},
                    )
                )
        except LlmDisabled:
            pass
        except Exception as exc:  # noqa: BLE001 — LLM не должен валить пайплайн
            logger.warning("Ошибка LLM для msg=%s: %s", msg.id, exc)

    session.add(analysis)
    return findings


def _findings_to_issues(findings: list[RuleFinding], msg: Message) -> list[Issue]:
    return [
        Issue(message_id=msg.id, issue_type=f.issue_type, severity=f.severity, excerpt=f.excerpt)
        for f in findings
    ]


async def analyze_response_times(session: AsyncSession, chat: Chat) -> list[RuleFinding]:
    """Правило скорости ответа по чату: slow_response / unanswered_question."""
    rows = (
        await session.execute(
            select(Message, User)
            .outerjoin(User, Message.sender_id == User.id)
            .where(Message.chat_id == chat.id)
            .order_by(Message.sent_at)
        )
    ).all()
    views = [to_view(m, u) for m, u in rows]
    return response_times(views, sla_minutes=get_settings().sla_minutes)


async def _issue_exists(session: AsyncSession, issue_type: str, excerpt: str) -> bool:
    res = await session.execute(
        select(Issue.id).where(Issue.issue_type == issue_type, Issue.excerpt == excerpt)
    )
    return res.first() is not None


async def run_once(session_factory) -> int:
    """Один проход: скорость ответа по чатам + анализ новых сообщений."""
    s = get_settings()
    created = 0
    async with session_factory() as session:
        # 1) Скорость ответа по каждому чату — независимо от analyses
        #    (идемпотентно по (type, excerpt)); проблема привязывается к вопросу.
        for chat in (await session.execute(select(Chat))).scalars().all():
            for finding in await analyze_response_times(session, chat):
                if await _issue_exists(session, finding.issue_type, finding.excerpt):
                    continue
                res = await session.execute(
                    select(Message.id).where(
                        Message.chat_id == chat.id,
                        Message.tg_message_id == finding.tg_message_id,
                    )
                )
                msg_id = res.scalar_one_or_none()
                if msg_id is None:
                    continue
                session.add(
                    Issue(
                        message_id=msg_id,
                        issue_type=finding.issue_type,
                        severity=finding.severity,
                        excerpt=finding.excerpt,
                    )
                )
                created += 1
        await session.commit()

        # 2) Сообщения без анализа: правила + LLM
        stmt = (
            select(Message, User)
            .join(Chat, Message.chat_id == Chat.id)
            .outerjoin(User, Message.sender_id == User.id)
            .where(~Message.id.in_(select(Analysis.message_id)))
            .order_by(Message.sent_at)
            .limit(s.pipeline_batch)
        )
        rows = (await session.execute(stmt)).all()
        for msg, user in rows:
            findings = await analyze_one(session, msg, user)
            for issue in _findings_to_issues(findings, msg):
                if not await _issue_exists(session, issue.issue_type, issue.excerpt):
                    session.add(issue)
                    created += 1
        await session.commit()
        logger.info("Проанализировано сообщений: %d, всего issues: %d", len(rows), created)
    return created


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--loop", action="store_true", help="периодический режим")
    args = parser.parse_args()

    await init_db()
    engine = make_engine()
    session_factory = make_sessionmaker(engine)

    if args.loop:
        interval = get_settings().pipeline_interval_sec
        logger.info("Пайплайн: периодический режим, интервал %d c", interval)
        while True:
            try:
                created = await run_once(session_factory)
                logger.info("Проход завершён: +%d issues", created)
            except Exception as exc:  # noqa: BLE001
                logger.exception("Ошибка прохода: %s", exc)
            await asyncio.sleep(interval)
    else:
        created = await run_once(session_factory)
        logger.info("Готово: +%d issues", created)
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
