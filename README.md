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
| Переменная | Назначение |
|---|---|
| `ADMIN_BOT_TOKEN` | токен бота от @BotFather |
| `ADMIN_TG_IDS` | числовой ID администраторов (через запятую) |
| `YANDEX_API_KEY`, `YANDEX_FOLDER_ID` | YandexGPT; без них работают только правила |
| `TELEGRAM_API_ID/HASH/PHONE` | MTProto-сбор (опционально) |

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
