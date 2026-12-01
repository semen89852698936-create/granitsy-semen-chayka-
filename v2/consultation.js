(() => {
"use strict";
const $=id=>document.getElementById(id);
const base="/api/v2/feedback";
const status=x=>$("status").textContent=x;
const author=document.body.dataset.role==="author";
const labels={pending:"Ожидает согласования",proposed:"Предложено время",accepted:"Участник согласился, ожидается подтверждение автора",confirmed:"Время согласовано автором",cancelled:"Отменено"};
const zone=Intl.DateTimeFormat().resolvedOptions().timeZone;
const fmt=t=>new Date(t*1000).toLocaleString("ru-RU",{dateStyle:"medium",timeStyle:"short",timeZone:zone})+" ("+zone+")";
const path=author?"/author/consultations":"/consultations";
let current=null, offset=0, policy=null,last=null,requestId=null;
async function api(url,method="GET",data){const r=await fetch(base+url,{method,credentials:"same-origin",cache:"no-store",headers:data?{"Content-Type":"application/json"}:{},...(data?{body:JSON.stringify(data)}:{})});const d=await r.json();if(!r.ok){const e=new Error(d.error||"Ошибка запроса.");e.code=r.status;throw e}return d}
function busy(button,fn){return async e=>{e.preventDefault();if(button.disabled)return;button.disabled=true;try{await fn()}catch(err){status(err.message)}finally{button.disabled=false}}}
async function load(){
  const r=await api(path+(author?"?offset="+offset:""));
  if(author){$("login").hidden=true;$("cabinet").hidden=false;$("prev").disabled=offset===0;$("next").disabled=r.items.length<50}
  $("queue").replaceChildren();
  if(!r.items.length){$("queue").textContent="Пока нет заявок.";return}
  for(const item of r.items){const row=document.createElement("div");row.className="item";const label=document.createElement("span");label.textContent=fmt(item.submitted_at)+" · "+labels[item.status];const b=document.createElement("button");b.type="button";b.className="secondary";b.textContent="Открыть";b.addEventListener("click",busy(b,()=>open(item.id)));row.append(label,b);$("queue").append(row)}
}
async function open(id){
  const r=await api(path+"/"+encodeURIComponent(id));current=r;$("detail").hidden=false;
  $("info").textContent=[labels[r.status],r.duration_minutes?"Продолжительность: "+r.duration_minutes+" мин.":"",...(r.slots||[]).map(t=>"Предпочтение: "+fmt(t)),r.proposed_at?"Предложенное время: "+fmt(r.proposed_at):""].filter(Boolean).join("\n");
  $("cancel").hidden=r.status==="cancelled";
  if(author){$("propose-form").hidden=!["pending","proposed","accepted"].includes(r.status);$("proposal").value="";$("confirm").hidden=r.status!=="accepted"}else{$("respond").hidden=r.status!=="proposed"}
}
$("zone").textContent=zone;
$("refresh").addEventListener("click",busy($("refresh"),async()=>{await load();if(current)await open(current.id)}));
$("cancel").addEventListener("click",busy($("cancel"),async()=>{
  if(!current||!window.confirm("Отменить эту заявку?"))return;
  if(author)await api(path+"/"+encodeURIComponent(current.id),"POST",{action:"cancel",slot:null,confirm:true});
  else await api(path+"/"+encodeURIComponent(current.id),"DELETE");
  current=null;$("detail").hidden=true;$("info").textContent="";await load();status("Заявка отменена.");
}));
if(author){
  $("prev").addEventListener("click",async()=>{offset=Math.max(0,offset-50);try{await load()}catch(e){status(e.message)}});
  $("next").addEventListener("click",async()=>{offset+=50;try{await load()}catch(e){status(e.message)}});
  $("propose-form").addEventListener("submit",busy($("propose"),async()=>{
    if(!current)return;const slot=Math.floor(new Date($("proposal").value).getTime()/1000);
    if(!Number.isFinite(slot)||slot<=Date.now()/1000)throw new Error("Укажи будущую дату.");
    await api(path+"/"+encodeURIComponent(current.id),"POST",{action:"propose",slot,confirm:true});await open(current.id);await load();status("Время предложено. Ожидается ответ участника.");
  }));
  $("confirm").addEventListener("click",busy($("confirm"),async()=>{
    if(!current||!window.confirm("Подтвердить согласованное время консультации?"))return;
    await api(path+"/"+encodeURIComponent(current.id),"POST",{action:"confirm",slot:current.proposed_at,confirm:true});await open(current.id);await load();status("Время согласовано.");
  }));
  load().catch(e=>{if(e.code!==401)status(e.message)});
}else{
  for(const action of ["accept","decline"]){$(action).addEventListener("click",busy($(action),async()=>{
    if(!current)return;await api(path+"/"+encodeURIComponent(current.id)+"/respond","POST",{action,slot:current.proposed_at});await open(current.id);await load();status(action==="accept"?"Время принято. Ожидается подтверждение автора.":"Можно дождаться другого предложения.");
  }))}
  $("form").addEventListener("submit",busy($("send"),async()=>{
    if(!policy||!$("consent").checked)return;
    const slots=[1,2,3].map(n=>$("slot"+n).value).filter(Boolean).map(s=>Math.floor(new Date(s).getTime()/1000));
    if(slots.some(x=>!Number.isFinite(x)||x<=Date.now()/1000)||new Set(slots).size!==slots.length)throw new Error("Выбери разные даты и время в будущем.");
    const payload={timezone:zone,slots,consent:true,policy_version:policy};
    const signature=JSON.stringify(payload);if(last!==signature){requestId=crypto.randomUUID();last=signature}
    const result=await api(path,"POST",{...payload,request_id:requestId});
    $("form").reset();last=null;requestId=null;await load();await open(result.id);status("Заявка отправлена. Встреча ещё не назначена.");
  }));
  (async()=>{const c=await api(path+"/status");policy=c.policy_version;$("duration").textContent="Продолжительность консультации: "+c.duration_minutes+" мин.";$("consent-text").textContent+=" Срок хранения: "+c.retention_days+" дней.";const u=new URL(c.privacy_url);if(u.protocol==="https:"){$("privacy").href=u.href;$("privacy").hidden=false}$("send").disabled=false;await load()})().catch(e=>status(e.message));
}
})();