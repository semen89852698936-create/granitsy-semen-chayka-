(function standaloneCourse(){
  const all=chapters.flatMap((c,i)=>c.cases.map((s,j)=>({...s,id:i+"-"+j,chapter:i})));
  const oldExercise=exercise,oldRender=render;
  const follow=[
    "Как распределить уход так, чтобы отец был в безопасности, и у тебя оставалось время на отдых?",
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
    const prompt=s.safety?"Какие обстоятельства в этой истории меняют приоритеты героя? Какой вариант учитывает риск и доступные возможности получить поддержку?":(caseId<2?follow[idx]:null)||"Что поддерживает привычную реакцию в этой истории? Что изменится сразу и позднее, если выбрать другой вариант? Какие обстоятельства важно уточнить?";
    return oldExercise()+(selected>=0?'<div class="card section"><div class="eyebrow">Следующий шаг</div><h3>'+esc(prompt)+'</h3><p class="muted">Сравни стратегии. Не нужно записывать личные сведения.</p></div>':"");
  };
  const guideReviews=[[{"q":"Что больше всего мешает изменить ситуацию?","o":[["Трудно понять своё желание","Пока полезнее отделить личное предпочтение от ожиданий и обязательств.","Начни с наблюдения за одним небольшим выбором.",0],["Боюсь последствий несогласия","Согласие может уменьшать тревогу, но цену и реальные основания страха нужно рассматривать отдельно.","Сравни прогноз с фактами, не проверяя опасность на себе.",2],["Есть конкретные обязательства или ограничения","Трудность может быть связана не только с привычками, но и с обстоятельствами.","Уточни, что обещано и какие варианты пересмотра доступны.",1],["Есть угрозы или принуждение","Свобода выбора может быть реально ограничена.","При реальной угрозе ищи независимую помощь безопасным способом.",null]]},{"q":"Что удалось найти в собственных ответах?","o":[["Повторяющийся способ реагировать","Сходство эпизодов помогает сформулировать проверяемую гипотезу, а не диагноз.","Сравни два примера и одно исключение.",11],["Конкретный посильный шаг","Небольшое наблюдаемое действие легче оценить, чем общее намерение измениться.","Определи критерий результата, не зависящий от чужого одобрения.",11],["Пока неясно, что изменить","Недостаток информации не означает неспособности решить вопрос.","Уточни факты и потребности, прежде чем выбирать действие.",0]]}],[{"q":"Какой результат разговора тебе нужен?","o":[["Сообщить решение или отказ","Ясное решение не обязано сопровождаться длинными оправданиями.","Подготовь короткую формулировку и один существенный аргумент.",5],["Попросить о помощи или изменении","Просьба должна быть конкретной и оставлять возможность отказа.","Назови действие и допустимый встречный вариант.",4],["Согласовать общие обязанности","Здесь важно учесть ресурсы и обязательства обеих сторон.","Предложи два выполнимых варианта.",9],["Есть риск угроз или наказания","Репетиция убедительной реплики не устраняет реальной опасности.","При реальном риске обратись за независимой поддержкой безопасным способом.",null]]},{"q":"Что сложнее всего в предполагаемом ответе собеседника?","o":[["Несогласие","Различие желаний не всегда означает разрыв отношений.","Подготовь ответ, который принимает отказ без повторного давления.",7],["Повторные уговоры","Неловкость может приводить к новым обещаниям сверх первоначального решения.","Повтори свой предел либо предложи паузу.",5],["Встречное предложение","Переговоры позволяют изменить условия без обязательного отказа от своих интересов.","Проверь, выполним ли компромисс для обеих сторон.",9]]}],[{"q":"Что произошло после разговора?","o":[["Есть конкретный ущерб или нарушенное обещание","Ответственность за поступок можно признать без глобального самоосуждения.","Определи соразмерное исправление и сообщи его.",6],["Другой не согласился, но обязательства выполнены","Несогласие само по себе не доказывает ошибочность решения.","Признай разочарование и проверь собственные основания выбора.",6],["Пока неизвестно, как разговор повлиял на отношения","Предположения о реакции не заменяют наблюдений.","Оставь вывод открытым до появления фактов.",2],["Были угрозы, насилие или преследование","Опасное поведение нельзя объяснять только неудачной формулировкой.","При реальной опасности нужна независимая помощь; при непосредственной угрозе обращайся в экстренные службы, если безопасно.",null]]},{"q":"Что хотелось бы изменить в следующий раз?","o":[["Раньше замечать свою реакцию","Раннее наблюдение помогает обнаружить момент выбора.","Выбери один сигнал, при котором можно взять паузу.",3],["Говорить яснее и спокойнее","Конкретная реплика полезнее общей оценки собеседника.","Перепиши одну фразу, назвав факт и просьбу.",9],["Лучше учитывать чужое решение","Признание чужого выбора совместимо с собственными интересами.","Подготовь альтернативу, которая допускает отказ.",7]]}]];
  function guideSummary(g,answers,choices){const limited=choices.filter(x=>x[3]===null),next=limited.length?limited:choices;return '<div class="feedback"><h3>Твой разбор</h3><p class="muted">Письменные ответы сохранены. Комментарии и рекомендации определяются выбранными вариантами, а не автоматическим толкованием текста.</p>'+answers.map(a=>'<p><strong>'+esc(a.label)+'</strong></p><p class="note">'+esc(a.value)+'</p>').join('')+choices.map(x=>'<p><strong>'+esc(x[0])+'</strong></p><p>'+esc(x[1])+'</p>').join('')+'<h3>Рекомендации</h3>'+next.map(x=>'<p>'+esc(x[2])+'</p>').join('')+[...new Set(next.map(x=>x[3]).filter(x=>x!==null))].map(i=>button(esc(chapters[i].title)+' · упражнения','chapter-tasks','data-i="'+i+'"','secondary')).join('')+'</div>'}
  function guideKey(){return 'guide:'+mode}
  function guideFields(g){const d=draft(guideKey());return g.fields.map((f,i)=>'<label class="field" for="guide-'+i+'">'+(i+1)+'. '+esc(f[0])+'</label><p class="muted">'+esc(f[1])+'</p><textarea id="guide-'+i+'" maxlength="1200" autocomplete="off" placeholder="Запиши ответ. Если пока неясно, так и напиши.">'+esc(d['f'+i]||'')+'</textarea>').join('')}
  function guideQuestions(){const d=draft(guideKey());return guideReviews[mode].map((r,i)=>'<fieldset style="border:0;padding:0;margin:20px 0"><legend><strong>'+esc(r.q)+'</strong></legend>'+r.o.map((x,k)=>'<label class="day"><input type="radio" name="guide-q'+i+'" value="'+k+'" '+(d['q'+i]===k?'checked':'')+'><span>'+esc(x[0])+'</span></label>').join('')+'</fieldset>').join('')}
  modeView=function(){
    const g=guides[mode]||guides[0],d=draft(guideKey());
    return '<button class="back" data-action="go" data-v="practice">← Тренажёр</button>'+title("Самостоятельная работа",g.title,g.desc)+
      '<div class="card"><p class="muted">Запиши ответы на все вопросы, затем выбери подходящие варианты уточнений. Ответы и разбор сохраняются в дневнике этого браузера без шифрования. Не указывай имена и чувствительные сведения; на общем или контролируемом устройстве лучше не проходить личный разбор. Можно выйти из задания.</p>'+
      '<label class="day"><input type="checkbox" id="guide-unsafe"><span>Есть угрозы, насилие, преследование, опасное давление или небезопасно продолжать.</span></label>'+
      '<div class="notice" id="guide-safety" hidden>Прекрати упражнение. По возможности обратись за независимой поддержкой безопасным способом. При непосредственной угрозе обращайся в местные экстренные службы, если это безопасно.</div>'+
      '<div id="guide-work">'+guideFields(g)+'<h3>Уточни свои наблюдения</h3>'+guideQuestions()+
      '<div class="actions">'+button("Получить разбор и рекомендации","guide-review")+button("Очистить ответы","guide-clear","","secondary")+'</div><div id="guide-result" aria-live="polite">'+(d.finished?guideSummary(g,d.finished.answers,d.finished.choices):'')+'</div></div></div>';
  };
  function clearGuide(){dropDraft(guideKey());document.querySelectorAll("#guide-work textarea").forEach(t=>t.value="");document.querySelectorAll('#guide-work input[type="radio"]').forEach(t=>t.checked=false);const r=document.getElementById("guide-result");if(r)r.innerHTML="";}
  document.addEventListener("input",e=>{if(view!=="mode")return;const m=e.target.id?.match(/^guide-(\d+)$/);if(m){setDraft(guideKey(),{['f'+m[1]]:e.target.value,finished:null});document.getElementById("guide-result").innerHTML=""}});
  document.addEventListener("click",e=>{
    const b=e.target.closest("[data-action]");if(!b||view!=="mode")return;
    if(b.dataset.action==="guide-clear"&&confirm("Очистить текущие ответы? Сохранённые разборы останутся в дневнике."))clearGuide();
    if(b.dataset.action==="guide-review"){
      if(document.getElementById("guide-unsafe")?.checked)return;
      const g=guides[mode]||guides[0],panel=document.getElementById("guide-result");
      const answers=g.fields.map((f,i)=>({label:f[0],value:document.getElementById("guide-"+i).value.trim()}));
      const r=guideReviews[mode],choices=r.map((q,i)=>{const x=document.querySelector('input[name="guide-q'+i+'"]:checked');return x?q.o[Number(x.value)]:null});
      if(answers.some(a=>!a.value)||choices.some(x=>!x)){panel.innerHTML='<p class="muted">Ответь на все письменные вопросы и выбери два уточнения. Если пока нет ответа, напиши «Не знаю».</p>';return}
      const limited=choices.filter(x=>x[3]===null),steps=limited.length?limited:choices;
      recordAnalysis(guideKey(),g.title,[...answers,...r.map((q,i)=>({label:q.q,value:choices[i][0]}))],choices.map(x=>x[1]),steps.map(x=>x[2]));
      setDraft(guideKey(),{finished:{answers,choices}});panel.innerHTML=guideSummary(g,answers,choices);
    }
  });
  document.addEventListener("change",e=>{
    if(view!=="mode")return;
    const m=e.target.name?.match(/^guide-q(\d+)$/);if(m){setDraft(guideKey(),{['q'+m[1]]:Number(e.target.value),finished:null});document.getElementById("guide-result").innerHTML="";return}
    if(e.target.id!=="guide-unsafe")return;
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
