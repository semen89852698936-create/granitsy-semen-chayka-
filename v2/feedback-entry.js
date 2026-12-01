(() => {
"use strict";
const consultation=document.currentScript?.dataset.consultation==="1";
const allowed=/^(?:(?:case|follow|task):(?:[0-9]|1[01])-[0-9]|survey:(?:[0-9]|[12][0-9])|map:[0-7]|guide:[0-2]:[0-7])$/;
function source(field){
  if(field.id==="dialogue-own")return "dialogue:"+chapter+":"+(Number(dialogueState(chapter).step)||0);
  if(/^map-[0-7]$/.test(field.id))return "map-field:"+field.id.slice(4);
  if(/^guide-[0-5]$/.test(field.id))return "guide-field:"+mode+":"+field.id.slice(6);
  const own=field.dataset.ownKey;
  if(own&&allowed.test(own))return own;
  return null;
}
function add(){
  const nav=document.querySelector(".nav");
  if(nav&&!nav.querySelector("[data-feedback-link]")){
    const b=document.createElement("button");b.type="button";b.dataset.feedbackLink="";b.textContent="✉ Индивидуальные разборы";b.addEventListener("click",()=>location.assign("/v2/feedback"));nav.append(b);
  }
  if(consultation&&nav&&!nav.querySelector("[data-consultation-link]")){
    const b=document.createElement("button");b.type="button";b.dataset.consultationLink="";b.textContent="Записаться на бесплатную консультацию";b.addEventListener("click",()=>location.assign("/v2/consultation"));nav.append(b);
  }
  for(const field of document.querySelectorAll("textarea[data-own-key],#dialogue-own,textarea[id^=map-],textarea[id^=guide-]")){
    const key=source(field);if(!key||field.dataset.feedbackAttached)continue;
    field.dataset.feedbackAttached="1";
    const b=document.createElement("button");b.type="button";b.className="secondary";b.textContent="Отправить свой ответ на разбор";
    b.addEventListener("click",()=>{
      const answer=field.value.trim(),id=source(field);
      if(!answer||!id){field.focus();return}
      // Only after this explicit click; no network submission until separate consent.
      try{sessionStorage.setItem("granitsy-feedback-transfer",JSON.stringify({source:id,answer}))}catch{}
      location.assign("/v2/feedback?source="+encodeURIComponent(id));
    });
    field.insertAdjacentElement("afterend",b);
  }
}
new MutationObserver(add).observe(document.getElementById("app"),{childList:true,subtree:true});
add();
})();