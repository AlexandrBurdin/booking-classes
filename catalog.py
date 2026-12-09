"""Read-only room catalog. Its database belongs exclusively to this service."""
import os
import sqlite3
from contextlib import closing, asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, Query

from contracts_model import Room

DB = Path(os.getenv("CATALOG_DB", "data/catalog.sqlite"))
ROOMS = [
    (101, "А-101", "Аудитория", 60, "Проектор, доска", "Главный корпус"),
    (204, "А-204", "Аудитория", 32, "Панель, доска", "Главный корпус"),
    (305, "Б-305", "Лаборатория", 24, "ПК, проектор", "Инженерный корпус"),
    (312, "Б-312", "Лаборатория", 16, "Осциллографы, стенды", "Инженерный корпус"),
]
@asynccontextmanager
async def lifespan(app):
    DB.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS room(
            id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, kind TEXT NOT NULL,
            seats INTEGER NOT NULL CHECK(seats>0), equipment TEXT NOT NULL, building TEXT NOT NULL)""")
        db.executemany("INSERT OR IGNORE INTO room VALUES(?,?,?,?,?,?)", ROOMS)
    yield

app = FastAPI(title="Каталог помещений", lifespan=lifespan)

def select(sql, args):
    with closing(sqlite3.connect(DB)) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute(sql, args)]

@app.get("/rooms", response_model=list[Room])
def rooms(seats: int = Query(1, ge=1), kind: str = ""):
    return select("SELECT * FROM room WHERE seats>=? AND (?='' OR kind=?) ORDER BY code",
                  (seats, kind, kind))

@app.get("/rooms/{room_id}", response_model=Room)
def room(room_id: int):
    rows = select("SELECT * FROM room WHERE id=?", (room_id,))
    if not rows:
        raise HTTPException(404, "Помещение не найдено")
    return rows[0]
