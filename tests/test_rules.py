"""Тесты детерминированных правил качества (спринт 4)."""
from datetime import datetime, timedelta, timezone

from pipeline.rules import (
    MessageView,
    check_message,
    dialog_metrics,
    find_profanity,
    is_polite,
    is_question,
    is_rude,
    politeness_score,
    response_times,
)

T0 = datetime(2026, 1, 15, 10, 0, tzinfo=timezone.utc)


def _msg(id_, text, minutes=0, sender=1):
    return MessageView(id_, text, T0 + timedelta(minutes=minutes), sender)


def test_profanity_detected():
    assert find_profanity("Ты вообще нормальный? Дурак какой-то")
    assert find_profanity("это полная ерунда") == []


def test_rudeness_vs_politeness():
    assert is_rude("заткнись и работай")
    assert not is_rude("добрый день, подскажите статус задачи")
    assert is_polite("Здравствуйте! Подскажите, пожалуйста")
    assert politeness_score("Здравствуйте, подскажите, пожалуйста") > 0.7
    assert politeness_score("заткнись, дурак") < 0.1


def test_questions():
    assert is_question("Когда будет готов отчёт?")
    assert is_question("Как оформить заявку")
    assert not is_question("Отчёт готов.")


def test_check_message_findings():
    finding = check_message(_msg(1, "ты дурак, идиот"))
    types = {f.issue_type for f in finding}
    assert "toxicity" in types
    assert "rudeness" in types


def test_slow_response():
    msgs = [
        _msg(1, "Когда будет готов отчёт?", 0, sender=1),
        _msg(2, "Сейчас посмотрю", 120, sender=2),  # ответ через 2 часа
    ]
    out = response_times(msgs, sla_minutes=60)
    assert any(f.issue_type == "slow_response" for f in out)


def test_fast_response_ok():
    msgs = [
        _msg(1, "Когда будет готов отчёт?", 0, sender=1),
        _msg(2, "Через час", 5, sender=2),
    ]
    assert response_times(msgs, sla_minutes=60) == []


def test_dialog_metrics():
    msgs = [_msg(1, "Привет!"), _msg(2, "Когда дедлайн?"), _msg(3, "Привет, спасибо")]
    m = dialog_metrics(msgs)
    assert m["messages"] == 3
    assert m["questions"] == 1
    assert 0 <= m["avg_politeness"] <= 1
