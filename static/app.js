'use strict';
const $=id=>document.getElementById(id);
const fa=(n,d=1)=>n==null?'—':Number(n).toLocaleString('fa-IR',{maximumFractionDigits:d});
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>`&#${c.charCodeAt(0)};`);
const en=s=>s.replace(/[۰-۹]/g,d=>'۰۱۲۳۴۵۶۷۸۹'.indexOf(d)).trim();
let me=null,meter=null,socket=null,charts=[],timer=null,seq=0;

function toast(t){$('msg').textContent=t;$('msg').hidden=false;clearTimeout(toast.t);toast.t=setTimeout(()=>$('msg').hidden=true,4000)}
async function api(url,method='GET',body){
  const r=await fetch(url,{method,headers:body?{'Content-Type':'application/json'}:{},body:body?JSON.stringify(body):undefined});
  const j=await r.json().catch(()=>({}));
  if(!r.ok){if(r.status===401&&me){me=null;showAuth()}throw new Error(typeof j.detail==='string'?j.detail:'ورودی نامعتبر است')}
  return j;
}
const guard=f=>async(...a)=>{try{await f(...a)}catch(e){toast(e.message)}};
const m=path=>`/api/meters/${meter}/${path}`;
const card=(title,html)=>`<section class="card"><h2>${title}</h2>${html}</section>`;
const kpi=(label,value,note='')=>`<section class="card kpi"><span class="mute">${label}</span><b>${value}</b><span class="mute">${note}</span></section>`;
const table=(head,rows)=>rows.length?`<div class="scroll"><table><tr>${head.map(h=>`<th>${h}</th>`).join('')}</tr>${rows.map(r=>`<tr>${r.map(c=>`<td>${c}</td>`).join('')}</tr>`).join('')}</table></div>`:'<p class="mute">موردی نیست.</p>';
const canvas=(id,title)=>card(title,`<div class="chart"><canvas id="${id}" role="img" aria-label="${title}"></canvas></div>`);
const css=v=>getComputedStyle(document.documentElement).getPropertyValue(v).trim();
function chart(id,type,labels,datasets){
  const colors=[css('--main'),css('--warn'),'#8a9bb0','#c9a227'];
  Chart.defaults.font.family='V';Chart.defaults.color=css('--mute');Chart.defaults.borderColor=css('--line');
  const c=new Chart($(id),{type,data:{labels,datasets:datasets.map((d,i)=>({borderColor:colors[i],backgroundColor:colors[i],borderWidth:2,pointRadius:2,...d}))},
    options:{maintainAspectRatio:false,animation:false,plugins:{legend:{display:datasets.length>1,rtl:true}}}});
  charts.push(c);return c;
}

const pages={
 async overview(){
  const d=await api(m('dashboard'));
  return [`<div class="grid">${kpi('امتیاز مصرف',fa(d.score),esc(d.class))}${kpi('مصرف '+d.month,fa(d.kwh),'کیلووات‌ساعت · الگو '+fa(d.pattern))}${kpi('نسبت به پارسال',fa(d.change)+'٪',d.change>0?'افزایش':'کاهش')}${kpi('پیش‌بینی '+d.forecast.month,fa(d.forecast.kwh),`بازه‌ی تقریبی ${fa(d.forecast.low)} تا ${fa(d.forecast.high)}`)}</div>`+
   (d.anomaly?card('⚠️ هشدار','<span class="warn">مصرف این ماه غیرعادی است؛ صفحه‌ی تحلیل را ببینید.</span>'):'')+
   `<div class="grid wide">${canvas('hist','مصرف ۱۲ ماه اخیر')}${canvas('prof','منحنی بار شبانه‌روز (درصد)')}</div>`+
   card('اجزای امتیاز',Object.entries({pattern:'رعایت الگو',improvement:'بهبود',peak:'دوری از اوج',peer:'همتایان'}).filter(([k])=>d.parts[k]!=null).map(([k,n])=>`<div class="mute">${n}: ${fa(d.parts[k])}</div><div class="bar"><i style="width:${d.parts[k]}%"></i></div>`).join('')+`<p class="mute">${esc(d.type)} · منطقه ${esc(d.region)}</p>`),
  ()=>{const l=d.history.map(h=>h.label);chart('hist','bar',l,[{label:'مصرف',data:d.history.map(h=>h.kwh)},{label:'الگو',data:d.history.map(h=>h.pattern),type:'line'}]);chart('prof','line',[...Array(24).keys()],[{data:d.profile,fill:false}])}];
 },
 async live(){
  const d=await api(m('live'));
  return [`<div class="grid">${kpi('وضعیت کنتور','<span id="dot" class="dot"></span> <span id="conn"></span>','<span id="seen"></span>')}${kpi('آخرین قرائت','<span id="now">—</span>','کیلووات‌ساعت')}${kpi('هشدارها','<span id="alerts">۰</span>','در قرائت‌های نمایش‌داده‌شده')}</div>`+
   card('کنتور آزمایشی',`<button id="on">شروع شبیه‌سازی</button> <button id="off" class="alt">توقف</button><p class="mute">هر ۱٫۵ ثانیه برابر یک ساعت است. داده ساختگی است.</p><div id="alert" class="warn" role="alert"></div>`)+canvas('rt','مصرف زنده و مقدار مورد انتظار'),
  ()=>startLive(d)];
 },
 async analytics(){
  const [d,a]=await Promise.all([api(m('dashboard')),api(m('analytics'))]);
  return [card('توضیح وضعیت این ماه',`<p class="${a.anomaly.flagged?'warn':''}">${esc(a.anomaly.summary)}</p>`+table(['مقایسه با','مقدار (kWh)','تغییر'],a.anomaly.evidence.map(e=>[esc(e.name),fa(e.reference),fa(e.change)+'٪']))+`<p class="mute">قاعده‌ی هشدار: ${a.anomaly.rule}</p>`)+
   `<div class="grid wide">${canvas('cmp','مقایسه با پارسال و مشترکان مشابه')}${canvas('sea','مصرف فصلی')}</div>`+
   card('پیشنهادهای صرفه‌جویی',table(['پیشنهاد','kWh در ماه','تومان','مبنا'],a.recommendations.map(r=>[esc(r.title),r.kwh?fa(r.kwh):'—',r.toman?fa(r.toman,0):'—',esc(r.basis)]))+'<p class="mute">برآوردها بر فرض‌های ستون مبنا استوارند.</p>')+
   card('شبیه‌ساز',`<label>کاهش مصرف <b id="pct"></b> <input type="range" id="reduce" min="0" max="30" value="10"></label><p id="sim"></p>`)+
   `<p class="mute">ساعت اوج مصرف شما ${fa(a.pattern_hours.peak_hour)} و کم‌مصرف‌ترین ساعت ${fa(a.pattern_hours.low_hour)} است.</p>`,
  ()=>{const l=d.history.map(h=>h.label);chart('cmp','line',l,[{label:'امسال',data:d.history.map(h=>h.kwh)},{label:'پارسال',data:d.history.map(h=>h.last_year)},{label:'میانه‌ی مشابه‌ها',data:d.history.map(h=>h.peers)}]);
   chart('sea','bar',a.seasonal.seasons,a.seasonal.years.map(y=>({label:fa(y.year).replace('٬',''),data:y.kwh})));
   const sim=guard(async()=>{const v=$('reduce').value,s=await api(m('simulate?reduce='+v));$('pct').textContent=fa(v)+'٪';$('sim').textContent=`قبض ماه بعد حدود ${fa(s.bill,0)} تومان (${fa(s.saving,0)} تومان کمتر)`});$('reduce').oninput=sim;sim()}];
 },
 async billing(){
  const [inv,pay]=await Promise.all([api(m('invoices')),api(m('payments'))]);
  const open=inv.filter(i=>!i.reference);
  return [`<div class="grid">${kpi('بدهی (تومان)',fa(open.reduce((s,i)=>s+i.payable,0),0),fa(open.length)+' صورتحساب باز')}${kpi('مجموع پاداش',fa(inv.reduce((s,i)=>s+i.reward,0),0),'۱۲ ماه اخیر')}</div>`+
   card('صورتحساب‌های ماهانه',table(['دوره','kWh','مبلغ','پاداش','قابل پرداخت','',''],inv.map(i=>[i.period,fa(i.kwh),fa(i.amount,0),fa(i.reward,0),fa(i.payable,0),`<a href="/api/invoices/${i.id}/pdf">PDF</a>`,i.reference?'✓ پرداخت شده':`<button data-pay="${i.id}">پرداخت آزمایشی</button>`])))+
   card('سابقه‌ی پرداخت',table(['دوره','مبلغ','وضعیت','پیگیری'],pay.map(p=>[p.period,fa(p.amount,0),{paid:'موفق',failed:'ناموفق',pending:'ناتمام'}[p.status],esc(p.reference||'—')])))+
   card('سابقه‌ی پاداش و تخفیف',table(['دوره','پاداش','دلیل'],inv.map(i=>[i.period,fa(i.reward,0),esc(i.reason)]))),
  ()=>document.querySelectorAll('[data-pay]').forEach(b=>b.onclick=guard(async()=>{location.href=(await api(`/api/invoices/${b.dataset.pay}/pay`,'POST')).redirect}))];
 },
 async service(){
  const d=await api(m('service'));
  return [card('خاموشی برنامه‌ریزی‌شده (نمونه)',d.outages.map(o=>`${o.day} ساعت ${fa(o.from)} تا ${fa(o.to)}`).join('<br>'))+
   card('گزارش خرابی',`<input id="ftext" maxlength="500" placeholder="شرح خرابی" aria-label="شرح خرابی"> <button id="send">ثبت</button>`+table(['کد','شرح','وضعیت'],d.faults.map(f=>[fa(f.id),esc(f.text),f.status==='open'?'باز':'بسته'])))
  ,()=>$('send').onclick=guard(async()=>{await api(m('faults'),'POST',{text:$('ftext').value});await render()})];
 },
 async meters(){
  return [card('کنتورهای من',table(['نام','شناسه قبض',''],me.meters.map(x=>[esc(x.nickname||'—'),x.bill_id,`<button class="alt" data-del="${x.bill_id}">حذف</button>`])))+
   card('افزودن کنتور',`<input id="bid" placeholder="شناسه قبض" aria-label="شناسه قبض"> <input id="code" placeholder="کد فعال‌سازی" aria-label="کد فعال‌سازی"> <input id="nick" placeholder="نام دلخواه" aria-label="نام دلخواه"> <button id="add">افزودن</button><p class="mute">کد فعال‌سازی را مدیر سامانه می‌دهد.</p>`),
  ()=>{$('add').onclick=guard(async()=>{await api('/api/me/meters','POST',{bill_id:en($('bid').value),code:$('code').value,nickname:$('nick').value});await start()});
   document.querySelectorAll('[data-del]').forEach(b=>b.onclick=guard(async()=>{if(confirm('این کنتور از حساب حذف شود؟')){await api('/api/me/meters/'+b.dataset.del,'DELETE');await start()}}))}];
 },
 async admin(){
  const [o,f]=await Promise.all([api('/api/admin/overview'),api('/api/admin/faults')]);
  return [`<div class="grid">${kpi('مشترکان',fa(o.subscribers))}${kpi('کاربران',fa(o.users))}${kpi('مصرف غیرعادی',fa(o.anomalies),'ماه آخر')}${kpi('خرابی باز',fa(o.open_faults))}${kpi('دریافتی آزمایشی',fa(o.revenue,0),'تومان')}</div>`+
   `<div class="grid wide">${canvas('mon','مصرف کل ماهانه (MWh)')}${canvas('cls','دسته‌های مشترکان')}</div>`+
   card('مدیریت مشترکان',`<input id="q" placeholder="جستجوی شناسه" aria-label="جستجوی شناسه"> <button id="prev" class="alt">قبلی</button> <button id="next" class="alt">بعدی</button><div id="subs"></div>`)+
   card('خرابی‌ها',table(['کد','شناسه','شرح',''],f.map(x=>[fa(x.id),x.bill_id,esc(x.text),x.status==='open'?`<button data-close="${x.id}">بستن</button>`:'بسته']))),
  ()=>{chart('mon','line',o.monthly.map(x=>x.label),[{data:o.monthly.map(x=>x.mwh)}]);chart('cls','bar',Object.keys(o.classes),[{data:Object.values(o.classes)}]);
   let p=0;const list=guard(async()=>{const r=await api(`/api/admin/subscribers?page=${p}&q=${encodeURIComponent(en($('q').value))}`);$('subs').innerHTML=table(['شناسه','نوع','منطقه','امتیاز','دسته','هشدار','کد فعال‌سازی'],r.items.map(s=>[s.bill_id,s.type,s.region,fa(s.score),s['class'],s.anomaly?'⚠️':'',`<code>${s.code}</code>`]))});
   $('q').oninput=()=>{p=0;list()};$('prev').onclick=()=>{p=Math.max(0,p-1);list()};$('next').onclick=()=>{p++;list()};list();
   document.querySelectorAll('[data-close]').forEach(b=>b.onclick=guard(async()=>{await api(`/api/admin/faults/${b.dataset.close}/close`,'POST');await render()}))}];
 }
};
const titles={overview:'داشبورد',live:'پایش زنده',analytics:'تحلیل و مقایسه',billing:'قبض و پرداخت',service:'خاموشی و خرابی',meters:'کنتورهای من',admin:'پنل مدیریت'};

function startLive(d){
  let rows=d.readings;const c=chart('rt','line',[],[{label:'مصرف',data:[]},{label:'مورد انتظار',data:[],borderDash:[5,4]}]);
  let status=d.status;
  const paint=()=>{
    const last=rows.at(-1),online=last&&Date.now()/1000-last.ts<=15;
    c.data.labels=rows.map(r=>r.hour+':00');c.data.datasets[0].data=rows.map(r=>r.kwh);c.data.datasets[1].data=rows.map(r=>r.expected);
    c.data.datasets[0].pointRadius=rows.map(r=>r.alert?7:2);c.update();
    $('dot').className='dot'+(online?' ok':'');$('conn').textContent=online?'متصل':'قطع';
    $('seen').textContent=last?'آخرین ارتباط '+new Date(last.ts*1000).toLocaleTimeString('fa-IR'):'هنوز داده‌ای نرسیده';
    $('now').textContent=fa(last?.kwh,3);$('alerts').textContent=fa(rows.filter(r=>r.alert).length);
  };
  socket=new WebSocket(`${location.protocol==='https:'?'wss':'ws'}://${location.host}/ws/meters/${meter}`);
  socket.onmessage=e=>{const r=JSON.parse(e.data);rows=[...rows,r].slice(-48);if(r.alert)$('alert').textContent=`⚠️ ساعت ${fa(r.hour)}: مصرف ${fa(r.kwh,3)} خیلی بیشتر از انتظار (${fa(r.expected,3)}) است.`;paint()};
  socket.onclose=()=>{if($('conn'))toast('ارتباط زنده قطع شد؛ صفحه را دوباره باز کنید')};
  timer=setInterval(()=>{paint();if(socket.readyState===1)socket.send('ping')},5000);
  $('on').onclick=guard(()=>api(m('demo'),'POST'));$('off').onclick=guard(()=>api(m('demo'),'DELETE'));
  paint();
}
function cleanup(){charts.forEach(c=>c.destroy());charts=[];clearInterval(timer);if(socket){socket.onclose=null;socket.close();socket=null}}
async function render(){
  const run=++seq;
  let name=location.hash.slice(1);if(!pages[name]||(name==='admin'&&me.role!=='admin'))name=me.role==='admin'?'admin':'overview';
  if(!meter&&!['admin','meters'].includes(name))name='meters';
  cleanup();$('title').textContent=titles[name];
  $('meter').hidden=['admin','meters'].includes(name)||!meter;
  document.querySelectorAll('#nav a').forEach(a=>a.classList.toggle('on',a.hash==='#'+name));
  $('page').innerHTML='<p class="mute">در حال بارگذاری…</p>';
  const [html,after]=await pages[name]();
  if(run!==seq)return;                         // the user already moved on
  cleanup();$('page').innerHTML=html;after?.();
}
function showAuth(){seq++;cleanup();$('app').hidden=true;$('auth').hidden=false}
async function start(){
  me=await api('/api/me');$('auth').hidden=true;$('app').hidden=false;
  const ids=me.meters.map(x=>x.bill_id);if(!ids.includes(meter))meter=ids[0]||null;
  $('meter').innerHTML=me.meters.map(x=>`<option value="${x.bill_id}">${esc(x.nickname||'کنتور')} (${x.bill_id})</option>`).join('');
  if(meter)$('meter').value=meter;
  $('nav').innerHTML='<b>⚡ کنتور هوشمند</b>'+Object.entries(titles).filter(([k])=>k!=='admin'||me.role==='admin').map(([k,v])=>`<a href="#${k}">${v}</a>`).join('')+'<a href="#" id="out">خروج</a>';
  $('out').onclick=guard(async e=>{e.preventDefault();await api('/api/auth/logout','POST');me=null;meter=null;location.hash='';showAuth()});
  await render();
}
$('meter').onchange=guard(async()=>{meter=$('meter').value;await render()});
window.onhashchange=guard(async()=>{if(me&&location.hash)await render()});
$('auth').onsubmit=guard(async e=>{
  e.preventDefault();const body={username:$('user').value,password:$('pass').value};
  if(e.submitter?.value==='register')await api('/api/auth/register','POST',body);
  await api('/api/auth/login','POST',body);$('pass').value='';await start();
});
start().catch(showAuth);
