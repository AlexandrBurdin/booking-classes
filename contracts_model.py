"""Public JSON shapes shared at build time; no database handles."""
from pydantic import BaseModel

class Room(BaseModel):
    id: int
    code: str
    kind: str
    seats: int
    equipment: str
    building: str

class Created(BaseModel):
    id: int

class AgendaItem(BaseModel):
    id: int
    room_id: int
    start: int
    end: int
    people: int
    title: str
