'use strict';
const $ = id => document.getElementById(id);
const icons = {
  globe:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M2 12h20M12 2c6 5 6 15 0 20-6-5-6-15 0-20',
  info:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 11v5m0-9v.4',
  calendar:'M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2M7 3v4m10-4v4M3 10h18',
  download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
  money:'M19 7c0-6-11-6-11 0 0 4 3 9-3 13h14M5 12h10',
  bag:'M4 8h16l1 13H3L4 8Zm4 2V6a4 4 0 1 1 8 0v4',
  basket:'M2 9h20M3 9l2 11h14l2-11M7 9l4-6m6 6-4-6M9 13v3m6-3v3',
  box:'M12 2 3 7v10l9 5 9-5V7L12 2Zm0 20V12L3 7m9 5 9-5M7.5 4.5l9 5'
};
const icon = id => `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${icons[id]}"/></svg>`;
document.querySelectorAll('[data-icon]').forEach(el=>el.innerHTML=icon(el.dataset.icon));
const num = v => v.toLocaleString('en-GB');
const gbp = (p,d=0) => '£'+(p/100).toLocaleString('en-GB',{maximumFractionDigits:d,minimumFractionDigits:d});
const pct = (n,d) => d ? (100*n/d).toFixed(1)+'%' : '—';
const compact = (v,money=false) => (money?'£':'')+new Intl.NumberFormat('en-GB',{notation:'compact',maximumFractionDigits:2}).format(v);
const escapeHTML = text => String(text).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const nameOf = p => escapeHTML(p.name.toLowerCase().replace(/\b[a-z]/g,c=>c.toUpperCase()));
const weekdays = ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'];
const mon = ['Dec','Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov'];
const titles = {overview:'Sales overview',products:'Product performance',customers:'Customer behaviour'};
let tab='overview', trend='net', rank='units', data, csv;
const palette = ['#f0effc','#e1ddff','#c1bbfa','#9b90f6','#7665e9','#5040cf','#362698'];

function showTip(el,x,y){
  const t=$('tip');
  t.textContent=el.dataset.tip;
  t.hidden=false;
  t.style.left=Math.max(6,Math.min(innerWidth-t.offsetWidth-8,x+10))+'px';
  t.style.top=Math.max(6,Math.min(innerHeight-t.offsetHeight-8,y-t.offsetHeight-9))+'px';
}
function hide(){ $('tip').hidden=true; }
document.addEventListener('pointermove',e=>{
  const el=e.target.closest('[data-tip]');
  if(el)showTip(el,e.clientX,e.clientY);else hide();
});
document.addEventListener('focusin',e=>{
  const el=e.target.closest('[data-tip]');
  if(el){const pos=el.getBoundingClientRect();showTip(el,pos.left,pos.top);}
});
document.addEventListener('focusout',hide);
document.addEventListener('keydown',e=>{if(e.key==='Escape')hide();});
window.addEventListener('scroll',hide);

function spark(id,values,color){
  const lo=Math.min(...values),span=Math.max(...values)-lo||1;
  const points=values.map((v,i)=>[i*9,36-32*(v-lo)/span]);
  const line='M'+points.join(' L');
  return `<svg aria-hidden="true" class="spark" viewBox="0 0 100 44" preserveAspectRatio="none">
  <defs><linearGradient id="${id}" x2="0" y2="1"><stop stop-color="${color}" stop-opacity=".23"/><stop offset="1" stop-color="${color}" stop-opacity="0"/></linearGradient></defs>
  <path d="${line} V44 H0Z" fill="url(#${id})"/><path d="${line}" stroke="${color}" fill="none" stroke-width="2.4" stroke-linejoin="round"/></svg>`;
}
function metrics(){
  const m=data.metrics;
  const groups=[
    ['money','Net revenue',compact(m.net/100,true),'#5c4ce3','#f0edff',x=>x.net,gbp(m.net,2)],
    ['bag','Orders',num(m.orders),'#009d89','#def7f0',x=>x.orders,num(m.orders)],
    ['basket','Avg. order value',gbp(m.gross/m.orders,2),'#df7925','#fff0e1',x=>x.gross/x.orders,gbp(m.gross/m.orders,2)],
    ['box','Net units',compact(m.units),'#347bea','#e6f0ff',x=>x.units,num(m.units)]
  ];
  return '<div class="metrics">'+groups.map(([id,title,val,color,pale,fn,full])=>`<div tabindex="0" data-tip="${title} · ${full}" class="card kpi" style="--pale:${pale};--tone:${color}">
    <div class="label"><span>${icon(id)}</span>${title}</div><strong>${val}</strong>${spark(id,data.months.map(fn),color)}</div>`).join('')+'</div>';
}
function plot(){
  const box=$('chart');
  if(!box)return;
  const w=box.clientWidth,h=box.clientHeight,left=56,base=h-30;
  const values=data.months.map(x=>trend==='net'?x.net/100:x.orders);
  const high=Math.max(...values),peak=values.indexOf(high);
  const unit=10**Math.floor(Math.log10(high/4));
  const step=Math.ceil(high/4/unit*2)*unit/2;
  const dx=(w-left-18)/11, x=i=>left+dx*i, y=v=>base-(base-28)*v/(4*step);
  const label=v=>trend==='net'?compact(v,true):num(v);
  const path='M'+values.map((v,i)=>[x(i),y(v)]).join(' L');
  let svg=`<defs><linearGradient id="wash" x2="0" y2="1"><stop stop-color="#6955fa" stop-opacity=".25"/><stop offset="1" stop-color="#6955fa" stop-opacity=".015"/></linearGradient></defs>`;
  for(let i=0;i<=4;i++){
    svg+=`<path d="M${left} ${y(i*step)}H${w-15}" stroke="#e1e5ee" stroke-dasharray="4 4"/>
      <text x="${left-10}" y="${y(i*step)+4}" text-anchor="end">${label(step*i)}</text>`;
  }
  svg+=`<path d="${path} L${x(11)} ${base}H${left}Z" fill="url(#wash)"/>
    <path d="${path}" stroke="#5d4ce6" stroke-width="3" fill="none" stroke-linejoin="round"/>`;
  values.forEach((v,i)=>{
    const t=mon[i]+' '+data.months[i].month.slice(0,4)+' · '+(trend==='net'?gbp(data.months[i].net,2):num(v)+' orders');
    const xx=x(i),yy=y(v);
    if(w>480||i%2===0||i===11&&w>370)svg+=`<text x="${xx}" y="${h-5}" text-anchor="middle">${mon[i]}</text>`;
    svg+=`<g tabindex="0" role="img" aria-label="${t}" class="hit" data-tip="${t}">
      <circle class="point" cx="${xx}" cy="${yy}" r="${i===peak?5:3.6}" fill="${i===peak?'#5d4ce6':'white'}" stroke="#5d4ce6" stroke-width="2.2"/>
      <rect x="${xx-dx/2}" y="8" width="${dx}" height="${base-8}" fill="transparent"/></g>`;
  });
  const bx=Math.min(x(peak)-38,w-78),by=Math.max(0,y(high)-36);
  svg+=`<g pointer-events="none"><rect x="${bx}" y="${by}" width="77" height="25" fill="#5848dc" rx="6"/>
    <text class="peak" x="${bx+38}" y="${by+17}" text-anchor="middle">${label(high)}</text></g>`;
  box.innerHTML=`<svg role="group" aria-label="Monthly trend" viewBox="0 0 ${w} ${h}">${svg}</svg>`;
}
function sortedProducts(){
  return [...data.products].sort((a,b)=>b[rank]-a[rank]||a.sku.localeCompare(b.sku)).slice(0,20);
}
function ranking(){
  const top=sortedProducts();
  return top.slice(0,5).map(p=>`<div class="rank">
    <div class="between"><span>${nameOf(p)}</span><b>${rank==='units'?num(p.units):gbp(p.net)}</b></div>
    <div class="track"><i style="width:${100*p[rank]/top[0][rank]}%"></i></div></div>`).join('');
}
function heatmap(){
  const peak=data.hours.reduce((a,b)=>a[2]>b[2]?a:b);
  let grid='<div class="heat"><span></span>';
  for(let h=6;h<=20;h++)grid+=`<span>${h}</span>`;
  weekdays.forEach((day,d)=>{
    grid+=`<div>${day.slice(0,3)}</div>`;
    for(let h=6;h<=20;h++){
      const count=data.hours.find(t=>t[0]===d&&t[1]===h)?.[2]||0;
      const tip=`${day} ${h}:00–${h+1}:00 · ${count} ${count===1?'order':'orders'}`;
      grid+=`<div role="img" aria-label="${tip}" class="cell" style="--fill:${palette[Math.ceil(6*count/peak[2])]}" data-tip="${tip}"></div>`;
    }
  });
  return `<section class="card"><h2>Peak buying times</h2><p class="sub">Busiest hour · ${weekdays[peak[0]]}s from ${peak[1]}:00 to ${peak[1]+1}:00 · ${peak[2]} orders</p>
    ${grid}</div><div class="legend">Fewer ${palette.map(c=>`<i style="background:${c}"></i>`).join('')} More orders</div></section>`;
}
function donut(){
  const m=data.metrics,share=pct(m.repeat,m.identified);
  return `<section class="card"><h2>Customer mix</h2><p class="sub">${num(m.identified)} identified customers</p>
   <div class="ring" style="--share:${share}"><strong>${share}</strong><span class="meta">Repeat</span></div>
   <div class="key"><i style="--tone:#5c4ce3"></i>Repeat buyers<b>${num(m.repeat)}</b></div>
   <div class="key"><i style="--tone:#24b9a4"></i>One-time buyers<b>${num(m.identified-m.repeat)}</b></div></section>`;
}
const rankSelect=()=>`<select id="rank" aria-label="Rank products by"><option value="units">Net units</option><option value="net">Revenue</option></select>`;
function overview(){
  csv=data.months.map(m=>({month:m.month,gross_gbp:m.gross/100,credits_gbp:m.credits/100,net_gbp:m.net/100,net_units:m.units,orders:m.orders,identified_buyers:m.buyers}));
  return metrics()+`<div class="grid">
   <section class="card"><div class="between"><h2>Monthly performance</h2>
    <select id="trend" aria-label="Monthly metric"><option value="net">Net revenue</option><option value="orders">Orders</option></select></div>
    <div class="plot" id="chart"></div></section>
   <section class="card"><div class="between"><h2>Top products</h2>${rankSelect()}</div>
   <div id="ranking">${ranking()}</div><a class="more" href="#products">View top 20 products</a></section>
   ${heatmap()}${donut()}</div>`;
}
function table(headers,rows,numeric){
  const cell=(tag,v,i)=>`<${tag} class="${i>=numeric?'num':''}">${v}</${tag}>`;
  return `<div class="tablebox"><table><thead><tr>${headers.map((v,i)=>cell('th',v,i)).join('')}</tr></thead>
   <tbody>${rows.map(r=>'<tr>'+r.map((v,i)=>cell('td',v,i)).join('')+'</tr>').join('')}</tbody></table></div>`;
}
function products(){
  const list=sortedProducts();
  csv=list.map(p=>({sku:p.sku,name:p.name,net_units:p.units,orders:p.orders,net_gbp:p.net/100}));
  return `<section class="card"><div class="between"><h2>Top 20 products</h2>${rankSelect()}</div>
    <p class="sub">Ranked by ${rank==='units'?'units after credits':'revenue after credits'}. Orders count invoices containing each product.</p>
    ${table(['Rank','Product','Stock code','Net units','Orders','Net revenue'],list.map((p,i)=>[i+1,nameOf(p),p.sku,num(p.units),num(p.orders),gbp(p.net,2)]),3)}</section>`;
}
function customers(){
  const groups=[...data.segments].sort((a,b)=>a.orders/a.buyers-b.orders/b.buyers);
  const m=data.metrics,known=m.known_gross;
  csv=groups.map(s=>({purchases:s.frequency,customers:s.buyers,orders:s.orders,gross_gbp:s.gross/100}));
  return `<div class="grid"><section class="card"><h2>Purchase frequency</h2>
    <p class="sub">Identified customers accounted for ${pct(known,m.gross)} of gross sales.</p>
    ${table(['Purchases','Customers','Orders','Gross sales','Share'],groups.map(s=>[s.frequency,num(s.buyers),num(s.orders),gbp(s.gross),pct(s.gross,known)]),1)}
    <p class="sub">Share of gross sales among identified buyers in this market.</p></section>
    ${donut()}</div>
    <section class="card"><h2>Revenue by country</h2><p class="sub">All purchases, including anonymous orders</p>
    ${table(['Country','Orders','Net units','Net revenue','Share'],data.countries.map(c=>[escapeHTML(c.country),num(c.orders),num(c.units),gbp(c.net,2),pct(c.net,m.net)]),1)}</section>`;
}
function render(){
  hide();
  const hash=location.hash.slice(1);
  tab=Object.hasOwn(titles,hash)?hash:'overview';
  data=window.RETAIL[$('market').value];
  $('title').textContent=titles[tab];
  document.querySelectorAll('nav a').forEach(a=>{
    if(a.hash==='#'+tab)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');
  });
  $('content').innerHTML={overview,products,customers}[tab]();
  if($('trend')){
    $('trend').value=trend;
    $('trend').onchange=e=>{trend=e.target.value;plot();};
    plot();
  }
  if($('rank')){
    $('rank').value=rank;
    $('rank').onchange=e=>{
      rank=e.target.value;
      if(tab==='overview')$('ranking').innerHTML=ranking();
      else{render();$('rank').focus();}
    };
  }
}
$('market').onchange=render;
$('about').onclick=()=>$('method').showModal();
$('download').onclick=()=>{
  const quote=x=>'"'+String(x).replaceAll('"','""')+'"';
  const rows=[Object.keys(csv[0]),...csv.map(r=>Object.values(r))];
  const blob=new Blob(['\uFEFF'+rows.map(r=>r.map(quote).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'});
  const a=document.createElement('a');
  a.href=URL.createObjectURL(blob);
  a.download=`counterpoint-${tab}-${$('market').value}.csv`;
  a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),1000);
};
window.addEventListener('hashchange',()=>{render();window.scrollTo(0,0);});
window.addEventListener('resize',plot);
render();
