# План спринта 2: Collector

## Цель
Реализовать сборщик сообщений на служебном аккаунте (MTProto/Telethon):
подключение к корпоративным чатам, сохранение новых сообщений и догрузку истории
в PostgreSQL.

## Задачи
- [x] Каркас проекта: requirements, .env.example, .gitignore, docker-compose (PostgreSQL + Redis).
- [x] Схема БД: chats, users, messages, analyses, issues (SQLAlchemy 2.0).
- [x] Collector (Telethon):
  - `collector/main.py` — live-подписка на новые сообщения + backfill истории;
  - `collector/store.py` — сохранение с дедупликацией (уникальность chat_id + tg_message_id);
  - `config.py` — настройки через .env.
- [x] Синтаксическая проверка кода.

## Как запустить
1. Скопировать `.env.example` → `.env`, заполнить `TELEGRAM_API_ID`, `TELEGRAM_API_HASH`
   (my.telegram.org) и `TELEGRAM_PHONE`.
2. `docker compose up -d` — поднять PostgreSQL.
3. `pip install -r requirements.txt`
4. `python -m collector.main`
   - первый запуск запросит код подтверждения Telegram;
   - создастся файл сессии `collector.session` (не коммитить!).

## Критерии готовности
- Служебный аккаунт подключается и сохраняет новые сообщения из тестового чата.
- Backfill догружает историю (`BACKFILL_LIMIT`, 0 = вся история).
- Повторный запуск не создаёт дубликаты.

## На следующий спринт (3)
Admin-бот (aiogram 3): /start, /chats, /history с фильтрами (чат, период, автор),
выгрузка истории файлом; whitelist администраторов.
