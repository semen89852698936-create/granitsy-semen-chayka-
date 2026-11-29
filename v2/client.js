(function standaloneCourse(){
  const all=chapters.flatMap((c,i)=>c.cases.map((s,j)=>({...s,id:i+"-"+j,chapter:i})));
  const oldExercise=exercise,oldRender=render;
  const follow=[
    "Как распределить уход так, чтобы отец был в безопасности, а ты не остался без отдыха?",
    "Какие последствия переезда нужно обсудить с каждым членом семьи? Что из этого зависит от тебя?",
    "Как восстановить доверие, не нарушая приватность людей, которые доверили тебе свои сообщения?",
    "Какие договорённости о доступе в квартиру существуют? Что изменится, если они снова будут нарушены?",
    "Что из родительской помощи было подарком, а что действительно оговаривалось как обязательство?",
    "Где проходит граница между поддержкой друга и оплатой последствий его зависимости?",
    "Что будет с твоей семьёй, если брат не сможет платить? Какая помощь не требует подписывать кредит?",
    "Какие варианты у тебя есть, если отказ от смены угрожает доходу? Что можно подготовить заранее?"
  ];
  const guides=[
    {title:"Разбор своей ситуации",desc:"Разберись, что происходит, почему это повторяется и какой выбор тебе доступен.",fields:[
      ["Что произошло?","Назови наблюдаемые события, а не предполагаемые намерения другого."],
      ["Что тебе важно?","Различи свою потребность, желание другого человека и действительные обязательства."],
      ["Как ты объясняешь происходящее?","Что подтверждает твою интерпретацию, что ей противоречит и чего ты пока не знаешь?"],
      ["Как ты реагируешь?","Назови чувство, импульс, действие, немедленное облегчение и последствия позднее."],
      ["Когда бывает иначе?","Вспомни исключение. Какие обстоятельства, навыки и поддержка помогают?"],
      ["Что можно изменить?","Сравни два доступных варианта с их ценой для тебя и окружающих. Выбери небольшой безопасный шаг."]]},
    {title:"Репетиция разговора",desc:"Подготовь собственные слова и мысленно проверь несколько возможных реакций.",fields:[
      ["Цель разговора","Назови одну конкретную задачу, которую хочется решить."],
      ["Факты и обязательства","Какие договорённости уже существуют? Чьё согласие необходимо?"],
      ["Твоя первая реплика","Сформулируй естественную просьбу, решение или предложение без оценки личности собеседника."],
      ["Если тебя услышат","Какой конкретный итог устроит обе стороны?"],
      ["Если с тобой не согласятся","Как сохранить выбор и уважение чужого отказа? Есть ли другой вариант или возможность перенести разговор?"],
      ["Условия завершения","Что зависит от тебя? Когда разумнее остановиться, обратиться за поддержкой или пересмотреть план?"]]},
    {title:"Разбор состоявшегося разговора",desc:"Посмотри на собственную реакцию, последствия и возможность исправить ошибку.",fields:[
      ["Реплики и обстоятельства","Восстанови только известные тебе слова и действия."],
      ["Ожидания и переживания","Чего ты опасался, что хотел получить, какие чувства возникли?"],
      ["Твой вклад","Что именно ты сделал? Какие обязательства выполнил или нарушил?"],
      ["Последствия и неизвестное","Что произошло сразу и позднее? Что о реакции другого человека известно, а что лишь предполагается?"],
      ["Ответственность и альтернативы","Где твоя ответственность, а где чужая? Нужны ли извинение, изменение договорённости, дистанция или помощь?"],
      ["Следующий шаг","Назови конкретное действие и признак его полезности. Не требуй от другого немедленного прощения."]]}
  ];
  practice=function(){
    return title("Мастерская общения","Тренажёр","Учись замечать свои привычные реакции, сравнивать решения и переносить навыки в жизнь.")+
      '<div class="grid two"><div class="card"><h3>Учебные ситуации</h3><p class="muted">120 историй, четыре реакции в каждой и 480 авторских разборов. Можно возвращаться к любому варианту.</p>'+button("Открыть все ситуации","go",'data-v="catalog"',"secondary")+'</div>'+
      guides.map((g,i)=>'<div class="card"><h3>'+esc(g.title)+'</h3><p class="muted">'+esc(g.desc)+'</p>'+button("Начать","mode",'data-i="'+i+'"',"secondary")+'</div>').join("")+'</div>'+
      '<section class="section"><h2>Практика по главам</h2><div class="list">'+chapters.map((c,i)=>'<div class="card"><div class="eyebrow">Глава '+(i+1)+'</div><h3>'+esc(c.title)+'</h3><div class="actions">'+c.cases.map((s,j)=>button(esc(s.title)+(state.cases[i+"-"+j]!==undefined?" ✓":""),"case",'data-i="'+i+'" data-j="'+j+'"',"secondary")).join("")+'</div></div>').join("")+'</div></section>';
  };
  exercise=function(){
    const s=chapters[chapter].cases[caseId],idx=chapter*2+caseId;
    const prompt=s.safety?"Какой способ получить независимую поддержку может быть безопасным? Не проверяй реакцию угрожающего человека.":(caseId<2?follow[idx]:null)||"Что поддерживает привычную реакцию в этой истории? Что изменится сразу и позднее, если выбрать другой вариант? Какие обстоятельства важно уточнить?";
    return oldExercise()+(selected>=0?'<div class="card section"><div class="eyebrow">Следующий шаг</div><h3>'+esc(prompt)+'</h3><p class="muted">Сравни стратегии. Не нужно записывать личные сведения.</p></div>':"");
  };
  modeView=function(){
    const g=guides[mode]||guides[0];
    return '<button class="back" data-action="go" data-v="practice">← Тренажёр</button>'+title("Самостоятельная работа",g.title,g.desc)+
      '<div class="card"><p class="muted">Поля необязательны. Это структурированные вопросы для самонаблюдения, не автоматический анализ. Ответы остаются в открытой странице и исчезают при переходе в другой раздел. Можно отвечать мысленно.</p>'+
      '<label class="day"><input type="checkbox" id="guide-unsafe"><span>Есть угрозы, насилие, преследование, опасное давление или небезопасно продолжать.</span></label>'+
      '<div class="notice" id="guide-safety" hidden>Прекрати упражнение. Не репетируй опасную конфронтацию. По возможности обратись за независимой поддержкой безопасным способом. При непосредственной угрозе — в местные экстренные службы, если это безопасно.</div>'+
      '<div id="guide-work">'+g.fields.map((f,i)=>'<label class="field" for="guide-'+i+'">'+(i+1)+'. '+esc(f[0])+'</label><p class="muted">'+esc(f[1])+'</p><textarea id="guide-'+i+'" maxlength="1200" autocomplete="off" placeholder="Необязательно"></textarea>').join("")+
      '<div class="actions">'+button("Собрать мои наблюдения","guide-review")+button("Очистить","guide-clear","","secondary")+'</div><div id="guide-result" aria-live="polite"></div></div></div>';
  };
  function clearGuide(){
    document.querySelectorAll("#guide-work textarea").forEach(t=>t.value="");
    const r=document.getElementById("guide-result");if(r)r.innerHTML="";
  }
  document.addEventListener("click",e=>{
    const b=e.target.closest("[data-action]");if(!b||view!=="mode")return;
    if(b.dataset.action==="guide-clear")clearGuide();
    if(b.dataset.action==="guide-review"){
      if(document.getElementById("guide-unsafe")?.checked)return;
      const g=guides[mode]||guides[0];
      const answers=g.fields.map((f,i)=>({title:f[0],value:document.getElementById("guide-"+i).value.trim()})).filter(x=>x.value);
      document.getElementById("guide-result").innerHTML='<div class="feedback"><h3>Мои наблюдения</h3><p class="muted">Твои собственные ответы, без автоматических заключений.</p>'+answers.map(a=>'<h3>'+esc(a.title)+'</h3><p class="note">'+esc(a.value)+'</p>').join("")+'<p><strong>Проверь себя:</strong> отделены ли факты от предположений, учтены ли обязательства и чужое право выбора, безопасен ли следующий шаг?</p>'+button("Выбрать упражнения","go",'data-v="tasks"',"secondary")+'</div>';
    }
  });
  document.addEventListener("change",e=>{
    if(view!=="mode"||e.target.id!=="guide-unsafe")return;
    if(e.target.checked)clearGuide();
    document.getElementById("guide-work").hidden=e.target.checked;
    document.getElementById("guide-safety").hidden=!e.target.checked;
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
