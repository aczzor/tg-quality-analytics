"""Конфигурация проекта через переменные окружения (.env)."""
from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    telegram_api_id: int = 0
    telegram_api_hash: str = ""
    telegram_phone: str = ""

    admin_bot_token: str = ""
    admin_tg_ids: str = ""  # "123,456"

    # Отдельный бот-коллектор: собирает сообщения из групп (у него privacy mode выключен).
    # Админ-бот и коллектор не могут работать на одном токене: Telegram отдаёт обновления
    # только одному процессу, поэтому у них разные токены.
    collector_bot_token: str = ""

    database_url: str = "postgresql+asyncpg://tgcollector:tgcollector@localhost:5432/tgcollector"

    collector_mode: str = "both"  # live | backfill | both
    backfill_limit: int = 1000

    # --- YandexGPT (Yandex Cloud) ---
    yandex_api_key: str = ""          # IAM-токен или API-ключ сервисного аккаунта
    yandex_folder_id: str = ""        # folder_id проекта в Yandex Cloud
    yandex_model: str = "yandexgpt/latest"

    # --- Пайплайн ---
    pipeline_batch: int = 20          # сколько сообщений обрабатывать за проход
    pipeline_interval_sec: int = 60   # пауза между проходами в режиме --loop
    sla_minutes: int = 60             # норматив времени ответа на вопрос

    @field_validator("telegram_api_id", mode="before")
    @classmethod
    def _empty_api_id(cls, v):
        """Пустая строка в .env не должна ронять приложение."""
        if v is None or (isinstance(v, str) and not v.strip()):
            return 0
        return v

    @property
    def admin_ids(self) -> list[int]:
        return [int(x) for x in self.admin_tg_ids.split(",") if x.strip()]

    @property
    def llm_enabled(self) -> bool:
        """LLM-оценка включена, только если заполнены креды Yandex Cloud."""
        return bool(self.yandex_api_key and self.yandex_folder_id)


@lru_cache
def get_settings() -> Settings:
    return Settings()
