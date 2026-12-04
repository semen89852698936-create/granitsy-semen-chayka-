(() => {
"use strict";
let config=null, pending=false;
function draw(){
 const panel=document.querySelector("[data-review-quota]");
 if(!panel)return;
 const q=config?.review_quota;
 const valid=q?.initialized===true&&Number.isSafeInteger(q.included)&&q.included>=20&&Number.isInteger(q.remaining)&&q.remaining>=0&&q.remaining<=q.included&&q.used===q.included-q.remaining;
 panel.hidden=false;
 panel.querySelector("[data-quota-values]").hidden=!valid;
 const msg=panel.querySelector("[data-quota-message]");
 msg.hidden=valid;
 msg.textContent=pending?"Проверяем остаток…":config?.available?"Остаток пока не подтверждён.":"Индивидуальные разборы пока недоступны.";
 panel.querySelector("[data-review-account]").hidden=config?.available!==true;
 if(!valid)return;
 panel.querySelector("[data-remaining]").textContent=String(q.remaining);
 panel.querySelector("[data-quota-total]").textContent="из "+q.included+" осталось";
 panel.querySelector("[data-quota-used]").textContent="Использовано "+q.used+" разборов";
 const track=panel.querySelector(".quota-track");
 track.setAttribute("aria-valuemax",String(q.included));
 track.setAttribute("aria-valuenow",String(q.remaining));
 track.firstElementChild.style.width=(100*q.remaining/q.included)+"%";
}
async function refresh(){
 if(pending)return;
 pending=true;config=null;draw();
 try{const r=await fetch("/api/v2/feedback/status",{credentials:"same-origin",cache:"no-store"});if(r.ok)config=await r.json()}catch{}
 finally{pending=false;draw()}
}
const nav=document.querySelector(".nav");
if(nav)new MutationObserver(records=>{if(records.some(r=>Array.from(r.addedNodes).some(n=>n.nodeType===1&&n.matches("[data-review-quota]"))))draw()}).observe(nav,{childList:true});
window.addEventListener("pageshow",refresh);
document.addEventListener("visibilitychange",()=>{if(!document.hidden)refresh()});
refresh();
})();
