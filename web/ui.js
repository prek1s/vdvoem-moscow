'use strict';
const $=id=>document.getElementById(id), offline=window.offline;
const esc=t=>String(t??'').replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';');
const kinds=['Все','Еда','Прогулки','Музыка','Культура','Активности'];
const img=n=>offline?offline.images[n]:n+'.webp';
const money=n=>n===null?'Цена неизвестна':n?Number(n).toLocaleString('ru-RU')+' ₽':'Бесплатно';
const price=c=>(c.start&&!c.steps&&c.price?'от ':'')+money(c.price);
const date=d=>new Date(d+'T12:00Z').toLocaleDateString('ru-RU',{day:'numeric',month:'long',timeZone:'UTC'});
const fmt=s=>date(s.slice(0,10))+' в '+s.slice(11,16);
const stamp=()=>new Date(Date.now()+10800000).toISOString().slice(0,16);
const map=c=>'https://yandex.ru/maps/?text='+encodeURIComponent('Москва '+c.address);
const link=(url,title)=>/^https?:\/\//.test(url)?`<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(title)}</a>`:'';
const desc=c=>c.address.startsWith(c.venue)?c.address:c.venue+' · '+c.address;
let view='Идеи',kind='',list=[],ticket=0,last='',pg=false,profile,state={favs:[],plans:[]},timer;
let writes=Promise.resolve();
function notice(message){
  clearTimeout(timer);
  const el=$('notice');
  if($('modal').open)$('modal').append(el); else document.body.append(el);
  el.textContent=message;el.hidden=false;timer=setTimeout(()=>el.hidden=true,5000);
}
function modal(markup){
  $('detail').innerHTML=markup;
  if(!$('modal').open)$('modal').showModal();
  $('modal').scrollTop=0;
}
$('close').onclick=()=>$('modal').close();
$('modal').onclose=()=>document.body.append($('notice'));
async function api(url,body){
  const res=await fetch(url,body?{method:'POST',headers:{'Content-Type':'application/json','X-Vdvoem':'1'},body:JSON.stringify(body)}:{});
  const result=await res.json();
  if(!res.ok||result.error)throw Error(result.error||'Ошибка запроса');
  return result;
}
const storageKey='vdvoem.mk.1';
function save(){
  state.plans.sort((a,b)=>a.start.localeCompare(b.start));
  const copy=JSON.parse(JSON.stringify(state));
  try{localStorage.setItem(storageKey,JSON.stringify({profile,state:copy}));}
  catch{notice('Браузер запретил запись. Сохраните встречу в календарь.');}
  if(pg)writes=writes.then(()=>api('/personal',{profile,state:copy})).catch(()=>notice('Не удалось записать копию в PostgreSQL.'));
}
function allowed(x,day,time){
  if(x.start)return x.start===day+'T'+time&&x.start>stamp();
  const d=new Date(day+'T12:00Z');
  return day+'T'+time>stamp()&&!(x.closed||[]).includes((d.getUTCDay()+6)%7)
    &&(!x.months?.length||x.months.includes(d.getUTCMonth()+1))&&time<x.last;
}
function localIdeas(day,budget,mood){
  let groups=kinds.map(()=>[]);
  for(let x of offline.rows){
    if((kind&&x.kind!==kind)||(mood&&!x.moods.includes(mood)))continue;
    if(budget!==''&&(x.price===null||x.price>Number(budget)))continue;
    if(x.start&&(x.date!==day||x.start<=stamp()))continue;
    if(!x.start){
      const d=new Date(day+'T12:00Z');
      if(x.closed?.includes((d.getUTCDay()+6)%7)||(x.months?.length&&!x.months.includes(d.getUTCMonth()+1))||day===stamp().slice(0,10)&&x.last<=stamp().slice(11))continue;
    }
    groups[kinds.indexOf(x.kind)].push(x);
  }
  const score=x=>(x.priority||0)+(x.rating||0)+.1*Math.min(3,x.mentions?.['Атмосфера']||0);
  groups.forEach(g=>g.sort((a,b)=>score(b)-score(a)));
  const out=[];
  for(let i=0;groups.some(g=>g[i]);i++)for(let g of groups)if(g[i])out.push(g[i]);
  return out;
}
function switchTo(tab){
  view=tab;
  document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('active',b.dataset.tab===view));
  $('home').hidden=view!=='Идеи';$('route').hidden=view!=='Маршрут';
  $('sort').hidden=view!=='Идеи';
  window.scrollTo(0,0);refresh();
}
function empty(text){
  $('grid').innerHTML=`<div class="empty">${esc(text)} <button id="restart">${view==='Идеи'?'Сбросить условия':'К идеям'}</button></div>`;
  $('restart').onclick=()=>view==='Идеи'?reset():switchTo('Идеи');
}
async function refresh(){
  const req=++ticket;
  if(view==='Маршрут'){list=[];paint();return;}
  if(view!=='Идеи'){list=view==='Избранное'?state.favs:state.plans.map(p=>p.card);paint();return;}
  const day=$('day').value,mood=$('mood').value;
  $('customBox').hidden=$('budget').value!=='other';
  const budget=$('customBox').hidden?$('budget').value:$('custom').value;
  document.querySelectorAll('#dates button').forEach(b=>b.classList.toggle('active',b.dataset.day===day));
  document.querySelectorAll('#kinds button').forEach(b=>b.classList.toggle('active',b.dataset.kind===kind));
  $('random').disabled=true;
  try{
    if(!day||day<stamp().slice(0,10))throw Error('Выберите сегодня или будущую дату.');
    if(!$('customBox').hidden&&!/^\d{1,7}$/.test(budget))throw Error('Введите целую сумму от 0 до 9 999 999 ₽.');
    const params=new URLSearchParams({day,mood,kind});
    if(budget!=='')params.set('budget',budget);
    const data=offline?localIdeas(day,budget,mood):await api('/ideas?'+params);
    if(req!==ticket)return;
    list=data;
    const s=$('sort').selectedIndex;
    if(s)list.sort((a,b)=>s===3?a.duration-b.duration:a.price===null?Number(b.price!==null):b.price===null?-1:(a.price-b.price)*(s===1?1:-1));
    paint();
  }catch(e){if(req===ticket){list=[];paint();empty(e.message);}}
}
const favorite=x=>state.favs.some(c=>c.id===x.id);
function paint(){
  $('heading').innerHTML=(view==='Идеи'?'Идеи для встречи':view==='Маршрут'?'Варианты вечера':view)+` <span>${list.length}</span>`;
  $('random').disabled=!list.length;
  if(!list.length)return empty(view==='Идеи'?'Подходящих идей нет.':view==='Маршрут'?'Задайте условия и соберите маршрут.':'Здесь пока пусто.');
  $('grid').innerHTML=list.map((x,i)=>`<article>
    <button class="cover" data-open="${i}" aria-label="Подробнее о встрече"><img loading="lazy" src="${img(x.pic)}" alt=""></button>
    <button class="fav" aria-label="${favorite(x)?'Убрать из избранного':'В избранное'}" data-fav="${i}">${favorite(x)?'♥':'♡'}</button>
    <div class="body"><small>${esc(x.kind.toUpperCase())}</small>
    <h3><button data-open="${i}">${esc(x.title)}</button></h3>
    ${view==='Мои планы'||x.start?'<div class="when">'+fmt(view==='Мои планы'?state.plans[i].start:x.start)+'</div>':''}
    <p>${esc(x.steps?x.steps.map(s=>s.name).join(' → '):x.address)}${x.rating!=null?'<br>★ '+x.rating+' / 10 · Отзывов '+x.sample+' из '+x.total:''}</p>
    <div class="row"><strong>${price(x)}</strong>${x.duration} мин</div></div></article>`).join('');
}
$('grid').onclick=e=>{
  const b=e.target.closest('button');
  if(!b)return;
  if(b.dataset.open!=null)detail(+b.dataset.open);
  if(b.dataset.fav!=null){
    const c=list[b.dataset.fav];
    if(favorite(c))state.favs=state.favs.filter(x=>x.id!==c.id);else state.favs.push(c);
    save();if(view==='Избранное')list=state.favs;paint();
  }
};
function surprise(){
  let options=list.map((x,i)=>i).filter(i=>list.length===1||list[i].id!==last);
  if(!options.length)return;
  const i=options[Math.floor(Math.random()*options.length)];
  last=list[i].id;detail(i,true);
}
$('random').onclick=surprise;
function detail(i,random=false){
  const c=list[i], entry=view==='Мои планы'?state.plans[i]:null;
  const start=entry?.start||c.start||$('day').value+'T'+(c.last<='18:15'?'13:00':'18:15');
  const lock=c.start?'disabled':'';
  const breakdown=c.steps?`<ol>${c.steps.map(s=>`<li>${s.time} · ${link(s.url,s.name)} · ${money(s.cost)}</li>`).join('')}</ol>${c.taxi?'Такси домой · '+money(c.taxi):'Без такси'}<p>Старт организатора в ${c.depart}. Встреча в ${c.time}.</p>`:'';
  modal(`<img src="${img(c.pic)}" alt=""><h2>${esc(c.title)}</h2>
  <b>${price(c)} · ${c.duration} мин</b><p>${esc(desc(c))}</p>
  ${link(map(c),'На карте')} &nbsp; ${link(c.url,'Сайт площадки')}
  <p>${esc(c.note)} ${esc(c.fee||'')}</p>${breakdown}
  ${c.mentions?`<p>★ ${c.rating} из 10. Изучено ${c.sample} из ${c.total} отзывов.<br>${Object.entries(c.mentions).map(([k,v])=>esc(k)+' '+v).join(' · ')}<br>Числа показывают частоту упоминаний.</p>`:''}
  <div class="row"><label>Дата<input type="date" id="meetDay" min="${stamp().slice(0,10)}" value="${start.slice(0,10)}" ${lock}></label>
  <label>Время встречи, МСК<input type="time" id="meetTime" value="${start.slice(11)}" ${lock}></label></div>
  <p>${c.start?'Время задано программой встречи.':'Начало до '+c.last+' МСК'}</p>
  <div class="actions">${!entry||!c.start?`<button class="primary" id="save">${entry?'Перенести':'Добавить в планы'}</button>`:''}
  ${random&&list.length>1?'<button id="again">Ещё вариант</button>':''}
  ${entry?'<button id="calendar">В календарь</button><button id="invite">Приглашение</button><button id="remove">Удалить</button>':''}</div>
  <textarea id="copy" hidden readonly></textarea>`);
  if($('again'))$('again').onclick=surprise;
  if($('save'))$('save').onclick=()=>{
    const d=$('meetDay').value,t=$('meetTime').value,s=d+'T'+t;
    if(!d||!t||!allowed(c,d,t))return notice('Проверьте время, выходные и сезон. Встреча должна быть в будущем.');
    if(state.plans.some(p=>p!==entry&&p.start===s&&p.card.id===c.id))return notice('Эта встреча уже в планах.');
    if(entry)entry.start=s;else state.plans.push({card:c,start:s});
    $('modal').close();save();switchTo('Мои планы');
  };
  if(entry){
    $('remove').onclick=()=>{
      if(!confirm('Удалить встречу из планов?'))return;
      state.plans.splice(i,1);$('modal').close();save();refresh();
    };
    $('invite').onclick=()=>invitation(c,start,i);
    $('calendar').onclick=()=>calendar(c,start);
  }
}
async function invitation(c,start,i){
  const day=new Date(start.slice(0,10)+'T12:00Z').toLocaleDateString('ru-RU',
    {weekday:'long',day:'numeric',month:'long',year:'numeric',timeZone:'UTC'});
  const when=day[0].toUpperCase()+day.slice(1)+' · '+start.slice(11,16)+' МСК';
  const place=desc(c);
  const msg=`Приглашаю тебя на свидание ♥\n${when}\nВстречаемся здесь — ${place}\n${map(c)}\n\nОчень жду нашей встречи!`;
  modal(`<div style="text-align:center">
    <canvas id="postcard" style="width:100%;border-radius:16px" role="img"
      aria-label="Приглашаю тебя на свидание. ${esc(when)}. ${esc(place)}"></canvas>
    <p>${link(map(c),'Место встречи на карте ↗')}</p>
    <button class="primary" id="png" disabled>Скачать открытку</button>
    <button id="copyText">Скопировать текст</button>
    <textarea id="manual" hidden readonly aria-label="Текст приглашения"></textarea>
    <br><button class="link" id="backPlan">← К встрече</button></div>`);
  const canvas=$('postcard'),download=$('png'),copy=$('copyText'),manual=$('manual');
  $('backPlan').onclick=()=>detail(i);
  copy.onclick=async()=>{
    try{await navigator.clipboard.writeText(msg);copy.textContent='Скопировано ✓';}
    catch{manual.hidden=false;manual.value=msg;manual.select();manual.scrollIntoView({block:'nearest'});}
  };
  const photo=new Image();
  photo.src=img(c.pic);
  try{await photo.decode();}catch{photo.src=img(1);await photo.decode();}
  await document.fonts.ready;
  const ctx=canvas.getContext('2d');
  ctx.font='38px Manrope, Arial';
  const lines=[''];
  for(const word of place.split(/\s+/)){
    const text=(lines.at(-1)+' '+word).trim();
    if(ctx.measureText(text).width>930)lines.push(word);
    else lines[lines.length-1]=text;
  }
  canvas.width=1080;canvas.height=850+lines.length*54;
  ctx.fillStyle='#fbf1e8';ctx.fillRect(0,0,1080,canvas.height);
  const scale=Math.max(1080/photo.width,420/photo.height);
  ctx.drawImage(photo,(photo.width-1080/scale)/2,(photo.height-420/scale)/2,1080/scale,420/scale,0,0,1080,420);
  ctx.textAlign='center';
  function line(text,y,font,color='#902c46'){
    ctx.fillStyle=color;ctx.font=font;ctx.fillText(text,540,y,960);
  }
  line('♥',496,'52px Georgia');
  line('Приглашаю тебя на свидание',588,'italic 72px Georgia','#281e23');
  line(when,680,'bold 40px Manrope, Arial');
  lines.forEach((s,n)=>line(s,754+n*54,'38px Manrope, Arial','#382c30'));
  line('Очень жду нашей встречи!',canvas.height-57,'italic 44px Georgia');
  download.disabled=false;
  download.onclick=()=>{
    const a=document.createElement('a');
    a.download='Vdvoem-'+start.slice(0,10)+'.png';
    a.href=canvas.toDataURL('image/png');a.click();
  };
}
function calendar(c,start){
  const utc=t=>new Date(t).toISOString().replace(/[-:]/g,'').slice(0,15)+'Z';
  const clean=t=>String(t).replace(/([,;\\])/g,'\\$1').replace(/\r?\n/g,'\\n');
  const begin=Date.parse(start+':00+03:00');
  const lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Vdvoem//RU','BEGIN:VEVENT','UID:'+crypto.randomUUID()+'@vdvoem',
  'DTSTAMP:'+utc(Date.now()),'DTSTART:'+utc(begin),'DTEND:'+utc(begin+c.duration*60000),
  'SUMMARY:'+clean(c.title),'LOCATION:'+clean(c.address),'DESCRIPTION:'+clean(c.note+' '+map(c)),'END:VEVENT','END:VCALENDAR',''];
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([lines.join('\r\n')],{type:'text/calendar;charset=utf-8'}));
  a.download='Vdvoem.ics';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
}

$('builder').onsubmit=async e=>{
  e.preventDefault();
  const form=e.target,q=Object.fromEntries(new FormData(form));
  q.budget=Number(q.budget);q.taxi=!!q.taxi;q.wants_flowers=!!q.flowers;
  q.allergies=q.allergies.toLowerCase().split(',').map(s=>s.trim()).filter(Boolean);
  const req=++ticket;
  try{
    if(q.allergies.some(s=>!['орехи','орех','nuts','цветы','flowers'].includes(s)))throw Error('Поддерживаются только метки «орехи» и «цветы».');
    const data=await api('/api/generate',q);
    if(req!==ticket)return;
    list=data.plans.map(({evening:r,invite:v},i)=>{
      const steps=r.timeline,main=steps.at(-1),first=steps.find(s=>s.type!=='Цветы');
      const delta=steps[0].type==='Цветы'?45:0;
      const start=new Date(Date.parse(q.date+'T'+q.time+':00Z')+delta*60000).toISOString().slice(0,16);
      return {id:'route/'+steps.map(s=>s.id).join('/')+'/'+r.taxi_cost,kind:'Маршрут',title:main.name,venue:v.meeting_point,
        address:v.address,pic:[14,1,7][i],steps,price:r.total_cost,duration:r.total_duration-delta,start,
        taxi:r.taxi_cost,depart:q.time,time:first.time,note:'Заложено 30 минут между остановками. Длительность встречи указана без покупки цветов.'};
    });paint();
  }catch(err){if(req!==ticket)return;list=[];paint();empty(err.message);}
  $('heading').scrollIntoView({behavior:'smooth'});
};
async function sources(){
  try{
    const rows=offline?offline.info:await api('/sources');
    modal(`<h2>Источники и цены</h2><p>Все цены ориентировочные, на двоих. Проверяйте условия у площадки. У ресторанов средний чек умножен на два.</p>
    ${rows.map(x=>`<p>${link(x.url,x.name)}<br>${x.stamp.replace('T',' ')} МСК · ${x.events?'Концертов':'Отзывов'} ${x.count}</p>`).join('')}
    ${offline?'Для обновления скачайте новую копию в настольной версии.':'<button class="primary" id="update">Обновить данные</button>'}<p id="status"></p>`);
    if(!offline)$('update').onclick=async()=>{
      const b=$('update');b.disabled=true;b.textContent='Обновляем…';
      try{
        const r=await api('/refresh',{});
        if($('modal').open&&$('update')===b){
          await sources();$('status').textContent=`Обновлено ${r.total-r.errors.length} из ${r.total}. ${r.errors.length?'Сохранены прежние данные для '+r.errors.join(', '):''} ${r.warning}`;
        }
        if(view==='Идеи')refresh();
      }catch(err){b.disabled=false;b.textContent='Повторить';if($('status'))$('status').textContent=err.message;}
    };
  }catch(err){notice(err.message);}
}
function reset(){
  const s=stamp();kind='';
  $('day').value=$('dates').children[Number(s.slice(11)>='19:30')].dataset.day;
  for(const id of ['budget','mood','sort'])$(id).selectedIndex=0;
  refresh();
}
async function boot(){
  $('panorama').src=img(1);
  $('mobile').hidden=$('routeTab').hidden=!!offline;
  $('sources').onclick=sources;
  $('reset').onclick=reset;
  document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>switchTo(b.dataset.tab));
  for(let id of ['day','mood','budget','custom','sort'])$(id).onchange=refresh;
  $('custom').oninput=refresh;
  for(let i=0;i<4;i++){
    const d=new Date(Date.now()+10800000+i*86400000).toISOString().slice(0,10);
    const b=document.createElement('button');b.textContent=['Сегодня','Завтра'][i]||date(d);
    b.dataset.day=d;b.onclick=()=>{$('day').value=d;refresh();};$('dates').append(b);
  }
  $('day').min=$('builder').elements.date.min=stamp().slice(0,10);
  $('builder').elements.date.value=$('dates').children[1].dataset.day;
  for(const k of kinds){
    const b=document.createElement('button');b.textContent=k;b.dataset.kind=k==='Все'?'':k;
    b.onclick=()=>{kind=b.dataset.kind;refresh();};$('kinds').append(b);
  }
  const clock=offline?{mode:'Автономно. Для обновления скачайте новый HTML на компьютере.'}:await api('/clock');
  pg=clock.mode==='PostgreSQL';
  $('mode').textContent='Москва · МСК · '+clock.mode;
  profile=crypto.randomUUID();
  try{
    const saved=JSON.parse(localStorage.getItem(storageKey));
    if(saved?.profile&&saved?.state){profile=saved.profile;state=saved.state;}
  }catch{notice('Списки недоступны. Проверьте настройки браузера.');}
  if(pg && !offline){
    try{
      const remote=await api('/personal',{profile});
      if(!state.plans.length&&!state.favs.length&&(remote.plans.length||remote.favs.length))state=remote;
      else save();
    }catch{notice('Не удалось прочитать личные записи из PostgreSQL.');}
  }
  reset();document.querySelector('nav button').classList.add('active');
}
boot().catch(err=>notice(err.message));
