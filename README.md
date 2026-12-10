# Два микросервиса FastAPI

Учебный проект по программной инженерии: ToDo-сервис и сервис сокращения URL.
Каждый сервис — самостоятельное приложение с собственной базой SQLite и Dockerfile.
Основная логика каждого сервиса находится в одном `main.py`, без ORM и дополнительных слоёв.

## Что входит в проект

| Файл / каталог | Назначение |
| --- | --- |
| `todo_app/main.py` | CRUD задач и создание таблицы SQLite |
| `shorturl_app/main.py` | Создание коротких ссылок, редирект, информация о ссылке |
| `*/requirements.txt` | Зависимости отдельного сервиса |
| `*/Dockerfile` | Сборка образа, том `/app/data`, Uvicorn на порту 80 |
| `compose.yaml` | Необязательный совместный запуск двух контейнеров |
| `tests/` | Проверки API и сохранения данных после перезапуска процессов |
| `scripts/check_docker.py` | Автоматическая проверка сборки и именованных томов |
| `examples/` | JSON для запросов через curl |
| `docs/DEFENSE.md` | Объяснение реализации для защиты |
| `docs/TEST_RESULTS.md` | Фактические результаты проверок и оставшиеся шаги |
| `docs/Report.docx` | Отчёт, который нужно дополнить ссылками после публикации |

## 1. Локальный запуск без Docker

Нужен Python 3.12. Все команды выполняются из папки `my-fastapi-project`.
Для двух одновременно работающих сервисов откройте два терминала.

### Windows PowerShell

Создайте окружение и установите зависимости:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r todo_app/requirements.txt
.\.venv\Scripts\python.exe -m pip install -r shorturl_app/requirements.txt
```

В первом терминале:

```powershell
.\.venv\Scripts\python.exe -m uvicorn todo_app.main:app --host 127.0.0.1 --port 8000
```

Во втором терминале, также из папки проекта:

```powershell
.\.venv\Scripts\python.exe -m uvicorn shorturl_app.main:app --host 127.0.0.1 --port 8001
```

Активация окружения не нужна: явно используется Python из `.venv`.

### Linux / macOS

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r todo_app/requirements.txt -r shorturl_app/requirements.txt
```

Первый терминал:

```bash
.venv/bin/python -m uvicorn todo_app.main:app --host 127.0.0.1 --port 8000
```

Второй терминал:

```bash
.venv/bin/python -m uvicorn shorturl_app.main:app --host 127.0.0.1 --port 8001
```

Откройте документацию:

- ToDo: http://localhost:8000/docs
- Short URL: http://localhost:8001/docs

Без Docker базы создаются автоматически в `todo_app/data/todo.db` и
`shorturl_app/data/shorturl.db`. Для остановки сервера нажмите Ctrl+C.
После повторного запуска записи останутся в файлах баз.

## 2. API и формат данных

| Метод | Путь | Результат |
| --- | --- | --- |
| POST | `/items` | Создать задачу, 201 |
| GET | `/items` | Список задач, 200 |
| GET | `/items/{item_id}` | Задача по ID, 200 |
| PUT | `/items/{item_id}` | Полная замена полей задачи, 200 |
| DELETE | `/items/{item_id}` | Удалить задачу, 204 без тела |
| POST | `/shorten` | Создать короткую ссылку, 201 |
| GET | `/{short_id}` | HTTP 307 и заголовок `Location` |
| GET | `/stats/{short_id}` | Информация о ссылке в JSON, 200 |

ToDo принимает `title`, необязательное `description` и `completed` (по умолчанию false).
Заголовок после удаления пробелов по краям должен содержать 1–200 символов;
описание — не более 2000 символов. ID создаёт SQLite.
PUT заменяет все изменяемые поля: если не передать description и completed,
они станут null и false. Это не частичное обновление PATCH.

Short URL принимает только полный адрес HTTP или HTTPS. Пример запроса:

```json
{"url": "https://example.com/articles/software-engineering?chapter=1"}
```

Пример ответа (идентификатор каждый раз случайный):

```json
{
  "short_id": "aBcD1234",
  "short_url": "http://localhost:8001/aBcD1234",
  "full_url": "https://example.com/articles/software-engineering?chapter=1"
}
```

`GET /stats/aBcD1234` возвращает short_id, full_url и created_at (дата и время UTC).
Это JSON-ответ с `Content-Type: application/json`; его можно сохранить в `.json` через curl.
Повторная отправка того же URL создаёт новую короткую ссылку.
Pydantic нормализует URL: например, добавляет `/` после имени домена, если путь отсутствует.

Для отсутствующей задачи или ссылки возвращается 404; для некорректного запроса — 422.
Если после 10 попыток не получилось создать уникальный short_id, возвращается 503.
Ссылка строится по адресу входящего запроса, поэтому в ней сохраняется внешний порт 8001.

## 3. Проверка через /docs или curl

В `/docs` раскройте метод, нажмите **Try it out**, заполните JSON и нажмите **Execute**.
Редирект удобнее проверить открытием короткой ссылки в браузере или curl без `-L`.

Следующие команды подходят для PowerShell в Windows. В Linux/macOS замените `curl.exe` на `curl`.
Использование JSON-файлов исключает проблемы с кавычками в разных оболочках.

```powershell
curl.exe -i -H "Content-Type: application/json" --data-binary "@examples/create_item.json" http://localhost:8000/items
curl.exe -i http://localhost:8000/items
curl.exe -i http://localhost:8000/items/1
curl.exe -i -X PUT -H "Content-Type: application/json" --data-binary "@examples/update_item.json" http://localhost:8000/items/1
curl.exe -i -X DELETE http://localhost:8000/items/1
curl.exe -i -H "Content-Type: application/json" --data-binary "@examples/shorten.json" http://localhost:8001/shorten
```

В командах ToDo замените `1` на ID созданной задачи. Для ссылки подставьте
полученный short_id вместо `SHORT_ID`:

```powershell
curl.exe -i http://localhost:8001/SHORT_ID
curl.exe -i http://localhost:8001/stats/SHORT_ID
curl.exe -o link-info.json http://localhost:8001/stats/SHORT_ID
```

Первый запрос должен показать `307 Temporary Redirect` и `Location` с исходным URL.
Опция `-L` заставила бы curl перейти на внешний сайт; для проверки редиректа она не нужна.

## 4. Docker: сборка и запуск через docker run

Установите и запустите [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/)
для Windows с Linux-контейнерами. На Linux можно использовать Docker Engine.
Сначала проверьте `docker info`. Остановите локальные Uvicorn-серверы, если они занимают порты 8000/8001.

```bash
docker build -t todo-service:latest todo_app/
docker build -t shorturl-service:latest shorturl_app/
docker volume create todo_data
docker volume create shorturl_data
docker run -d --name todo-service -p 8000:80 -v todo_data:/app/data todo-service:latest
docker run -d --name shorturl-service -p 8001:80 -v shorturl_data:/app/data shorturl-service:latest
docker ps
```

Адреса `/docs` остаются прежними. Внутри контейнеров базы находятся в
`/app/data/todo.db` и `/app/data/shorturl.db`. Оба Dockerfile объявляют `VOLUME /app/data`;
команда `-v` подключает конкретный именованный том к этому каталогу.

Логи при ошибке запуска:

```bash
docker logs todo-service
docker logs shorturl-service
```

### Проверка сохранения данных

Создайте новую задачу и ссылку, запишите их идентификаторы. Не удаляйте эту задачу.
Затем перезапустите контейнеры:

```bash
docker restart todo-service shorturl-service
```

Повторите GET задачи и GET статистики ссылки. Чтобы проверить именно тома,
пересоздайте контейнеры с теми же томами:

```bash
docker rm -f todo-service shorturl-service
docker run -d --name todo-service -p 8000:80 -v todo_data:/app/data todo-service:latest
docker run -d --name shorturl-service -p 8001:80 -v shorturl_data:/app/data shorturl-service:latest
```

После готовности приложений повторите GET: ранее созданные записи должны сохраниться.
Удаление самого тома удаляет его данные; для обычной остановки этого делать не нужно.

### Необязательный запуск через Compose

Используйте его как альтернативу ручным `docker run`, чтобы избежать конфликта портов.

```bash
docker compose up -d --build
docker compose down
```

Обычный `down` сохраняет именованные тома. `docker compose down -v` удаляет их вместе с данными.

## 5. Автоматические тесты

Windows:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Linux/macOS:

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m unittest discover -s tests -v
```

23 теста проверяют CRUD, валидацию, ошибки, редирект, коллизии short_id, документацию
и сохранение данных после запуска новых процессов Uvicorn. Они используют временные базы
и не изменяют рабочие данные. Тестовые зависимости не входят в Docker-образы.

Отдельная проверка Docker, не требующая сторонних Python-пакетов:

```bash
python scripts/check_docker.py
```

Она собирает оба образа, создаёт временные именованные тома, проверяет HTTP,
`docker restart` и пересоздание контейнеров с теми же томами. Порты выбирает Docker.
В конце удаляются только тестовые контейнеры, тома и образы с уникальным префиксом этого запуска.
Рабочие `todo_data` и `shorturl_data` скрипт не использует.

## 6. Публикация исходного кода на GitHub

После успешной проверки создайте на https://github.com/new репозиторий
`my-fastapi-project`, выберите **Public**. Не добавляйте автоматически README или .gitignore:
они уже есть в проекте. Установите Git, если он ещё не установлен.

В папке проекта выполните (замените `YOUR_GITHUB_LOGIN` на свой логин):

```bash
git init
git add .
git commit -m "Add FastAPI ToDo and Short URL services"
git branch -M main
git remote add origin https://github.com/YOUR_GITHUB_LOGIN/my-fastapi-project.git
git push -u origin main
```

Если Git просит настроить автора, задайте свои `git config user.name` и
`git config user.email`, затем повторите commit. Для входа используйте окно авторизации
Git Credential Manager или `gh auth login`, если установлен GitHub CLI.
Пароль GitHub не используется как пароль для HTTPS push.

Проверьте, что оба каталога сервисов видны в репозитории и страница доступна без входа.
Не загружайте виртуальное окружение и базы: они исключены через `.gitignore`.

## 7. Публикация образов на Docker Hub

Создайте аккаунт на https://hub.docker.com/ и подтвердите почту.
Создайте два **Public** репозитория: `todo-service` и `shorturl-service`.
Замените `YOUR_DOCKERHUB_LOGIN` во всех командах на свой логин Docker Hub, строчными буквами.
Он может отличаться от логина GitHub.

```bash
docker build -t YOUR_DOCKERHUB_LOGIN/todo-service:latest todo_app/
docker build -t YOUR_DOCKERHUB_LOGIN/shorturl-service:latest shorturl_app/
docker login -u YOUR_DOCKERHUB_LOGIN
docker push YOUR_DOCKERHUB_LOGIN/todo-service:latest
docker push YOUR_DOCKERHUB_LOGIN/shorturl-service:latest
```

При `docker login` введите данные только в терминале; если аккаунт требует Personal Access Token,
используйте его вместо пароля. Не сохраняйте токен в исходном коде и отчёте.

Проверьте вкладку **Tags**: у каждого образа должен появиться тег `latest`.
Проверьте загрузку опубликованных образов:

```bash
docker pull YOUR_DOCKERHUB_LOGIN/todo-service:latest
docker pull YOUR_DOCKERHUB_LOGIN/shorturl-service:latest
```

Запуск на другом компьютере с Docker:

```bash
docker volume create todo_data
docker volume create shorturl_data
docker run -d -p 8000:80 -v todo_data:/app/data YOUR_DOCKERHUB_LOGIN/todo-service:latest
docker run -d -p 8001:80 -v shorturl_data:/app/data YOUR_DOCKERHUB_LOGIN/shorturl-service:latest
```

Команды сборки создают образ для архитектуры текущего компьютера.
Для учебного запуска на Windows/Linux x86-64 используйте Linux-контейнеры x86-64.
Публикация образов не переносит содержимое локальных томов: на другом компьютере будут новые базы.

## 8. Что приложить в ЛМС

Дополните `docs/Report.docx`: ФИО, группа, фактические ссылки и результаты Docker-проверок.
Шаблоны адресов ниже не являются ссылками на уже опубликованный проект:

- `https://github.com/YOUR_GITHUB_LOGIN/my-fastapi-project`
- `https://hub.docker.com/r/YOUR_DOCKERHUB_LOGIN/todo-service`
- `https://hub.docker.com/r/YOUR_DOCKERHUB_LOGIN/shorturl-service`

Полезно приложить снимки `/docs`, ответов API, успешного Docker-теста и страниц Docker Hub с тегом latest.
Не отмечайте публикацию или загрузку в ЛМС как выполненную до фактического завершения этих действий.

## Принятые ограничения

Это учебные сервисы без авторизации, общего API-шлюза и взаимодействия друг с другом.
Каждый владеет собственной базой. SQLite подходит для объёма этого задания, но ограничивает
одновременные записи. Синхронные обработчики `def` позволяют FastAPI выполнять операции
с SQLite в пуле потоков; соединение открывается и закрывается внутри одной операции.
Для публичного рабочего приложения понадобятся авторизация, HTTPS и ограничения запросов.
Они не требуются для демонстрации данного задания.

## Документация технологий

- [FastAPI: жизненный цикл приложения](https://fastapi.tiangolo.com/advanced/lifespan/)
- [FastAPI: тестирование](https://fastapi.tiangolo.com/tutorial/testing/)
- [Python: sqlite3](https://docs.python.org/3.12/library/sqlite3.html)
- [Docker: именованные тома](https://docs.docker.com/engine/storage/volumes/)
- [Dockerfile](https://docs.docker.com/reference/dockerfile/)
