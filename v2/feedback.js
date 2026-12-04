(() => {
"use strict";
const $=id=>document.getElementById(id);
const base="/api/v2/feedback";
const status=(s)=>{$("status").textContent=s};
const date=n=>new Date(n*1000).toLocaleString("ru-RU");
const labels={pending:"Ожидает проверки",approved_waiting:"Одобрен, ожидает публикации",available:"Ответ готов",delayed:"Ответ задерживается",cancelled:"Удалено"};
let current=null, offset=0, policy=null, catalogue=new Map(), requestId=null, lastPayload=null;
async function api(path,method="GET",data){
  const res=await fetch(base+path,{method,credentials:"same-origin",cache:"no-store",headers:data?{"Content-Type":"application/json"}:{},...(data?{body:JSON.stringify(data)}:{})});
  const result=await res.json();
  if(!res.ok){const e=new Error(result.error||"Не удалось выполнить запрос.");e.code=res.status;throw e}
  return result;
}
function busy(button,fn){return async event=>{event?.preventDefault();if(button.disabled)return;button.disabled=true;try{await fn()}catch(e){status(e.message)}finally{button.disabled=false}}}
function items(list,open){
  const host=$("queue");host.replaceChildren();
  if(!list.length){host.textContent="Пока нет обращений.";return}
  for(const item of list){const row=document.createElement("div");row.className="item";const text=document.createElement("span");text.textContent=(catalogue.get(item.source)?.title?catalogue.get(item.source).title+" · ":"")+date(item.submitted_at)+" · "+(labels[item.status]||item.status);const button=document.createElement("button");button.type="button";button.className="secondary";button.textContent="Открыть";button.addEventListener("click",busy(button,()=>open(item.id)));row.append(text,button);host.append(row)}
}
if(document.body.dataset.role==="author"){
  async function load(){
    const result=await api("/author/queue?offset="+offset);
    $("login").hidden=true;$("cabinet").hidden=false;
    $("consult-link").hidden=true;$("invite-row").hidden=!result.consultations;items(result.items,open);$("prev").disabled=offset===0;$("next").disabled=result.items.length<50;
  }
  async function open(id){
    const d=await api("/author/requests/"+encodeURIComponent(id));
    current=id;$("detail").hidden=false;
    const c=d.source_context||{};$("context").textContent=[c.title,c.question,c.context].filter(Boolean).join("\n\n")||d.payload.source;
    $("answer").textContent=d.payload.answer;$("reply").value=d.reply||"";$("confirm").checked=false;$("invite").checked=false;
    $("generate-draft").hidden=!d.ai_draft_available;$("approve").disabled=!!d.approved;$("approve-form").hidden=!!d.approved;status("");
  }
  $("login-form").addEventListener("submit",busy($("login-form").querySelector("button"),async()=>{
    await api("/author/login","POST",{password:$("password").value});$("password").value="";await load();status("");
  }));
  $("refresh").addEventListener("click",busy($("refresh"),load));
  $("logout").addEventListener("click",busy($("logout"),async()=>{await api("/author/logout","POST",{});current=null;$("reply").value="";$("answer").textContent="";$("context").textContent="";$("queue").replaceChildren();$("detail").hidden=true;$("cabinet").hidden=true;$("login").hidden=false;status("Выход выполнен.")}));
  $("prev").addEventListener("click",async()=>{offset=Math.max(0,offset-50);try{await load()}catch(e){status(e.message)}});
  $("next").addEventListener("click",async()=>{offset+=50;try{await load()}catch(e){status(e.message)}});
  $("generate-draft").addEventListener("click",busy($("generate-draft"),async()=>{
    const id=current;if(!id||$("generate-draft").hidden)return;
    if($("reply").value.trim()&&!window.confirm("Заменить текущий текст новым черновиком?"))return;
    $("confirm").checked=false;status("Готовим черновик…");
    const result=await api("/author/requests/"+encodeURIComponent(id)+"/draft","POST",{});
    if(current!==id||$("approve-form").hidden)return;
    $("reply").value=result.draft;$("confirm").checked=false;status("Черновик готов. Проверь и отредактируй его перед одобрением.");
  }));
  $("reply").addEventListener("input",()=>{$("confirm").checked=false});
  $("approve-form").addEventListener("submit",busy($("approve"),async()=>{
    if(!current||!$("confirm").checked)return;
    await api("/author/requests/"+encodeURIComponent(current)+"/approve","POST",{text:$("reply").value,confirm:true,consultation_invited:!$("invite-row").hidden&&$("invite").checked});
    current=null;$("reply").value="";$("answer").textContent="";$("context").textContent="";$("detail").hidden=true;await load();status("Ответ одобрен. Он будет доступен участнику после установленного срока.");
  }));
  load().catch(e=>{if(e.code!==401)status(e.message)});
}else{
  let externalAI=false, reviewMail=false;
  let transfer=null;try{const raw=sessionStorage.getItem("granitsy-feedback-transfer");sessionStorage.removeItem("granitsy-feedback-transfer");if(raw)transfer=JSON.parse(raw)}catch{}
  async function load(){const r=await api("/requests");items(r.items,open)}
  async function open(id){const r=await api("/requests/"+encodeURIComponent(id));current=id;$("detail").hidden=false;$("submitted").textContent=r.answer||"";$("review").textContent=r.text||r.message||labels[r.status]||r.status;$("signature").textContent=r.signature||"";$("invite").hidden=!(r.consultation_invited&& !$("consult-link").hidden);$("cancel").hidden=r.status==="cancelled";}
  $("refresh").addEventListener("click",busy($("refresh"),async()=>{await load();if(current)await open(current)}));
  $("cancel").addEventListener("click",busy($("cancel"),async()=>{
    if(!current||!window.confirm("Удалить отправленный ответ и полученный разбор?"))return;
    await api("/requests/"+encodeURIComponent(current),"DELETE");current=null;$("submitted").textContent="";$("review").textContent="";$("signature").textContent="";$("detail").hidden=true;await load();status("Содержимое обращения удалено.");
  }));
  $("send-form").addEventListener("submit",busy($("send"),async()=>{
    if(!policy||!$("consent").checked)return;
    const payload={source:$("source").value,answer:$("answer").value.trim(),consent:true,policy_version:policy,urgent:false};
    if(externalAI&&$("ai-consent").checked)payload.ai_consent=true;
    const signature=JSON.stringify(payload);
    if(signature!==lastPayload){requestId=crypto.randomUUID();lastPayload=signature}
    const result=await api("/requests","POST",{...payload,request_id:requestId});
    // Exercise progress is local; record it only after the server accepts the request.
    if(reviewMail&&/^task:(?:[0-9]|1[01])-[0-9]$/.test(payload.source)&&typeof result.id==="string"&&result.id){
      try{
        const key="granitsy-v2-cases-20261129",stored=JSON.parse(localStorage.getItem(key)||"{}");
        stored.drafts=stored.drafts||{};
        stored.drafts[payload.source]={...stored.drafts[payload.source],choice:-1,reviewRequestId:result.id,reviewSubmitted:true};
        const own="own:"+payload.source;
        stored.drafts[own]={...stored.drafts[own],text:payload.answer,active:true};
        localStorage.setItem(key,JSON.stringify(stored));
      }catch{}
    }
    $("answer").value="";$("consent").checked=false;$("ai-consent").checked=false;lastPayload=null;requestId=null;
    status(reviewMail?"Обращение принято. Разбор будет отправлен на почту после проверки автором.":"Ответ отправлен. Разбор появится здесь после авторского одобрения.");await load();await open(result.id);
  }));
  (async()=>{
    const [config,source]=await Promise.all([api("/status"),api("/sources")]);
    policy=config.policy_version;
    $("consult-link").hidden=!config.consultations;
    $("safety").textContent=config.safety;
    externalAI=config.external_ai===true;
    reviewMail=config.review_mail===true;
    $("delivery-note").textContent=reviewMail?"Индивидуальный разбор, проведенный автором курса Семёном Чайкой, будет отправлен на вашу почту. Ориентировочный срок ожидания ответа - до двух часов.":"Индивидуальный разбор появится после проверки автором.";
    $("delivery-note").hidden=false;
    $("ai-consent-row").hidden=!externalAI;$("ai-consent").disabled=!externalAI;
    $("consent-text").textContent+=" Срок хранения на сервере: "+config.retention_days+" дней. "+(reviewMail?" Ответ отправляется на почту вашего аккаунта.":"");
    if(config.privacy_url){const u=new URL(config.privacy_url);if(u.protocol==="https:"){$("privacy").href=u.href;$("privacy").hidden=false}}
    for(const item of source.items){catalogue.set(item.id,item);const o=document.createElement("option");o.value=item.id;o.textContent=item.title+" · "+item.question;$("source").append(o)}
    const selected=new URLSearchParams(location.search).get("source");
    if(catalogue.has(selected))$("source").value=selected;
    if(transfer?.source===selected&&catalogue.has(transfer.source)&&typeof transfer.answer==="string")$("answer").value=transfer.answer.slice(0,4000);
    $("send").disabled=false;await load();
  })().catch(e=>status(e.message));
}
})();