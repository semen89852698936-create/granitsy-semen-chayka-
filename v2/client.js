(function v2Client(){
  const modes=["partner","mentor","rehearsal","review"];
  const labels=["Собеседник","Наставник","Репетиция разговора","Разбор разговора"];
  const descriptions=["Три раунда разговора по выбранной жизненной ситуации. Собеседник может принять твой ответ, уточнить или возразить.","Введи учебную реплику и получи разбор потребности, возможных последствий и альтернатив.","Опиши предстоящий разговор без личных данных, выбери цель и попробуй ответить в трёх раундах.","Опиши произошедшее без имён и личных сведений. Отдели факты, чувства и предположения."];
  const follow=[
    "Как распределить уход так, чтобы отец был в безопасности, а ты не остался без отдыха?",
    "Какие последствия переезда нужно обсудить с каждым членом семьи? Что из этого зависит от тебя?",
    "Как восстановить доверие, не нарушая приватность людей, которые тебе доверили свои сообщения?",
    "Какие договорённости о доступе в квартиру существуют? Что изменится, если они снова будут нарушены?",
    "Что из родительской помощи было подарком, а что действительно оговаривалось как обязательство?",
    "Где проходит граница между поддержкой друга и оплатой последствий его зависимости?",
    "Что будет с твоей семьёй, если брат не сможет платить? Какая помощь не требует подписывать кредит?",
    "Какие варианты у тебя есть, если отказ от смены угрожает доходу? Что можно подготовить заранее?"
  ];
  const all=chapters.flatMap((c,i)=>c.cases.map((s,j)=>({...s,id:i+"-"+j,chapter:i})));
  const oldPractice=practice,oldExercise=exercise,oldMode=modeView,oldRender=render;
  let ai={mode:0,id:all[0].id,context:"",priority:"Ясность",consent:false,unsafe:false,history:[],draft:"",done:false,busy:false,error:"",status:null};
  let generation=0;
  const safety="Если есть риск насилия, преследования или принуждения, прекрати симуляцию. Не нужно доказывать свою правоту. Обратись за поддержкой с безопасного устройства, а при непосредственной угрозе — в местные экстренные службы, если это безопасно.";
  function reset(m,id){generation++;ai={mode:m,id:id||all[0].id,context:"",priority:"Ясность",consent:false,unsafe:false,history:[],draft:"",done:false,busy:false,error:"",status:null};mode=m;}
  function active(){return view==="mode"&&mode===ai.mode}
  async function refresh(){
    const g=generation;
    try{const r=await fetch("/api/v2/status",{cache:"no-store",credentials:"same-origin"});const s=await r.json();if(g!==generation)return;ai.status=s;}catch(e){if(g!==generation)return;ai.status={available:false,reason:"Сервер ИИ недоступен. Самостоятельная практика продолжает работать."};}
    if(active())render();
  }
  function current(){return all.find(s=>s.id===ai.id)||all[0]}
  function outcome(x){
    if(x.safety)return `<div class="notice" role="status">${esc(x.observation||safety)}</div>`;
    return `<div class="feedback"><strong>Разбор реплики</strong><p>${esc(x.observation)}</p><strong>Возможные последствия</strong><p>${esc(x.tradeoff)}</p><strong>Другой вариант</strong><p>${esc(x.alternative)}</p><strong>Вопрос к себе</strong><p>${esc(x.reflection)}</p></div>`;
  }
  practice=function(){
    return title("Мастерская общения","Тренажёр","Разбирай жизненные ситуации и учись выбирать, не теряя себя и уважения к другим.")+
      `<div class="grid two">${labels.map((l,i)=>`<div class="card"><div class="eyebrow">Режим ${i+1}</div><h3>${l}</h3><p class="muted">${descriptions[i]}</p>${button("Открыть","v2-mode",`data-i="${i}"`,"secondary")}</div>`).join("")}</div><section class="section"><h2>Самостоятельная практика · ${all.length} ситуаций</h2><p class="muted">Доступна независимо от подключения ИИ.</p><div class="list">${chapters.map((c,i)=>`<div class="card"><div class="eyebrow">Глава ${i+1}</div><h3>${esc(c.title)}</h3><div class="actions">${c.cases.map((s,j)=>button(esc(s.title)+(state.cases[i+"-"+j]!==undefined?" ✓":""),"case",`data-i="${i}" data-j="${j}"`,"secondary")).join("")}</div></div>`).join("")}</div></section>`;
  };
  exercise=function(){
    const html=oldExercise(),s=chapters[chapter].cases[caseId],idx=chapter*2+caseId;
    const prompt=(caseId<2?follow[idx]:null)||"Что в этой ситуации действительно зависит от тебя? Какие последствия выбранного решения нужно учесть и какой следующий шаг будет безопасным?";
    return html+(selected>=0?`<div class="card section"><div class="eyebrow">Следующий шаг</div><h3>${esc(prompt)}</h3><p class="muted">Ответь себе или сравни другую стратегию. Не нужно сохранять личные подробности.</p></div>`:"")+(!s.safety?`<div class="actions">${button("Попробовать свои слова с ИИ","v2-case-ai",`data-i="${chapter}" data-j="${caseId}"`,"secondary")}</div>`:"");
  };
  modeView=function(){
    const i=ai.mode,s=ai.status,available=Boolean(s?.available),quota=s?.remaining,canSend=available&&ai.consent&&!ai.busy&&!ai.done&&quota!==0;
    const disabled=ai.history.length||ai.busy?"disabled":"";
    const showScene=i===0?`<label class="field" for="v2-case">Ситуация</label><select id="v2-case" ${disabled}>${all.map(c=>`<option value="${esc(c.id)}" ${c.id===ai.id?"selected":""}>${esc(c.title)}</option>`).join("")}</select><div class="dialogue"><p>${esc(current().scene)}</p></div>`:`<label class="field" for="v2-context">Контекст (без личных данных)</label><textarea maxlength="1200" id="v2-context" ${disabled} placeholder="Что происходит?">${esc(ai.context)}</textarea>`;
    return `<button class="back" data-action="go" data-v="practice">← Тренажёр</button>`+title("Мастерская общения",labels[i],descriptions[i])+`<div class="notice" role="status">${s?available?`${s.owner_test?"Закрытый тест. Осталось запросов на этом стенде: ":"ИИ подключён. Осталось ответов сегодня: "}${esc(quota)}${s.total_remaining!==undefined?"; всего: "+esc(s.total_remaining):""}.`:esc(s.reason):"Проверяем доступность ИИ…"} ${s?.owner_login?'<p><a href="/v2/owner-test">Войти в закрытый тест</a></p>':""} ${!available?button("Обновить","v2-refresh","","secondary"):""}</div><div class="card">${showScene}<label class="field" for="v2-priority">Мой приоритет</label><select id="v2-priority" ${disabled}>${["Ясность","Контакт","Самоуважение","Безопасность"].map(p=>`<option ${ai.priority===p?"selected":""}>${p}</option>`).join("")}</select><p><label><input id="v2-unsafe" type="checkbox" ${ai.unsafe?"checked":""} ${disabled}> Здесь есть риск насилия, угроз или опасного контроля.</label></p><p><label><input id="v2-consent" type="checkbox" ${ai.consent?"checked":""} ${disabled}> Согласен на передачу учебного текста в Yandex AI Studio. Не указываю имена и другие личные данные.</label></p><p class="muted">Реплики живой тренировки не записываются в дневник и не сохраняются сервером курса. ИИ может ошибаться. Это не психотерапия.</p>${button("Остановить разговор","v2-stop","","secondary")}</div>${ai.history.map((h,n)=>`<section class="section"><div class="eyebrow">Ответ ${n+1}</div><div class="card"><strong>Твоя реплика</strong><p class="note">${esc(h.user)}</p></div>${h.result.reaction?`<div class="dialogue"><strong>Собеседник</strong><p>${esc(h.result.reaction)}</p></div>`:""}${outcome(h.result)}</section>`).join("")}${ai.done?`<div class="card section"><h3>Разговор завершён</h3><p>Какая мысль оказалась полезной? Можешь повторить тренировку с другой целью.</p>${button("Начать заново","v2-restart")}</div>`:`<div class="card section"><label class="field" for="v2-draft">${i===0||i===2?"Твоя реплика · раунд "+(ai.history.length+1)+"/3":"Что хочешь разобрать?"}</label><textarea maxlength="1200" id="v2-draft" ${ai.busy?"disabled":""}>${esc(ai.draft)}</textarea><div class="actions"><button class="btn" data-action="v2-send" ${canSend?"":"disabled"}>${ai.busy?"Получаем ответ…":"Отправить ИИ"}</button>${button("Самостоятельный разбор","v2-local","","secondary")}</div><p role="alert" class="muted">${esc(ai.error)}</p><div id="v2-local-result"></div></div>`}`;
  };
  function sync(){
    const val=id=>document.getElementById(id);
    if(val("v2-case"))ai.id=val("v2-case").value;
    if(val("v2-context"))ai.context=val("v2-context").value;
    if(val("v2-priority"))ai.priority=val("v2-priority").value;
    if(val("v2-draft"))ai.draft=val("v2-draft").value;
    if(val("v2-consent"))ai.consent=val("v2-consent").checked;
    if(val("v2-unsafe"))ai.unsafe=val("v2-unsafe").checked;
  }
  function stop(){
    generation++;ai.busy=false;ai.done=true;
    ai.history.push({user:"",result:{safety:true,observation:safety}});render();
  }
  async function send(){
    sync();if(ai.busy||ai.done)return;
    if(ai.unsafe||ai.priority==="Безопасность"){stop();return;}
    if(!ai.consent||!ai.status?.available){ai.error="Нужно согласие и доступный ИИ.";render();return;}
    if(!ai.draft.trim()){ai.error="Напиши реплику.";render();return;}
    const g=generation,message=ai.draft.trim(),body={mode:modes[ai.mode],case_id:ai.id,context:ai.context,priority:ai.priority,consent:ai.consent,unsafe:ai.unsafe,message,history:ai.history.map(h=>({user:h.user,reaction:h.result.reaction||""}))};
    ai.busy=true;ai.error="";render();
    try{
      const r=await fetch("/api/v2/chat",{method:"POST",headers:{"Content-Type":"application/json"},credentials:"same-origin",body:JSON.stringify(body)});
      const result=await r.json();
      if(g!==generation)return;
      if(!r.ok)throw Error(result.error||"Ошибка сервера");
      ai.history.push({user:message,result});ai.draft="";ai.done=Boolean(result.done);
      if(typeof result.remaining==="number")ai.status.remaining=result.remaining;
    }catch(e){if(g===generation)ai.error=e.message||"Ответ не получен.";}
    finally{if(g===generation){ai.busy=false;if(active())render();}}
  }
  document.addEventListener("click",e=>{
    const b=e.target.closest("[data-action]");if(!b)return;const a=b.dataset.action;
    if(!a.startsWith("v2-")){if(view==="mode"&&(a==="go"||a==="chapter"||a==="case")){generation++;ai.history=[];ai.draft="";ai.context="";}return;}
    e.preventDefault();e.stopImmediatePropagation();
    if(a==="v2-mode"||a==="v2-case-ai"){reset(a==="v2-mode"?Number(b.dataset.i):0,a==="v2-case-ai"?b.dataset.i+"-"+b.dataset.j:undefined);go("mode");refresh();}
    if(a==="v2-refresh"){sync();refresh();}
    if(a==="v2-send")send();
    if(a==="v2-stop"){sync();stop();}
    if(a==="v2-restart"){const m=ai.mode,id=ai.id;reset(m,id);render();refresh();}
    if(a==="v2-local"){
      sync();if(ai.unsafe||ai.priority==="Безопасность"){stop();return;}
      const result=document.getElementById("v2-local-result");
      if(result)result.innerHTML=`<div class="feedback"><strong>Самостоятельное размышление</strong><p>${ai.mode===3?"Что происходило фактически, а что ты предполагаешь?":"Какова твоя потребность? Что зависит от тебя?"}</p><p>Какие обязательства и чужие границы важно учитывать? Что ты можешь предложить, не обещая невозможного?</p><p class="muted">Это готовые вопросы, не ответ ИИ на твой текст.</p></div>`;
    }
  },true);
  document.addEventListener("change",e=>{
    if(view!=="mode"||!e.target.id.startsWith("v2-"))return;
    sync();
    if(e.target.id==="v2-unsafe"&&ai.unsafe){stop();return;}
    if(e.target.id==="v2-priority"&&ai.priority==="Безопасность"){stop();return;}
    if(["v2-consent","v2-case","v2-priority"].includes(e.target.id))render();
  });

  // A read-only catalogue for browsing all scenarios independently of the course route.
  const catalogue={query:"",chapter:"all"};
  navs.splice(navs.findIndex(n=>n[0]==="practice")+1,0,["catalog","☷","Все ситуации"]);
  function catalogueItems(){
    const q=catalogue.query.trim().toLocaleLowerCase("ru");
    const filtered=all.filter(c=>(catalogue.chapter==="all"||String(c.chapter)===catalogue.chapter)&&(!q||[c.title,c.scene,chapters[c.chapter].title].join(" ").toLocaleLowerCase("ru").includes(q)));
    return '<p class="muted" role="status">Найдено: '+filtered.length+' из '+all.length+'</p>'+
      (filtered.length?chapters.map((ch,i)=>{
        const rows=filtered.filter(c=>c.chapter===i);
        if(!rows.length)return "";
        return '<section class="section"><div class="eyebrow">Глава '+(i+1)+'</div><h2>'+esc(ch.title)+'</h2><div class="list">'+rows.map(c=>{
          const j=Number(c.id.split("-")[1]),num=String(chapters.slice(0,i).reduce((n,x)=>n+x.cases.length,0)+j+1).padStart(3,"0");
          return '<details class="card" style="padding:18px 22px"><summary style="cursor:pointer;font-weight:650;color:var(--green)"><span class="mini muted">'+num+' · </span>'+esc(c.title)+'</summary><div class="dialogue"><div class="eyebrow">Ситуация</div><p>'+esc(c.scene)+'</p></div>'+
            (c.safety?'<div class="notice">Ситуация с риском для безопасности. Не репетируй опасную конфронтацию.</div>':'')+
            '<h3>Четыре варианта ответа и их разбор</h3>'+c.options.map((o,k)=>'<div class="feedback"><strong>'+String(k+1)+'. '+esc(o.text)+'</strong><p style="margin-bottom:0;margin-top:10px">'+esc(o.feedback)+'</p></div>').join("")+
            '<div class="actions">'+button("Попробовать в тренажёре","case",'data-i="'+i+'" data-j="'+j+'"',"secondary")+'</div></details>';
        }).join("")+'</div></section>';
      }).join(""):'<div class="card"><p>По этому запросу ничего не найдено. Попробуй другое слово или выбери все главы.</p></div>');
  }
  function catalogueView(){
    return title("Библиотека курса","Все "+all.length+" ситуаций","Открой любую историю, чтобы сравнить четыре возможные реакции и их индивидуальные разборы. Просмотр не меняет прогресс.")+
      '<div class="card"><label class="field" for="catalog-query">Поиск по названию и тексту</label><input type="text" id="catalog-query" placeholder="Например: семья, деньги, работа" value="'+esc(catalogue.query)+'"><label class="field" for="catalog-chapter">Глава курса</label><select id="catalog-chapter"><option value="all">Все главы</option>'+chapters.map((ch,i)=>'<option value="'+i+'"'+(catalogue.chapter===String(i)?' selected':'')+'>'+(i+1)+'. '+esc(ch.title)+'</option>').join("")+'</select></div><div id="catalog-items">'+catalogueItems()+'</div>';
  }
  render=function(){oldRender();if(view==="catalog"){app.innerHTML=catalogueView();}};
  document.addEventListener("input",e=>{
    if(view!=="catalog"||e.target.id!=="catalog-query")return;
    catalogue.query=e.target.value;document.getElementById("catalog-items").innerHTML=catalogueItems();
  });
  document.addEventListener("change",e=>{
    if(view!=="catalog"||e.target.id!=="catalog-chapter")return;
    catalogue.chapter=e.target.value;document.getElementById("catalog-items").innerHTML=catalogueItems();
  });
  if(location.pathname.replace(/\/+$/,"")==="/v2/cases")view="catalog";

  render();
})();
