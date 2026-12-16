"""Тесты LLM-клиента: разбор ответа и graceful degradation без кредов."""
import pytest

from pipeline.llm import LlmDisabled, _extract_json, analyze_transcript


def test_extract_json_plain():
    assert _extract_json('{"a": 1}') == {"a": 1}


def test_extract_json_fenced():
    text = '```json\n{"toxicity": 0.1, "summary": "ok"}\n```'
    assert _extract_json(text)["toxicity"] == 0.1


async def test_llm_disabled_without_creds():
    with pytest.raises(LlmDisabled):
        await analyze_transcript("Привет")
