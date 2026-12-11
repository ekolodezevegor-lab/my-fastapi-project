"""Сборка, HTTP-проверки и проверка сохранности данных в Docker-томах.

Запуск из корня проекта: python scripts/check_docker.py
Нужны работающий Docker Engine и доступ к интернету для сборки.
Скрипт создаёт только свои тестовые ресурсы и удаляет их в конце.
"""

import json
import shutil
import subprocess
import time
import uuid
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener


ROOT = Path(__file__).resolve().parents[1]


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, new_url):
        return None


def http(base, path, body=None):
    request = Request(
        base + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json"},
    )
    try:
        response = build_opener(NoRedirect).open(request, timeout=5)
    except HTTPError as error:
        response = error
    with response:
        raw = response.read()
        data = json.loads(raw) if raw else None
        return response.status, response.headers, data


def docker(*arguments, capture=False, check=True):
    return subprocess.run(
        ["docker", *arguments], cwd=ROOT, check=check,
        capture_output=capture, text=True,
    )


def start_container(name, volume, image):
    docker("run", "-d", "--name", name, "-p", "127.0.0.1::80",
           "-v", f"{volume}:/app/data", image, capture=True)
    mapping = docker("port", name, "80/tcp", capture=True).stdout.strip()
    base = "http://" + mapping.splitlines()[0]
    for _ in range(100):
        try:
            if http(base, "/openapi.json")[0] == 200:
                return base
        except (URLError, TimeoutError, ConnectionError):
            pass
        time.sleep(0.1)
    docker("logs", name)
    raise RuntimeError(f"Не запустился контейнер {name}")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def main():
    if shutil.which("docker") is None:
        raise SystemExit("Docker не найден. Установите и запустите Docker Desktop / Docker Engine.")
    docker("info", capture=True)
    prefix = "fastapi-check-" + uuid.uuid4().hex[:12]
    resources = []
    try:
        for service, directory in (("todo", "todo_app"), ("shorturl", "shorturl_app")):
            name, volume, image = f"{prefix}-{service}", f"{prefix}-{service}-data", f"{prefix}-{service}:test"
            resources.append((name, volume, image))
            docker("build", "-t", image, directory)
            docker("volume", "create", volume, capture=True)
            base = start_container(name, volume, image)

            if service == "todo":
                code, _, created = http(base, "/items", {"title": "Проверка Docker-тома"})
                require(code == 201, "Не удалось создать задачу")
                path = f"/items/{created['id']}"
            else:
                code, _, created = http(base, "/shorten", {"url": "https://example.com/persist"})
                require(code == 201, "Не удалось создать ссылку")
                path = f"/stats/{created['short_id']}"

            code, _, saved = http(base, path)
            require(code == 200, "Запись недоступна после создания")
            docker("restart", name, capture=True)
            mapping = docker("port", name, "80/tcp", capture=True).stdout.strip()
            base = "http://" + mapping.splitlines()[0]
            for _ in range(100):
                try:
                    code, _, restored = http(base, path)
                    if code == 200:
                        break
                except (URLError, TimeoutError, ConnectionError):
                    pass
                time.sleep(0.1)
            else:
                raise RuntimeError("Контейнер не ответил после перезапуска")
            require(restored == saved, "Данные изменились после docker restart")

            # Пересоздание сильнее обычного restart: слой контейнера удаляется.
            docker("rm", "-f", name, capture=True)
            base = start_container(name, volume, image)
            code, _, restored = http(base, path)
            require(code == 200 and restored == saved, "Данные не сохранились в именованном томе")
            if service == "shorturl":
                code, headers, _ = http(base, f"/{created['short_id']}")
                require(code == 307 and headers["Location"] == saved["full_url"], "Неверный редирект")
            print(f"PASS: {service}: создание, restart, пересоздание с тем же томом", flush=True)
    finally:
        # Удаляются только ресурсы со случайным префиксом этого запуска.
        for name, volume, image in reversed(resources):
            docker("rm", "-f", name, capture=True, check=False)
            docker("volume", "rm", volume, capture=True, check=False)
            docker("image", "rm", image, capture=True, check=False)


if __name__ == "__main__":
    main()
