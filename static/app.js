const el = id => document.getElementById(id);
let authorization = "", current = null, revision = 0;
const day = new Date(Date.now()+27*3600000).toISOString().slice(0,10);
el("day").value=day;
function message(s){el("status").textContent=s;}
function node(tag,text){const n=document.createElement(tag); n.textContent=text; return n;}
async function api(path, options={}){
  const res=await fetch(path,{...options,headers:{"Authorization":authorization,"Content-Type":"application/json"}});
  if(!res.ok){const data=await res.json();throw Error(typeof data.detail==="string"?data.detail:"Проверьте параметры запроса");}
  return res.status===204?null:res.json();
}
function view(mine){
  el("mine").hidden=!mine;el("search").hidden=mine;
  el("sTab").setAttribute("aria-selected",String(!mine));el("mTab").setAttribute("aria-selected",String(mine));message("");
}
async function search(){
  const stamp=++revision;view(false); el("rooms").replaceChildren();
  const slot={start:el("day").value+"T"+el("from").value+":00+03:00",end:el("day").value+"T"+el("until").value+":00+03:00",seats:el("seats").value,kind:el("kind").value};
  try{
    const rows=await api("/api/rooms?"+new URLSearchParams(slot));
    if(stamp!==revision)return;
    el("found").textContent="Найдено помещений: "+rows.length;
    for(const room of rows){
      const card=node("article",""),button=node("button","Забронировать");
      card.append(node("small",room.kind+" · "+room.building),node("h3",room.code),node("p",room.seats+" мест · "+room.equipment),button);
      button.onclick=()=>{current={room_id:room.id,start:slot.start,end:slot.end,people:Number(slot.seats)};
        el("summary").textContent=room.code+" · "+slot.start.slice(0,10)+" · "+slot.start.slice(11,16)+"–"+slot.end.slice(11,16)+" МСК · "+slot.seats+" чел.";
        el("reason").textContent="";el("title").value="";el("modal").showModal();};el("rooms").append(card);
    }
    if(!rows.length)message("Подходящих помещений нет. Измените время или фильтры.");
  }catch(e){if(stamp===revision)message(e.message);}
}
function format(t){return new Intl.DateTimeFormat("ru-RU",{timeZone:"Europe/Moscow",day:"2-digit",month:"2-digit",year:"numeric",hour:"2-digit",minute:"2-digit"}).format(t*1000);}
async function agenda(){
  const stamp=++revision;view(true); el("agenda").replaceChildren();
  try{const rows=await api("/api/bookings");if(stamp!==revision)return;
    if(!rows.length)message("У вас пока нет броней.");
    for(const row of rows){const card=node("article",""),button=node("button","Отменить бронь");
      card.append(node("small","Бронь № "+row.id+" · Помещение № "+row.room_id),node("h3",row.title),node("p",format(row.start)+" — "+format(row.end)+" · "+row.people+" чел."),button);
      button.onclick=async()=>{if(!confirm("Отменить бронь на занятие «"+row.title+"»?"))return;
        try{await api("/api/bookings/"+row.id,{method:"DELETE"});await agenda();message("Бронь отменена.");}catch(e){message(e.message);}};el("agenda").append(card);}
  }catch(e){message(e.message);}
}
el("credentials").onsubmit=async ev=>{ev.preventDefault();const form=ev.target;
  try{authorization="Basic "+btoa(form.elements.login.value+":"+form.elements.password.value);
    await api("/api/bookings");form.reset();el("login").hidden=true;el("workspace").hidden=false;el("exit").hidden=false;await search();
  }catch(e){message(e.message);}};
el("filters").onsubmit=ev=>{ev.preventDefault();search();};
el("filters").oninput=()=>{revision++;el("rooms").replaceChildren();el("found").textContent="Результаты поиска";message("Нажмите «Найти», чтобы обновить список.");};
el("reservation").onsubmit=async ev=>{ev.preventDefault();const submit=ev.submitter;submit.disabled=true;
  try{const data=await api("/api/bookings",{method:"POST",body:JSON.stringify({...current,title:el("title").value})});
    el("modal").close();await agenda();message("Бронь № "+data.id+" подтверждена.");}catch(e){el("reason").textContent=e.message;}finally{submit.disabled=false;}};
el("sTab").onclick=search;el("mTab").onclick=agenda;el("back").onclick=()=>el("modal").close();el("exit").onclick=()=>location.reload();
