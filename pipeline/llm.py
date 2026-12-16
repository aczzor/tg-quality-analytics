"""Клиент YandexGPT (Yandex Cloud Foundation Models).

Используется REST endpoint:
    POST https://llm.api.cloud.yandex.net/foundationModels/v1/completion
Заголовок: Authorization: Api-Key <yandex_api_key> (или Bearer <IAM-токен>).
Если креды не заданы — модуль работает в режиме «LLM отключён» и пайплайн
использует только правила (graceful degradation, удобно для демо и тестов).
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass

import aiohttp
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from config import get_settings

logger = logging.getLogger(__name__)

ENDPOINT = "https://llm.api.cloud.yandex.net/foundationModels/v1/completion"

# Версия промпта фиксируется в analyses.metrics_json["prompt_version"]
PROMPT_VERSION = "v1"

SYSTEM_PROMPT = (
    "Ты — аналитик качества корпоративных коммуникаций. Оцени переписку из рабочего "
    "чата по метрикам: вежливость, токсичность, деловой стиль, соответствие "
    "корпоративным стандартам. Отвечай СТРОГО валидным JSON без пояснений."
)

USER_TEMPLATE = """Проанализируй сообщения (формат: [время] автор: текст).
Верни JSON:
{{
  "politeness": 0.0-1.0,
  "toxicity": 0.0-1.0,
  "style_score": 0.0-1.0,
  "standards_violations": [{{"type": "...", "quote": "...", "severity": "low|medium|high"}}],
  "summary": "1-2 предложения о качестве коммуникации"
}}

Сообщения:
{transcript}
"""


@dataclass
class LlmVerdict:
    politeness: float
    toxicity: float
    style_score: float
    standards_violations: list[dict]
    summary: str
    raw: dict


class LlmDisabled(Exception):
    """LLM-оценка недоступна (нет кредов или сервис недоступен)."""


class LlmTransientError(Exception):
    """Временная ошибка YandexGPT — можно повторить."""


@retry(
    retry=retry_if_exception_type((aiohttp.ClientError, TimeoutError, LlmTransientError)),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=8),
    reraise=True,
)
async def _post(payload: dict, headers: dict) -> dict:
    timeout = aiohttp.ClientTimeout(total=60)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.post(ENDPOINT, json=payload, headers=headers) as resp:
            body = await resp.text()
            if resp.status in (429, 500, 502, 503, 504):
                raise LlmTransientError(f"HTTP {resp.status}: {body[:200]}")
            if resp.status != 200:
                raise LlmDisabled(f"YandexGPT HTTP {resp.status}: {body[:300]}")
            return json.loads(body)


def _extract_json(text: str) -> dict:
    """YandexGPT иногда оборачивает JSON в ```json ... ``` — вырезаем."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("```")[1]
        if cleaned.startswith("json"):
            cleaned = cleaned[4:]
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end == -1:
        raise LlmDisabled(f"В ответе LLM нет JSON: {text[:200]}")
    return json.loads(cleaned[start : end + 1])


async def analyze_transcript(transcript: str) -> LlmVerdict:
    """Отправляет переписку в YandexGPT и возвращает структурированный вердикт."""
    s = get_settings()
    if not s.llm_enabled:
        raise LlmDisabled("YANDEX_API_KEY / YANDEX_FOLDER_ID не заданы")

    payload = {
        "modelUri": f"gpt://{s.yandex_folder_id}/{s.yandex_model}",
        "completionOptions": {"stream": False, "temperature": 0.1, "maxTokens": 1000},
        "messages": [
            {"role": "system", "text": SYSTEM_PROMPT},
            {"role": "user", "text": USER_TEMPLATE.format(transcript=transcript[:12000])},
        ],
    }
    headers = {"Authorization": f"Api-Key {s.yandex_api_key}", "Content-Type": "application/json"}

    data = await _post(payload, headers)
    try:
        text = data["result"]["alternatives"][0]["message"]["text"]
    except (KeyError, IndexError) as exc:  # pragma: no cover - защита от смены формата
        raise LlmDisabled(f"Неожиданный формат ответа YandexGPT: {data}") from exc

    verdict = _extract_json(text)
    violations = verdict.get("standards_violations") or []
    if isinstance(violations, dict):
        violations = [violations]
    return LlmVerdict(
        politeness=float(verdict.get("politeness", 0)),
        toxicity=float(verdict.get("toxicity", 0)),
        style_score=float(verdict.get("style_score", 0)),
        standards_violations=violations,
        summary=str(verdict.get("summary", "")),
        raw=verdict,
    )
