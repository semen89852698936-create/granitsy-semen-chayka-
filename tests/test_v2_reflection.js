const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const html=fs.readFileSync('v2/index.html','utf8');
const script=html.match(/<script>([\s\S]*?)<\/script>/)[1];
const events={}, app={innerHTML:''}, nav={innerHTML:''}, clear={}, panel={innerHTML:'',scrollIntoView(){}};
const radios=[0,1].map((_,i)=>({value:'0',checked:false,dataset:{},matches:()=>true}));
const form={querySelector(sel){if(sel==='[data-reflection-result]')return panel;const m=sel.match(/reflection-q(\d+)/);return m&&radios[+m[1]].checked?radios[+m[1]]:null;},querySelectorAll(){return radios;}};
const task={dataset:{taskCard:'2-4'},open:false,scrollIntoView(){},querySelector(){return {focus(){}}}};
const storage={};const localStorage={getItem(k){return storage[k]||null},setItem(k,v){storage[k]=v},removeItem(k){delete storage[k]}};
const document={
  getElementById(id){return {app,clear,'reflection-review':form,reflect:{value:'Моя заметка'}}[id]||null;},
  querySelector(s){return s==='.nav'?nav:s==='[data-reflection-result]'?panel:null;},
  querySelectorAll(s){return s==='[data-task-card]'?[task]:[];},
  addEventListener(name,fn){(events[name]||=[]).push(fn);}
};
const ctx=vm.createContext({document,localStorage,window:{scrollTo(){}},location:{pathname:'/v2'},alert(){},confirm(){return true}});
vm.runInContext(script,ctx);
const run=s=>vm.runInContext(s,ctx);
const click=(selector,dataset={})=>{const b={dataset};for(const fn of events.click)fn({target:{closest:s=>s===selector?b:null}})};
run("chapter=2;go('lesson');state.reflections[2]='Моя заметка';save()");
assert.match(app.innerHTML,/Меня перестанут любить или отвергнут/);
assert.match(app.innerHTML,/Получить вывод и рекомендации/);
click('[data-reflection-submit]');
assert.match(panel.innerHTML,/Выбери ответ на каждый/);
radios[0].checked=true;radios[1].checked=true;radios[1].value='1';
click('[data-reflection-submit]');
assert.match(panel.innerHTML,/сохранением близости/);
assert.match(panel.innerHTML,/Исключения показывают/);
assert.match(panel.innerHTML,/data-reflection-exercise="2-4"/);
assert.deepEqual(JSON.parse(run("JSON.stringify(state.reflectionAnswers[2])")),[0,1]);
assert.equal(run("state.reflections[2]"),"Моя заметка");
click('[data-reflection-exercise]',{reflectionExercise:'2-4'});
assert.equal(task.open,true);
run("go('home');go('lesson')");
assert.match(app.innerHTML,/Исключения показывают/);
assert.match(app.innerHTML,/Моя заметка/);
radios[1].value='3';
for(const fn of events.change)fn({target:radios[1]});
assert.equal(panel.innerHTML,'');
assert.equal(run("reflectionSelection(2)"),null);
click('[data-reflection-submit]');
assert.match(panel.innerHTML,/экстренная помощь/);
assert.doesNotMatch(panel.innerHTML,/data-reflection-exercise/);
click('[data-reflection-reset]');
assert.equal(panel.innerHTML,'');
assert.equal(run("reflectionSelection(2)"),null);
assert.ok(radios.every(x=>!x.checked));
assert.equal(run("state.reflections[2]"),"Моя заметка");
const coverage=run("chapters.every((c,i)=>c.selfReview.length===2&&c.selfReview[0].choices.every((a,j)=>c.selfReview[1].choices.every((b,k)=>{const output=reflectionConclusion(i,[j,k]);return output.includes('Твой разбор')&&output.includes('Рекомендации и следующий шаг')&&((a.task!==null&&b.task!==null)||!output.includes('data-reflection-exercise'))})))");
assert.equal(coverage,true);
const archive=JSON.parse(run("JSON.stringify(state.analysisLog)"));
assert.ok(archive.length>=2);
assert.equal(archive[0].answers[0].value,"Моя заметка");
assert.ok(archive[0].steps.length);
assert.match(run("reviewArchive()"),/Мои ответы, разборы и рекомендации/);
assert.match(run("reviewArchive()"),/Моя заметка/);
run("setDraft('guide:0',{f0:'Проверка черновика'})");
assert.equal(run("draft('guide:0').f0"),"Проверка черновика");
assert.match(JSON.stringify(storage),/Проверка черновика/);
run("dropDraft('guide:0')");
assert.equal(run("draft('guide:0').f0"),undefined);
assert.ok(run("state.analysisLog.length")>=2);
assert.match(run("taskResult(chapters[0].tasks[0])"),/data-task-note/);
assert.match(run("portraitMap()"),/Получить разбор и рекомендации/);

console.log('All 12 chapter reflection combinations, save/reset, exercise navigation and incomplete selection checked.');
