"""Фабрика асинхронных сессий и инициализация схемы."""
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from config import get_settings
from db.models import Base


def make_engine():
    return create_async_engine(get_settings().database_url, echo=False)


def make_sessionmaker(engine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


async def init_db() -> None:
    """Создаёт схему (для MVP; в проде — Alembic-миграции)."""
    engine = make_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await engine.dispose()
