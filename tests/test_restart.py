"""Запускает настоящие процессы Uvicorn и проверяет данные после их перезапуска."""

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]


def request_json(base, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    request = Request(base + path, data=data, headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=5) as response:
        return json.load(response)


@contextmanager
def server(module, db_path):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    environment = {**os.environ, "DATABASE_PATH": str(db_path)}
    with tempfile.TemporaryFile() as logs:
        process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", module, "--host", "127.0.0.1", "--port", str(port)],
            cwd=ROOT, env=environment, stdout=logs, stderr=logs,
        )
        try:
            for _ in range(100):
                if process.poll() is not None:
                    logs.seek(0)
                    raise RuntimeError(logs.read().decode())
                try:
                    request_json(base, "/openapi.json")
                    break
                except (URLError, TimeoutError):
                    time.sleep(0.1)
            else:
                raise RuntimeError("Uvicorn не запустился за 10 секунд")
            yield base
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


class RestartTests(unittest.TestCase):
    def test_todo_survives_process_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            db_path = Path(directory) / "todo.db"
            with server("todo_app.main:app", db_path) as base:
                item = request_json(base, "/items", {"title": "Сохранить после перезапуска"})
            self.assertTrue(db_path.is_file())
            with server("todo_app.main:app", db_path) as base:
                self.assertEqual(request_json(base, f"/items/{item['id']}"), item)

    def test_shorturl_survives_process_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            db_path = Path(directory) / "shorturl.db"
            with server("shorturl_app.main:app", db_path) as base:
                link = request_json(base, "/shorten", {"url": "https://example.com/persist"})
                original = request_json(base, f"/stats/{link['short_id']}")
            self.assertTrue(db_path.is_file())
            with server("shorturl_app.main:app", db_path) as base:
                self.assertEqual(request_json(base, f"/stats/{link['short_id']}"), original)


if __name__ == "__main__":
    unittest.main()
