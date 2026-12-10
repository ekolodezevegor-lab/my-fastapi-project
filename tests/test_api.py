"""Проверки API. Каждая проверка использует временную базу SQLite."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from todo_app import main as todo
from shorturl_app import main as shorturl


class TodoTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db_path = Path(directory.name) / "nested/todo.db"
        self.enterContext(patch.object(todo, "DB_PATH", self.db_path))
        self.client = self.enterContext(TestClient(todo.app))

    def create(self, **fields):
        return self.client.post("/items", json={"title": "Изучить FastAPI", **fields})

    def test_create_defaults(self):
        response = self.create()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json(), {
            "id": 1, "title": "Изучить FastAPI", "description": None, "completed": False,
        })
        self.assertTrue(self.db_path.is_file())

    def test_create_all_fields(self):
        response = self.create(description="Написать два сервиса", completed=True)
        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.json()["completed"])
        self.assertEqual(response.json()["description"], "Написать два сервиса")

    def test_list_and_get(self):
        self.assertEqual(self.client.get("/items").json(), [])
        first = self.create().json()
        second = self.create(title="Вторая задача").json()
        self.assertEqual(self.client.get("/items").json(), [first, second])
        self.assertEqual(self.client.get(f"/items/{first['id']}").json(), first)

    def test_replace(self):
        item = self.create(description="Старое описание").json()
        response = self.client.put(f"/items/{item['id']}", json={
            "title": "Готово", "description": "Новое описание", "completed": True,
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "id": item["id"], "title": "Готово",
            "description": "Новое описание", "completed": True,
        })
        self.assertEqual(self.client.get(f"/items/{item['id']}").json(), response.json())

    def test_put_uses_defaults_for_omitted_optional_fields(self):
        item = self.create(description="Описание", completed=True).json()
        response = self.client.put(f"/items/{item['id']}", json={"title": "Новое"})
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["description"])
        self.assertFalse(response.json()["completed"])

    def test_delete(self):
        item = self.create().json()
        response = self.client.delete(f"/items/{item['id']}")
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.content, b"")
        self.assertEqual(self.client.get(f"/items/{item['id']}").status_code, 404)
        self.assertEqual(self.client.get("/items").json(), [])

    def test_missing_items(self):
        for method in ("get", "put", "delete"):
            with self.subTest(method=method):
                kwargs = {"json": {"title": "Нет задачи"}} if method == "put" else {}
                self.assertEqual(self.client.request(method, "/items/999", **kwargs).status_code, 404)

    def test_validation(self):
        invalid_bodies = [{}, {"title": ""}, {"title": "   "}, {"title": "x" * 201},
                          {"title": "A", "description": "x" * 2001},
                          {"title": "A", "completed": "maybe"},
                          {"title": "A", "unknown": 123}]
        for body in invalid_bodies:
            with self.subTest(body=body):
                self.assertEqual(self.client.post("/items", json=body).status_code, 422)
        self.assertEqual(self.client.get("/items/not-an-integer").status_code, 422)

    def test_invalid_update_does_not_change_item(self):
        item = self.create().json()
        self.assertEqual(self.client.put(f"/items/{item['id']}", json={"title": ""}).status_code, 422)
        self.assertEqual(self.client.get(f"/items/{item['id']}").json(), item)

    def test_sql_text_is_saved_as_data(self):
        title = "'); DROP TABLE items; --"
        self.assertEqual(self.create(title=title).json()["title"], title)
        self.assertEqual(len(self.client.get("/items").json()), 1)

    def test_docs_and_openapi(self):
        self.assertEqual(self.client.get("/docs").status_code, 200)
        self.assertIn("/items/{item_id}", self.client.get("/openapi.json").json()["paths"])


class ShortURLTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db_path = Path(directory.name) / "nested/shorturl.db"
        self.enterContext(patch.object(shorturl, "DB_PATH", self.db_path))
        self.client = self.enterContext(TestClient(shorturl.app, base_url="http://localhost:8001"))

    def create(self):
        return self.client.post("/shorten", json={"url": "https://example.com/path?a=1&b=2"})

    def test_shorten_and_stats(self):
        response = self.create()
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertRegex(data["short_id"], r"^[A-Za-z0-9_-]{8}$")
        self.assertEqual(data["short_url"], f"http://localhost:8001/{data['short_id']}")
        info = self.client.get(f"/stats/{data['short_id']}")
        self.assertEqual(info.status_code, 200)
        self.assertIn("application/json", info.headers["content-type"])
        self.assertEqual(info.json()["full_url"], "https://example.com/path?a=1&b=2")
        self.assertTrue(info.json()["created_at"])
        self.assertTrue(self.db_path.is_file())

    def test_redirect(self):
        data = self.create().json()
        response = self.client.get(f"/{data['short_id']}", follow_redirects=False)
        self.assertEqual(response.status_code, 307)
        self.assertEqual(response.headers["location"], data["full_url"])

    def test_missing_link(self):
        for path in ("/missing1", "/stats/missing1"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 404)

    def test_invalid_urls(self):
        for url in ("not-a-url", "example.com", "ftp://example.com", "javascript:alert(1)", ""):
            with self.subTest(url=url):
                self.assertEqual(self.client.post("/shorten", json={"url": url}).status_code, 422)

    def test_http_and_https(self):
        for url in ("http://example.com/", "https://example.com/"):
            with self.subTest(url=url):
                self.assertEqual(self.client.post("/shorten", json={"url": url}).status_code, 201)

    def test_missing_and_unknown_fields(self):
        self.assertEqual(self.client.post("/shorten", json={}).status_code, 422)
        self.assertEqual(self.client.post("/shorten", json={"url": "https://example.com", "extra": 1}).status_code, 422)

    def test_repeated_url_gets_new_identifier(self):
        first = self.create().json()
        second = self.create().json()
        self.assertNotEqual(first["short_id"], second["short_id"])
        self.assertEqual(first["full_url"], second["full_url"])

    def test_identifier_collision_is_retried(self):
        with patch.object(shorturl.secrets, "token_urlsafe", side_effect=["same1234", "same1234", "next1234"]):
            self.assertEqual(self.create().json()["short_id"], "same1234")
            self.assertEqual(self.create().json()["short_id"], "next1234")
        self.assertEqual(self.client.get("/stats/same1234").status_code, 200)

    def test_exhausted_collisions_return_503(self):
        with patch.object(shorturl.secrets, "token_urlsafe", return_value="same1234"):
            self.assertEqual(self.create().status_code, 201)
            self.assertEqual(self.create().status_code, 503)
        self.assertEqual(self.client.get("/stats/same1234").status_code, 200)

    def test_docs_and_openapi(self):
        self.assertEqual(self.client.get("/docs").status_code, 200)
        paths = self.client.get("/openapi.json").json()["paths"]
        self.assertIn("/stats/{short_id}", paths)
        self.assertIn("/{short_id}", paths)


if __name__ == "__main__":
    unittest.main()
