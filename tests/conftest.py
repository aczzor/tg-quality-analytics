"""Фикстуры: база из DATABASE_URL; перед каждым тестом таблицы очищаются."""
import asyncio

import pytest
import pytest_asyncio
from sqlalchemy import text

from db.models import Base
from db.session import make_engine, make_sessionmaker


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="function")
async def db_ready():
    engine = make_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # Изоляция тестов: очищаем данные в известном порядке
        await conn.execute(
            text(
                "TRUNCATE message_revisions, analyses, issues, messages, users, chats "
                "RESTART IDENTITY CASCADE"
            )
        )
    yield
    await engine.dispose()


@pytest_asyncio.fixture
async def session_factory(db_ready):
    engine = make_engine()
    factory = make_sessionmaker(engine)
    yield factory
    await engine.dispose()
