"""Reservation service and public web entry point."""
import json
import os
import secrets
import sqlite3
import time
from contextlib import asynccontextmanager, closing
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen
from typing import Annotated
from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from contracts_model import Room, Created, AgendaItem

DB = Path(os.getenv("BOOKING_DB", "data/booking.sqlite"))
CATALOG = os.getenv("CATALOG_URL", "http://127.0.0.1:8101")
USERS = {"teacher": os.getenv("TEACHER_PASSWORD", "seminar-demo"),
         "tutor": os.getenv("TUTOR_PASSWORD", "lab-demo")}
auth = HTTPBasic()

def identity(creds: Annotated[HTTPBasicCredentials, Depends(auth)]):
    expected = USERS.get(creds.username)
    if expected is None or not secrets.compare_digest(expected.encode(), creds.password.encode()):
        raise HTTPException(401, "Проверьте логин и пароль")
    return creds.username

User = Annotated[str, Depends(identity)]

@asynccontextmanager
async def lifespan(app):
    DB.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DB)) as db, db:
        db.executescript("""CREATE TABLE IF NOT EXISTS booking(
            id INTEGER PRIMARY KEY, room_id INTEGER NOT NULL, owner TEXT NOT NULL,
            start INTEGER NOT NULL, end INTEGER NOT NULL CHECK(end>start),
            people INTEGER NOT NULL CHECK(people>0), title TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS slot ON booking(room_id,start,end);
            CREATE INDEX IF NOT EXISTS agenda ON booking(owner,start);""")
    yield

app = FastAPI(title="Бронирование кампуса", lifespan=lifespan)

def catalog(path):
    try:
        with urlopen(CATALOG + path, timeout=2) as res:
            return json.load(res)
    except HTTPError as exc:
        if exc.code == 404:
            raise HTTPException(404, "Помещение не найдено") from exc
        raise HTTPException(503, "Каталог временно недоступен") from exc
    except (URLError, TimeoutError, ValueError, OSError) as exc:
        raise HTTPException(503, "Каталог временно недоступен") from exc

def interval(start, end):
    if start.tzinfo is None or end.tzinfo is None:
        raise HTTPException(422, "Передайте время с часовым поясом")
    a, b = int(start.timestamp()), int(end.timestamp())
    if a < time.time() or b <= a:
        raise HTTPException(422, "Выберите будущий интервал с окончанием после начала")
    return a, b

class Reservation(BaseModel):
    room_id: int
    start: datetime
    end: datetime
    people: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=100)

@app.get("/api/rooms", response_model=list[Room])
def available(user: User, start: datetime, end: datetime,
              seats: int = Query(1, ge=1), kind: str = ""):
    a, b = interval(start, end)
    rows = catalog("/rooms?" + urlencode({"seats": seats, "kind": kind}))
    with closing(sqlite3.connect(DB)) as db:
        busy = {r[0] for r in db.execute(
            "SELECT DISTINCT room_id FROM booking WHERE start<? AND end>?", (b, a))}
    return [r for r in rows if r["id"] not in busy]

@app.post("/api/bookings", status_code=201, response_model=Created)
def reserve(item: Reservation, user: User):
    a, b = interval(item.start, item.end)
    title = item.title.strip()
    if not title:
        raise HTTPException(422, "Введите название занятия")
    room = catalog(f"/rooms/{item.room_id}")
    if item.people > room["seats"]:
        raise HTTPException(422, "В помещении недостаточно мест")
    with closing(sqlite3.connect(DB, timeout=5)) as db, db:
        try:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM booking WHERE room_id=? AND start<? AND end>? LIMIT 1",
                          (item.room_id, b, a)).fetchone():
                raise HTTPException(409, "Время уже занято. Обновите поиск.")
            cur = db.execute("INSERT INTO booking(room_id,owner,start,end,people,title) VALUES(?,?,?,?,?,?)",
                             (item.room_id, user, a, b, item.people, title))
            return {"id": cur.lastrowid}
        except sqlite3.OperationalError as exc:
            if "locked" in str(exc):
                raise HTTPException(503, "Хранилище занято. Повторите поиск.") from exc
            raise

@app.get("/api/bookings", response_model=list[AgendaItem])
def mine(user: User):
    with closing(sqlite3.connect(DB)) as db:
        db.row_factory = sqlite3.Row
        return [dict(r) for r in db.execute(
            "SELECT id,room_id,start,end,people,title FROM booking WHERE owner=? ORDER BY start,id", (user,))]

@app.delete("/api/bookings/{booking_id}", status_code=204)
def cancel(booking_id: int, user: User):
    with closing(sqlite3.connect(DB)) as db, db:
        cur = db.execute("DELETE FROM booking WHERE id=? AND owner=?", (booking_id, user))
        if not cur.rowcount:
            raise HTTPException(404, "Бронь не найдена")
    return Response(status_code=204)

app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="web")
