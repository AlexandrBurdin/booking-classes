"""Integration checks with two real HTTP processes and disposable databases."""
import base64
import concurrent.futures
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from contextlib import ExitStack

ROOT = Path(__file__).parent.resolve()
TARGET = "http://127.0.0.1:18100"
def call(method, path, body=None, login="teacher:seminar-demo"):
    headers = {"Content-Type":"application/json"}
    if login:
        headers["Authorization"] = "Basic "+base64.b64encode(login.encode()).decode()
    req = Request(TARGET+path, data=None if body is None else json.dumps(body).encode(),
                  method=method, headers=headers)
    try:
        with urlopen(req, timeout=10) as res:
            return res.status, json.loads(res.read() or b"null")
    except HTTPError as exc:
        return exc.code, json.loads(exc.read())

def start(service, port, env, stack):
    p = subprocess.Popen([sys.executable,"-m","uvicorn",service+":app","--port",str(port)],
                         cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    def stop():
        if p.poll() is None:
            p.terminate()
            p.wait(timeout=10)
    stack.callback(stop)
    for _ in range(100):
        if p.poll() is not None:
            raise RuntimeError(f"Не удалось запустить {service} на порту {port}")
        try:
            with urlopen(f"http://127.0.0.1:{port}/openapi.json", timeout=.4):
                return stop
        except (URLError,TimeoutError):
            time.sleep(.1)
    raise RuntimeError("Запуск превысил 10 секунд")

def check(label, condition):
    if not condition:
        raise AssertionError(label)
    print("OK",label)

def main():
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
        env = dict(os.environ, CATALOG_DB=tmp+"/rooms.db", BOOKING_DB=tmp+"/booking.db",
                   CATALOG_URL="http://127.0.0.1:18101",TEACHER_PASSWORD="seminar-demo",TUTOR_PASSWORD="lab-demo")
        stop_catalog=start("catalog",18101,env,stack)
        stop_booking=start("booking",18100,env,stack)
        first=datetime.now(timezone.utc).replace(microsecond=0)+timedelta(days=2)
        start_at,end_at,after=[(first+timedelta(hours=i)).isoformat() for i in range(3)]
        data=dict(room_id=305,start=start_at,end=end_at,people=20,title="Программирование")
        query="/api/rooms?"+urlencode(dict(start=start_at,end=end_at,seats=20,kind="Лаборатория"))
        check("Доступ без входа: 401",call("GET","/api/bookings",login=None)[0]==401)
        check("Тип и вместимость", [r["id"] for r in call("GET",query)[1]]==[305])
        check("Неизвестное помещение: 404",call("POST","/api/bookings",dict(data,room_id=999))[0]==404)
        check("Превышение вместимости: 422",call("POST","/api/bookings",dict(data,people=25))[0]==422)
        check("Нулевая длительность: 422",call("POST","/api/bookings",dict(data,end=start_at))[0]==422)
        check("Прошедшее начало: 422",call("POST","/api/bookings",dict(data,start="2020-01-01T10:00:00Z"))[0]==422)
        with concurrent.futures.ThreadPoolExecutor(12) as pool:
            result=list(pool.map(lambda _: call("POST","/api/bookings",data),range(12)))
        check("Гонка: 1 × 201 и 11 × 409",sorted(s for s,_ in result)==[201]+[409]*11)
        key=next(body["id"] for code,body in result if code==201)
        check("Занятая лаборатория исчезла из выдачи",call("GET",query)==(200,[]))
        check("Касание границ разрешено",call("POST","/api/bookings",dict(data,start=end_at,end=after))[0]==201)
        check("Изоляция личного списка",call("GET","/api/bookings",login="tutor:lab-demo")== (200,[]))
        check("Отмена чужой брони: 404",call("DELETE",f"/api/bookings/{key}",login="tutor:lab-demo")[0]==404)
        stop_booking()
        start("booking",18100,env,stack)
        check("Сохранность после перезапуска",len(call("GET","/api/bookings")[1])==2)
        stop_catalog()
        check("Отказ каталога: 503",call("POST","/api/bookings",data)[0]==503)
        check("Список доступен без каталога",len(call("GET","/api/bookings")[1])==2)
        check("Отмена собственной брони: 204",call("DELETE",f"/api/bookings/{key}")[0]==204)
        start("catalog",18101,env,stack)
        check("Освобождённый интервал снова доступен",len(call("GET",query)[1])==1)
if __name__=="__main__":
    main()
