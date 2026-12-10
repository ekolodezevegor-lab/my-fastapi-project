"""Сервис коротких ссылок с постоянным хранилищем SQLite."""

import os
import secrets
import sqlite3
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, HttpUrl


DB_PATH = Path(os.getenv("DATABASE_PATH", str(Path(__file__).parent / "data/shorturl.db")))


@contextmanager
def database():
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with database() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS links (
                short_id TEXT PRIMARY KEY,
                full_url TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
    yield


app = FastAPI(title="Short URL Service", version="1.0.0", lifespan=lifespan)


class URLInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: HttpUrl  # Принимаются только полные адреса http:// и https://.


class ShortURL(BaseModel):
    short_id: str
    short_url: str
    full_url: str


class LinkInfo(BaseModel):
    short_id: str
    full_url: str
    created_at: str


def find_link(connection: sqlite3.Connection, short_id: str):
    row = connection.execute(
        "SELECT * FROM links WHERE short_id = ?", (short_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Ссылка не найдена")
    return dict(row)


@app.post("/shorten", response_model=ShortURL, status_code=status.HTTP_201_CREATED)
def shorten_url(data: URLInput, request: Request):
    full_url = str(data.url)
    with database() as connection:
        # 6 случайных байт дают 8 символов, безопасных для URL.
        # PRIMARY KEY защищает уникальность даже при одновременных запросах.
        for _ in range(10):
            short_id = secrets.token_urlsafe(6)
            try:
                connection.execute(
                    "INSERT INTO links (short_id, full_url) VALUES (?, ?)",
                    (short_id, full_url),
                )
            except sqlite3.IntegrityError:
                continue  # При совпадении идентификатора пробуем новый.
            return {
                "short_id": short_id,
                "short_url": str(request.url_for("redirect_to_url", short_id=short_id)),
                "full_url": full_url,
            }
    raise HTTPException(status_code=503, detail="Не удалось создать короткую ссылку")


@app.get("/stats/{short_id}", response_model=LinkInfo)
def get_stats(short_id: str):
    """Вернуть JSON с исходным URL и датой создания (UTC)."""
    with database() as connection:
        return find_link(connection, short_id)


@app.get("/{short_id}", response_class=RedirectResponse, status_code=307)
def redirect_to_url(short_id: str):
    with database() as connection:
        link = find_link(connection, short_id)
    return RedirectResponse(url=link["full_url"], status_code=307)
