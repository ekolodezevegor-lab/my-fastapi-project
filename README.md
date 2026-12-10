# ToDo и Short URL

Два сервиса на FastAPI с отдельными базами SQLite:

- `todo_app` — создание, просмотр, изменение и удаление задач;
- `shorturl_app` — сокращение ссылок, перенаправление и получение информации о ссылке.

## Запуск локально

Нужен Python 3.12. Команды выполняются из корня проекта.

```bash
python -m venv .venv
```

Активация окружения в Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

В Linux/macOS:

```bash
source .venv/bin/activate
```

Установка зависимостей:

```bash
python -m pip install -r todo_app/requirements.txt -r shorturl_app/requirements.txt
```

В двух терминалах с активированным окружением:

```bash
python -m uvicorn todo_app.main:app --port 8000
python -m uvicorn shorturl_app.main:app --port 8001
```

Документация и проверка запросов: [ToDo](http://localhost:8000/docs),
[Short URL](http://localhost:8001/docs).
Базы создаются при запуске в `todo_app/data/todo.db` и `shorturl_app/data/shorturl.db`.

## Запуск в Docker

Сборка образов:

```bash
docker build -t todo-service:latest todo_app/
docker build -t shorturl-service:latest shorturl_app/
```

Создание именованных томов и запуск контейнеров:

```bash
docker volume create todo_data
docker volume create shorturl_data
docker run -d --name todo-service -p 8000:80 -v todo_data:/app/data todo-service:latest
docker run -d --name shorturl-service -p 8001:80 -v shorturl_data:/app/data shorturl-service:latest
```

Внутри контейнеров базы находятся в `/app/data`. Данные сохраняются при перезапуске
и пересоздании контейнеров, если подключить те же тома.

Вместо отдельных команд можно использовать Compose:

```bash
docker compose up -d --build
```

## API

| Сервис | Метод | Адрес | Действие |
| --- | --- | --- | --- |
| ToDo | POST | `/items` | Создать задачу |
| ToDo | GET | `/items` | Получить список задач |
| ToDo | GET | `/items/{item_id}` | Получить задачу |
| ToDo | PUT | `/items/{item_id}` | Заменить поля задачи |
| ToDo | DELETE | `/items/{item_id}` | Удалить задачу |
| Short URL | POST | `/shorten` | Сократить URL |
| Short URL | GET | `/{short_id}` | Перенаправить на исходный URL |
| Short URL | GET | `/stats/{short_id}` | Получить информацию о ссылке |

Пример задачи:

```json
{"title": "Подготовить отчёт", "description": "Добавить результаты проверки", "completed": false}
```

Поле `title` обязательно. При создании и замене задачи `description` по умолчанию
равно `null`, `completed` — `false`.

Пример запроса на сокращение ссылки:

```json
{"url": "https://example.com/articles/1"}
```

Ответ содержит `short_id`, `short_url` и `full_url`. Статистика возвращает
`short_id`, `full_url` и `created_at`. Редирект использует код 307.
Для отсутствующей записи возвращается 404, для неверных входных данных — 422.

## Проверка

В `/docs` можно выполнить все запросы. Примеры JSON также лежат в `examples/`.

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
python scripts/check_docker.py
```

Последняя команда требует работающий Docker. Скрипт создаёт задачу и ссылку,
перезапускает контейнеры, затем пересоздаёт их с теми же томами и проверяет записи.
Тестовые контейнеры и тома удаляются после проверки.

В GitHub Actions эти проверки запускаются при изменении кода.
Публикация образов запускается вручную в workflow `Build and test` с параметром
`publish`. Для неё нужен секрет репозитория `DOCKERHUB_TOKEN`.
