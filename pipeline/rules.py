"""Детерминированные метрики качества (без LLM).

Реализует первый этап пайплайна: скорость ответа, словарь грубости/токсичности,
пустые и служебные сообщения, соотношение вопросов и ответов.
Все функции чистые — легко тестируются.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

# --- Словари -------------------------------------------------------------

# Явная нецензурная и оскорбительная лексика (корни; проверка по регексу, регистр не важен)
PROFANITY_ROOTS = (
    "хуй", "хуё", "хуе", "пизд", "ебан", "ебат", "бляд", "сука", "мудак", "мудил",
    "гандон", "долбо", "идиот", "дебил", "кретин", "тупиц", "дурак",
)

# Признаки неуважительного/грубого стиля в рабочих коммуникациях
RUDENESS_PATTERNS = (
    r"\bты\s+что\b",
    r"\b(ты|вы)\s+(сдурел|сдурел[аи]?)\b",
    r"\bсам\s+(дурак|идиот)\b",
    r"\bмне\s+по\s*хую\b",
    r"\bне\s+твоё\s+дело\b",
    r"\bотстань\b",
    r"\bотвали\b",
    r"\bзаткнись\b",
    r"\bкакого\s+(ч[её]рта|хрена|лешего)\b",
    r"\b(дурак|дура|идиот|идиотка|дебил|кретин|тупица|мудак|придурок)\b",
    r"!!!{2,}",
)

POLITE_MARKERS = (
    "пожалуйста", "спасибо", "благодарю", "добрый день", "добрый вечер", "доброе утро",
    "здравствуйте", "подскажите", "будьте добры", "если не сложно", "хорошего дня",
)

# Вопросы: есть «?» или вопросительные слова
QUESTION_RE = re.compile(
    r"(\?|\b(как|что|где|когда|почему|зачем|кто|какой|какая|какие|сколько|можно|подскаж)\b)"
    r"|(?:\b(когда|сколько)\b[\s\w]{0,40}\b(будет|прид[её]т|готов[аоы]?)\b)",
    re.IGNORECASE,
)

DEFAULT_SLA_MINUTES = 60  # норматив скорости ответа на рабочий вопрос


# --- Модели --------------------------------------------------------------


@dataclass
class MessageView:
    """Минимальное представление сообщения для правил."""

    tg_message_id: int
    text: str
    sent_at: datetime
    sender_tg_id: int | None


@dataclass
class RuleFinding:
    issue_type: str
    severity: str  # low | medium | high
    excerpt: str
    tg_message_id: int | None = None
    detail: dict = field(default_factory=dict)


@dataclass
class ResponseFinding:
    """Проблема скорости ответа, привязанная к исходному вопросу."""

    issue_type: str
    severity: str
    excerpt: str
    tg_message_id: int
    wait_minutes: float | None


# --- Правила -------------------------------------------------------------


def _normalize(text: str) -> str:
    return (text or "").lower().replace("ё", "е")


def find_profanity(text: str) -> list[str]:
    """Возвращает найденные корни нецензурной лексики."""
    norm = _normalize(text)
    return [root for root in PROFANITY_ROOTS if root in norm]


def is_rude(text: str) -> bool:
    norm = _normalize(text)
    return any(re.search(p, norm) for p in RUDENESS_PATTERNS)


def is_polite(text: str) -> bool:
    norm = _normalize(text)
    return any(m in norm for m in POLITE_MARKERS)


def is_question(text: str) -> bool:
    return bool(QUESTION_RE.search(text or ""))


def politeness_score(text: str) -> float:
    """0.0–1.0: базовая эвристика вежливости для одного сообщения."""
    if not text.strip():
        return 0.0
    score = 0.35
    if is_polite(text):
        score += 0.45
    if text.strip().endswith("?"):
        score += 0.1
    if is_rude(text):
        score -= 0.5
    return round(max(0.0, min(1.0, score)), 2)


def check_message(msg: MessageView) -> list[RuleFinding]:
    """Проверяет одно сообщение правилами. Возвращает найденные проблемы."""
    findings: list[RuleFinding] = []
    text = msg.text or ""

    bad_words = find_profanity(text)
    if bad_words:
        severity = "high" if len(bad_words) >= 2 else "medium"
        findings.append(
            RuleFinding(
                issue_type="toxicity",
                severity=severity,
                excerpt=text[:200],
                detail={"roots": bad_words},
            )
        )

    if is_rude(text):
        findings.append(
            RuleFinding(
                issue_type="rudeness",
                severity="medium",
                excerpt=text[:200],
            )
        )

    if not text.strip():
        findings.append(RuleFinding(issue_type="empty_message", severity="low", excerpt="[пустое сообщение]"))

    return findings


def response_times(messages: list[MessageView], sla_minutes: int = DEFAULT_SLA_MINUTES) -> list["ResponseFinding"]:
    """Находит вопросы без ответа дольше SLA и измеряет скорость ответов.

    Логика: сообщение-вопрос ждёт первого содержательного сообщения от другого
    участника. Если ожидание > sla_minutes — slow_response (привязывается к
    исходному вопросу). Если ответа нет вовсе — unanswered_question.
    """
    findings: list[ResponseFinding] = []
    ordered = sorted(messages, key=lambda m: m.sent_at)
    for i, question in enumerate(ordered):
        if not is_question(question.text):
            continue
        answer = next(
            (
                m
                for m in ordered[i + 1:]
                if m.sender_tg_id != question.sender_tg_id and m.text.strip()
            ),
            None,
        )
        if answer is None:
            findings.append(
                ResponseFinding(
                    issue_type="unanswered_question",
                    severity="high",
                    excerpt=question.text[:200],
                    tg_message_id=question.tg_message_id,
                    wait_minutes=None,
                )
            )
            continue
        delta_minutes = (answer.sent_at - question.sent_at).total_seconds() / 60
        if delta_minutes > sla_minutes:
            findings.append(
                ResponseFinding(
                    issue_type="slow_response",
                    severity="medium" if delta_minutes < sla_minutes * 3 else "high",
                    excerpt=question.text[:200],
                    tg_message_id=question.tg_message_id,
                    wait_minutes=round(delta_minutes, 1),
                )
            )
    return findings


def dialog_metrics(messages: list[MessageView]) -> dict:
    """Сводные метрики по выборке сообщений (чат/период)."""
    if not messages:
        return {"messages": 0}
    texts = [m.text for m in messages if m.text.strip()]
    politeness = [politeness_score(t) for t in texts] or [0.0]
    return {
        "messages": len(messages),
        "text_messages": len(texts),
        "questions": sum(1 for t in texts if is_question(t)),
        "toxic": sum(1 for t in texts if find_profanity(t)),
        "rude": sum(1 for t in texts if is_rude(t)),
        "polite": sum(1 for t in texts if is_polite(t)),
        "avg_politeness": round(sum(politeness) / len(politeness), 2),
        "participants": len({m.sender_tg_id for m in messages if m.sender_tg_id}),
    }
