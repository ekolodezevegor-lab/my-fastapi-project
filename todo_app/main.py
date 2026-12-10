"""ToDo-сервис: задачи хранятся в отдельном файле SQLite."""

import os
import sqlite3
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field


DB_PATH = Path(os.getenv("DATABASE_PATH", str(Path(__file__).parent / "data/todo.db")))


@contextmanager
def database():
    # Соединение создаётся для одной операции и обязательно закрывается.
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    try:
        with connection:  # commit при успехе, rollback при исключении
            yield connection
    finally:
        connection.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with database() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT,
                completed INTEGER NOT NULL DEFAULT 0 CHECK (completed IN (0, 1))
            )
        """)
    yield


app = FastAPI(title="ToDo Service", version="1.0.0", lifespan=lifespan)


class ItemInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    completed: bool = False


class Item(ItemInput):
    id: int


def find_item(connection: sqlite3.Connection, item_id: int):
    row = connection.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    return dict(row)


@app.post("/items", response_model=Item, status_code=status.HTTP_201_CREATED)
def create_item(item: ItemInput):
    """Создать задачу. По умолчанию completed=false."""
    with database() as connection:
        cursor = connection.execute(
            "INSERT INTO items (title, description, completed) VALUES (?, ?, ?)",
            (item.title, item.description, item.completed),
        )
        return find_item(connection, cursor.lastrowid)


@app.get("/items", response_model=list[Item])
def list_items():
    """Получить все задачи в порядке их создания."""
    with database() as connection:
        rows = connection.execute("SELECT * FROM items ORDER BY id").fetchall()
        return [dict(row) for row in rows]


@app.get("/items/{item_id}", response_model=Item)
def get_item(item_id: int):
    with database() as connection:
        return find_item(connection, item_id)


@app.put("/items/{item_id}", response_model=Item)
def update_item(item_id: int, item: ItemInput):
    """Полностью заменить поля задачи. ID остаётся прежним."""
    with database() as connection:
        cursor = connection.execute(
            "UPDATE items SET title = ?, description = ?, completed = ? WHERE id = ?",
            (item.title, item.description, item.completed, item_id),
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Задача не найдена")
        return find_item(connection, item_id)


@app.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(item_id: int):
    with database() as connection:
        cursor = connection.execute("DELETE FROM items WHERE id = ?", (item_id,))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Задача не найдена")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
