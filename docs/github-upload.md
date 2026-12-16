# Инструкция по публикации проекта на GitHub

> Проект уже загружен в репозиторий:
> **https://github.com/aczzor/tg-quality-analytics**

## Обновление репозитория после правок

```powershell
cd "C:\Users\Данир\Documents\deepseek-harness\default-workspace"
git add -A
git commit -m "Описание изменений"
git push
```

## ВАЖНО: секреты

В `.env` лежат реальные токены ботов. Файл `.env` исключён из `.gitignore`
и **не должен попадать в публичный репозиторий**. В репозиторий идёт только
`.env.example` с примерами значений.

Проверка перед коммитом:

```powershell
git status --short          # .env НЕ должен быть в списке
git diff --cached --name-only | findstr /I ".env"
```

Если токен случайно попал в коммит — немедленно перевыпустите его через @BotFather
(`/revoke`) и очистите историю (`git filter-repo` или BFG Repo-Cleaner).

## Авторизация

При `git push` Git запросит учётные данные:
- **Username:** ваш логин GitHub;
- **Password:** Personal Access Token (не пароль от аккаунта).

Для classic-токена достаточно scope `repo`. Для fine-grained в разделе
**Repository permissions → Contents** нужно выставить **Read and write**,
иначе `push` вернёт `403 Permission denied`.

## Проверка после загрузки

- [ ] `.env` отсутствует, `.env.example` присутствует;
- [ ] нет папки `.venv/` и `__pycache__/`;
- [ ] все отчёты `Спринт N.docx` на месте;
- [ ] README отображается на главной странице;
- [ ] папки `bot/ collector/ db/ pipeline/ tests/ docs/` загружены.

## Что приложить к сдаче практики

- Ссылку на публичный репозиторий;
- Видео-демонстрацию работы (требование практики).
