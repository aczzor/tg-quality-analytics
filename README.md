# Качество коммуникаций: сбор и анализ сообщений корпоративных чатов Telegram

Система собирает сообщения из корпоративных чатов Telegram (через служебный аккаунт
MTProto и/или бота), сохраняет их в защищённое хранилище и анализирует качество
коммуникаций: вежливость, токсичность, скорость ответов, стиль и соответствие
корпоративным стандартам (LLM — YandexGPT). Администратор получает историю переписки
и распознанные проблемы командами чат-бота.

## Документы
- [Архитектура решения](docs/architecture.md)
- Отчёты по спринтам (Word): `Спринт 1.docx` … `Спринт 6.docx`
- Планы: [спринт 1](docs/sprint1-plan.md), [спринт 2](docs/sprint2-plan.md), [спринт 3](docs/sprint3-plan.md)

## Компоненты
| Модуль | Роль |
|---|---|
| `collector/` | сбор: MTProto (Telethon) + резервный Bot API (`collector/bot_fallback.py`) |
| `db/` | PostgreSQL: chats, users, messages, message_revisions, analyses, issues |
| `pipeline/` | анализ качества: правила (`rules.py`) + YandexGPT (`llm.py`) |
| `bot/` | Admin-бот (aiogram): /chats, /history, /issues, /stats; алерты (`alerts.py`) |

## Быстрый старт (Windows)
Зависимости уже установлены в `.venv`, база `tgcollector` создана.

```bat
run_all.bat          :: запускает три окна: КОЛЛЕКТОР + АДМИН-БОТ + ПАЙПЛАЙН
```
Или по отдельности: `run_collector.bat`, `run_bot.bat`, `run_pipeline.bat`.

**Два разных бота обязательны прoектно:**
| Бот | Токен в .env | Роль |
|---|---|---|
| Админ-бот | `ADMIN_BOT_TOKEN` | команды в личке администратора |
| Бот-коллектор | `COLLECTOR_BOT_TOKEN` | сидит в рабочих группах, собирает сообщения |

Telegram отдаёт обновления только одному процессу на токен — поэтому один бот не может
делать и то, и другое. У бота-коллектора **обязательно выключите privacy mode**:
@BotFather → `/mybots` → Bot Settings → Group Privacy → Turn off.

```bat
.venv\Scripts\python.exe -m collector.bot_fallback   :: сбор
.venv\Scripts\python.exe -m pipeline.runner --loop   :: анализ
.venv\Scripts\python.exe -m bot.main                 :: команды
```

MTProto-режим (полный сбор с историей) — после появления api_id/api_hash:
`.venv\Scripts\python.exe -m collector.main`

## Что нужно настроить (.env)

Все секретные данные проекта передаются через файл `.env` в корне проекта.
Загрузка в программу выполняется функцией **`load_env()`** (модуль `config.py`,
основанная на `python-dotenv`) — см. `config.py`, которая вызывается при
старте каждого модуля через `get_settings()`.

Пример заполнения — в файле [`.env.example`](.env.example) в репозитории:

```dotenv
# --- Telegram MTProto (служебный аккаунт для сбора истории; опционально) ---
TELEGRAM_API_ID=1234567
TELEGRAM_API_HASH=0123456789abcdef0123456789abcdef
TELEGRAM_PHONE=+79001234567

# --- Боты Telegram (обязательно, от @BotFather) ---
ADMIN_BOT_TOKEN=7000000001:AAAAadmin_bot_token_example
COLLECTOR_BOT_TOKEN=7000000002:AAAAcollector_bot_token_example

# --- Администраторы (числовые ID, через запятую) ---
ADMIN_TG_IDS=5055425235,123456789

# --- База данных PostgreSQL ---
DATABASE_URL=postgresql+asyncpg://tgcollector:tgcollector@localhost:5432/tgcollector

# --- Collector ---
COLLECTOR_MODE=both
BACKFILL_LIMIT=1000

# --- YandexGPT (опционально; без ключей работают только эвристические правила) ---
YANDEX_API_KEY=AAAA_example_api_key
YANDEX_FOLDER_ID=b1g_example_folder_id
YANDEX_MODEL=yandexgpt/latest

# --- Пайплайн анализа ---
PIPELINE_BATCH=20
PIPELINE_INTERVAL_SEC=60
SLA_MINUTES=60
```

| Переменная | Обязательна | Описание |
|---|---|---|
| `TELEGRAM_API_ID` | нет | API ID приложения Telegram (my.telegram.org) для MTProto-сбора истории |
| `TELEGRAM_API_HASH` | нет | API Hash приложения Telegram |
| `TELEGRAM_PHONE` | нет | Телефон служебного аккаунта в формате `+7...` (первый вход интерактивный) |
| `ADMIN_BOT_TOKEN` | **да** | Токен админ-бота — интерфейс администратора |
| `COLLECTOR_BOT_TOKEN` | **да** | Токен бота-коллектора, который сидит в группах и собирает сообщения |
| `ADMIN_TG_IDS` | **да** | Числовые Telegram ID администраторов через запятую |
| `DATABASE_URL` | **да** | DSN PostgreSQL для SQLAlchemy+asyncpg |
| `COLLECTOR_MODE` | нет | Режим сбора: `mtproto`, `bot` или `both` (по умолчанию) |
| `BACKFILL_LIMIT` | нет | Сколько последних сообщений забирать при первом подключении к чату |
| `YANDEX_API_KEY` | нет | API-ключ YandexGPT; без него работает только анализ по правилам |
| `YANDEX_FOLDER_ID` | нет | Folder ID в Yandex Cloud для YandexGPT |
| `YANDEX_MODEL` | нет | Имя модели YandexGPT (по умолчанию `yandexgpt/latest`) |
| `PIPELINE_BATCH` | нет | Размер батча сообщений для анализа |
| `PIPELINE_INTERVAL_SEC` | нет | Период опроса новых сообщений пайплайном, сек |
| `SLA_MINUTES` | нет | Норматив времени ответа; превышение → проблема качества |

## Команды Admin-бота
| Команда | Описание |
|---|---|
| `/chats` | отслеживаемые чаты |
| `/history [chat_id] [дд.мм.гггг-дд.мм.гггг] [автор] [слово]` | история переписки |
| `/issues [high\|medium\|low] [тип]` | распознанные проблемы качества |
| `/stats [chat_id]` | сводные метрики: проблемы по severity/типу, средняя вежливость |

Ответы бота всегда уходят **только в личный чат администратора** (правило из ревью).

## Тесты
```bat
.venv\Scripts\python.exe -m pytest -q
```
