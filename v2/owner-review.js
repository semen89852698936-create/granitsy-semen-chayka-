"use strict";
const form = document.getElementById("review");
const submit = document.getElementById("submit");
const status = document.getElementById("status");
const result = document.getElementById("result");
const usage = document.getElementById("usage");
const remaining = document.getElementById("remaining");
function showRemaining(n) {
  if (Number.isInteger(n)) {
    remaining.textContent = "Осталось тестовых попыток: " + n;
    submit.disabled = n === 0;
  }
}
fetch("/api/v2/owner-review/status", {cache:"no-store"}).then(r=>r.json()).then(d=>showRemaining(d.remaining)).catch(()=>{status.textContent="Не удалось проверить лимит.";});
form.addEventListener("submit", async e=>{
  e.preventDefault();
  if (submit.disabled) return;
  submit.disabled=true;
  status.textContent="Генерация разбора…";
  result.textContent=""; usage.textContent="";
  let left;
  try {
    const r=await fetch("/api/v2/owner-review",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({message:document.getElementById("message").value,synthetic_consent:document.getElementById("consent").checked}),cache:"no-store"});
    const d=await r.json(); left=d.remaining;
    if (!r.ok) {status.textContent=d.error || "Запрос не выполнен."; return;}
    result.textContent=d.text;
    status.textContent=d.style_warning?"Получен ответ. Обнаружено запрещённое тире.":"Ответ получен.";
    const labels={prompt_tokens:"Входящие",completion_tokens:"Исходящие (включая рассуждения, если есть)",total_tokens:"Всего",reasoning_tokens:"Из них рассуждения"};
    usage.textContent=Object.entries(d.usage || {}).map(([k,v])=>labels[k]+": "+v).join(" · ");
  } catch { status.textContent="Не удалось получить ответ. Автоматический повтор не выполнялся."; }
  finally {submit.disabled=false;showRemaining(left);}
});