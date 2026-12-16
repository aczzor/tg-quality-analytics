# Инструкция по публикации проекта на GitHub

## ВАЖНО: секреты

В `.env` лежат реальные токены ботов. Файл `.env` исключён из `.gitignore`
и **не должен попадать в репозиторий**. В репозиторий идёт только `.env.example`
с пустыми значениями.

Если токен случайно попал в коммит — немедленно перевыпустите его через @BotFather
(`/revoke`) и очистите историю (`git filter-repo` или BFG Repo-Cleaner).

## 1. Создать репозиторий на GitHub

1. Войдите на github.com → **New repository**.
2. Имя: например `tg-quality-analytics`.
3. Visibility: **Public** (для сдачи практики) или Private.
4. **Не** ставьте галочки Add README / .gitignore / license — они уже есть.
5. Нажмите **Create repository**. Скопируйте URL вида
   `https://github.com/ВАШ_ЛОГИН/tg-quality-analytics.git`.

## 2. Инициализировать локальный репозиторий

```powershell
cd "C:\Users\Данир\Documents\deepseek-harness\default-workspace"
git init
git add .
git status          # УБЕДИТЕСЬ: .env НЕ в списке!
git commit -m "Проект: сбор и анализ качества коммуникаций в Telegram"
git branch -M main
git remote add origin https://github.com/ВАШ_ЛОГИН/tg-quality-analytics.git
git push -u origin main
```

При первом `push` Git попросит авторизацию: вместо пароля используется
**Personal Access Token** (GitHub → Settings → Developer settings →
Personal access tokens → Tokens (classic) → Generate new token, права `repo`).

## 3. Проверка после загрузки

Откройте репозиторий на GitHub и убедитесь:
- [ ] `.env` отсутствует, `.env.example` присутствует;
- [ ] нет папки `.venv/` и `__pycache__/`;
- [ ] все 6 отчётов `Спринт N.docx` на месте;
- [ ] README отображается на главной странице;
- [ ] папки `bot/ collector/ db/ pipeline/ tests/ docs/` загружены.

## 4. Что ещё приложить (по требованиям практики)

- Ссылку на репозиторий — в отчёт.
- Инструкцию запуска (уже в README).
- При наличии — скриншоты работающего бота.
