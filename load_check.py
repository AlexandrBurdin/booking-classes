"""Synthetic pilot-size search benchmark with isolated files; run after check.py."""
import concurrent.futures
import math
import os
import sqlite3
import tempfile
import time
from contextlib import ExitStack, closing
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from check import start, call

def main():
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
        env=dict(os.environ,CATALOG_DB=tmp+"/catalog.db",BOOKING_DB=tmp+"/booking.db",
                 CATALOG_URL="http://127.0.0.1:18101",TEACHER_PASSWORD="seminar-demo")
        start("catalog",18101,env,stack)
        start("booking",18100,env,stack)
        tomorrow=datetime.now(timezone.utc).replace(microsecond=0)+timedelta(days=1)
        epoch=int(tomorrow.timestamp())
        with closing(sqlite3.connect(env["CATALOG_DB"])) as db,db:
            db.executemany("INSERT INTO room VALUES(?,?,?,?,?,?)",
                [(1000+i,f"Т-{i}","Аудитория",30,"Доска","Тестовый корпус") for i in range(96)])
            ids=[r[0] for r in db.execute("SELECT id FROM room")]
        with closing(sqlite3.connect(env["BOOKING_DB"])) as db,db:
            db.executemany("INSERT INTO booking(room_id,owner,start,end,people,title) VALUES(?,?,?,?,?,?)",
                [(key,"teacher",epoch+j*7200,epoch+j*7200+3600,10,"Тест") for key in ids for j in range(100)])
        urls=[]
        for i in range(20):
            t=tomorrow+timedelta(hours=i)
            urls.append("/api/rooms?"+urlencode({"start":t.isoformat(),"end":(t+timedelta(minutes=30)).isoformat(),"seats":20}))
        for path in urls:
            assert call("GET",path)[0]==200
        stop=time.monotonic()+30
        def client(index):
            durations=[]
            errors=0
            while time.monotonic()<stop:
                before=time.monotonic()
                try:
                    code,_=call("GET",urls[index%len(urls)])
                    if code==200:
                        durations.append(time.monotonic()-before)
                    else:
                        errors+=1
                except OSError:
                    errors+=1
                index+=1
            return durations,errors
        with concurrent.futures.ThreadPoolExecutor(20) as pool:
            result=list(pool.map(client,range(20)))
        durations=sorted(n for values,_ in result for n in values)
        errors=sum(count for _,count in result)
        print(f"success={len(durations)} errors={errors} p95_ms={durations[math.ceil(.95*len(durations))-1]*1000:.1f}")
if __name__=="__main__":
    main()
