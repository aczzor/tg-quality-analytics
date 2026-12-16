"""Конфигурация проекта.

Все секретные данные читаются из переменных окружения, которые загружаются
из файла `.env` функцией `load_env()` на основе python-dotenv
(требование практики: секреты передаются через .env-файл и загружаются load_env()).
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

ENV_PATH = Path(__file__).parent / ".env"


def load_env(path: str | Path | None = None) -> bool:
    """Загружает переменные окружения из .env-файла.

    Возвращает True, если файл найден и загружен. Повторный вызов безопасен:
    уже установленные в окружении переменные не перезаписываются.
    """
    env_file = Path(path) if path else ENV_PATH
    if not env_file.exists():
        return False
    load_dotenv(env_file, override=False, encoding="utf-8")
    return True


def _get(name: str, default: str = "") -> str:
    return os.getenv(name, default)


def _get_int(name: str, default: int = 0) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


@dataclass
class Settings:
    """Настройки приложения, собранные из переменных окружения."""

    # Telegram MTProto (опционально — для сбора истории)
    telegram_api_id: int = 0
    telegram_api_hash: str = ""
    telegram_phone: str = ""

    # Боты (обязательно)
    admin_bot_token: str = ""
    collector_bot_token: str = ""
    admin_tg_ids: str = ""

    # База данных
    database_url: str = (
        "postgresql+asyncpg://tgcollector:tgcollector@localhost:5432/tgcollector"
    )

    # Collector
    collector_mode: str = "both"
    backfill_limit: int = 1000

    # YandexGPT (опционально)
    yandex_api_key: str = ""
    yandex_folder_id: str = ""
    yandex_model: str = "yandexgpt/latest"

    # Пайплайн
    pipeline_batch: int = 20
    pipeline_interval_sec: int = 60
    sla_minutes: int = 60

    @property
    def admin_ids(self) -> list[int]:
        return [int(x) for x in self.admin_tg_ids.split(",") if x.strip()]

    @property
    def llm_enabled(self) -> bool:
        return bool(self.yandex_api_key and self.yandex_folder_id)


def build_settings() -> Settings:
    """Создаёт Settings из переменных окружения (после load_env())."""
    return Settings(
        telegram_api_id=_get_int("TELEGRAM_API_ID"),
        telegram_api_hash=_get("TELEGRAM_API_HASH"),
        telegram_phone=_get("TELEGRAM_PHONE"),
        admin_bot_token=_get("ADMIN_BOT_TOKEN"),
        collector_bot_token=_get("COLLECTOR_BOT_TOKEN"),
        admin_tg_ids=_get("ADMIN_TG_IDS"),
        database_url=_get(
            "DATABASE_URL",
            "postgresql+asyncpg://tgcollector:tgcollector@localhost:5432/tgcollector",
        ),
        collector_mode=_get("COLLECTOR_MODE", "both"),
        backfill_limit=_get_int("BACKFILL_LIMIT", 1000),
        yandex_api_key=_get("YANDEX_API_KEY"),
        yandex_folder_id=_get("YANDEX_FOLDER_ID"),
        yandex_model=_get("YANDEX_MODEL", "yandexgpt/latest"),
        pipeline_batch=_get_int("PIPELINE_BATCH", 20),
        pipeline_interval_sec=_get_int("PIPELINE_INTERVAL_SEC", 60),
        sla_minutes=_get_int("SLA_MINUTES", 60),
    )


@lru_cache
def get_settings() -> Settings:
    """Возвращает настройки, предварительно загрузив .env через load_env()."""
    load_env()
    return build_settings()
