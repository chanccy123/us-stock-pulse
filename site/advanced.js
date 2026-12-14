'use strict';
const v2={topicKey:'week',topic:null,days:60,chart:null,request:0};
const stockButton=t=>`<button class="symbol-link" data-stock="${esc(t)}">${esc(t)}</button>`;
function topics(){
 const rows=[...(state.data?.theme_rotation||[])].sort((a,b)=>(b[v2.topicKey]??-Infinity)-(a[v2.topicKey]??-Infinity));
 if(!rows.length){$('topic-heat').textContent='暂无V2题材数据，请重新部署。';return;}
 if(!rows.some(r=>r.symbol===v2.topic))v2.topic=rows[0].symbol;
 const val=r=>r[v2.topicKey], label=r=>v2.topicKey==='relative'?(n(val(r))?`${fmt(val(r))} pp`:'—'):pct(val(r));
 $('topic-heat').innerHTML=rows.map(r=>`<button class="heat topic-tile ${r.symbol===v2.topic?'selected':''}" data-topic="${esc(r.symbol)}" style="background:${!n(val(r))?'#475569':val(r)>0?'#216d57':val(r)<0?'#8e4050':'#475569'}"><small>${esc(r.name)} · ${esc(r.symbol)}</small><b>${label(r)}</b></button>`).join('');
 $('topic-table').innerHTML=table(['题材','ETF','1日','5日','20日','相对SPY(pp)','代表股上涨占比','覆盖','当日领涨'],rows.map(r=>[`<button class="symbol-link" data-topic="${esc(r.symbol)}">${esc(r.name)}</button>`,stockButton(r.symbol),colorVal(r.day),colorVal(r.week),colorVal(r.month),`<span class="${sign(r.relative)}">${fmt(r.relative)}</span>`,n(r.advance)?fmt(r.advance,1)+'%':'—',`${r.coverage}/${r.total}`,r.members.length?stockButton(r.members[0].symbol)+' '+colorVal(r.members[0].day):'—']));
 const r=rows.find(x=>x.symbol===v2.topic);$('topic-title').textContent=r.name+' · 代表股';$('topic-coverage').textContent=`有效 ${r.coverage}/${r.total}`;$('topic-members').innerHTML=table(['股票','1日','5日','20日'],r.members.map(m=>[stockButton(m.symbol),colorVal(m.day),colorVal(m.week),colorVal(m.month)]));
}
function review(d){const r=d.review;$('review-kind').textContent=r?.kind==='ai'?'AI 生成':'规则复盘';$('review-meta').textContent=r?`${r.as_of} · ${r.status}${r.model?' · '+r.model:''}`:'尚未生成V2复盘';$('review-text').textContent=r?.text||'请运行新版数据采集工作流。';}
async function selectStock(symbol,scroll=false){
 const d=state.data;symbol=String(symbol).trim().toUpperCase().replace(/\./g,'-');if(!d)return;
 const request=++v2.request;v2.chart=null;$('chart-symbol').value=symbol;$('chart-summary').innerHTML='';$('candle-chart').innerHTML='';$('indicator-chart').innerHTML='';$('chart-detail').textContent='';$('chart-meta').textContent='';
 if(scroll)$('stock-chart').scrollIntoView({behavior:'smooth'});
 if(!d.chart_symbols?.some(x=>x.symbol===symbol)){ $('chart-status').textContent='当前股票池没有此代码的K线数据，请从搜索列表选择。';return; }
 $('chart-status').textContent='正在读取 '+symbol+' 日线…';
 try{const response=await fetch(`data/charts/${encodeURIComponent(symbol)}.json`,{cache:'no-store'});if(!response.ok)throw Error('行情文件未找到');const c=await response.json();if(request!==v2.request)return;if(c.symbol!==symbol||c.as_of!==d.as_of||c.mode!==d.mode||c.generated_at!==d.generated_at)throw Error('行情与当前快照不一致，请刷新');v2.chart=c;drawStock();}catch(e){if(request===v2.request)$('chart-status').textContent='K线载入失败：'+e.message;}
}
function drawStock(){
 const c=v2.chart;if(!c)return;const a=c.rows.slice(-v2.days);const bars=a.filter(r=>n(r[4]));if(!bars.length){$('chart-status').textContent='该周期没有有效OHLC数据。';return;}
 const last=bars.at(-1);const latest=a.at(-1);const prev=a.at(-2);const ret=n(latest[4])&&prev&&n(prev[4])&&prev[4]>0?(latest[4]/prev[4]-1)*100:null;
 $('chart-status').textContent=`${c.symbol} · ${c.mode==='demo'?'合成演示':'收盘历史'} · ${bars.length}/${a.length} 个有效交易日${last[0]!==c.as_of?' · 最后有效日 '+last[0]:''}`;$('chart-meta').textContent='快照 '+c.as_of;
 $('chart-summary').innerHTML=metric('复权收盘',fmt(last[4]),last[0])+metric('当日变化',pct(ret),'相邻交易日',sign(ret))+metric('RSI(14)',fmt(last[9],1),'0–100')+metric('MACD 柱',fmt(last[12],3),'DIF − DEA',sign(last[12]));
 const W=1000,L=65,R=25,T=16,H=310,P=218,V=280, step=(W-L-R)/a.length,x=i=>L+step*(i+.5);
 const pvals=bars.flatMap(r=>[r[1],r[2],r[3],r[4],r[6],r[7],r[8]]).filter(n);let lo=Math.min(...pvals),hi=Math.max(...pvals);let pad=Math.max((hi-lo)*.05,hi*.002,.001);lo-=pad;hi+=pad;
 const y=p=>T+(hi-p)/(hi-lo)*(P-T);const vmax=Math.max(1,...a.map(r=>r[5]).filter(n));const volY=p=>V-p/vmax*48;const candleWidth=Math.max(1,Math.min(step*.72,12));
 const svgStart=h=>`<svg viewBox="0 0 ${W} ${h}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="${esc(c.symbol)} 日线技术图">`;
 const line=(x1,y1,x2,y2,col='var(--line)',extra='')=>`<line x1="${x1}" x2="${x2}" y1="${y1}" y2="${y2}" stroke="${col}" ${extra}/>`;
 const txt=(xx,yy,t,extra='')=>`<text x="${xx}" y="${yy}" fill="var(--muted)" font-size="11" ${extra}>${esc(t)}</text>`;
 const path=(k,scale,color)=>{let d='',on=false;a.forEach((r,i)=>{if(n(r[k])){d+=`${on?'L':'M'}${x(i).toFixed(2)} ${scale(r[k]).toFixed(2)} `;on=true;}else on=false;});return `<path d="${d}" fill="none" stroke="${color}" stroke-width="1.7"/>`;};
 let s=svgStart(H);for(let j=0;j<=4;j++){let p=lo+(hi-lo)*j/4;s+=line(L,y(p),W-R,y(p))+txt(L-7,y(p)+4,fmt(p),'text-anchor="end"');}s+=line(L,V,W-R,V)+txt(4,245,'成交量');
 a.forEach((r,i)=>{let xx=x(i),color=r[4]>=r[1]?'var(--up)':'var(--down)';if(n(r[4])){s+=line(xx,y(r[2]),xx,y(r[3]),color)+`<rect x="${xx-candleWidth/2}" y="${Math.min(y(r[1]),y(r[4]))}" width="${candleWidth}" height="${Math.max(1,Math.abs(y(r[1])-y(r[4])))}" fill="${color}"/>`;}if(n(r[5]))s+=`<rect x="${xx-candleWidth/2}" y="${volY(r[5])}" width="${candleWidth}" height="${Math.max(0,V-volY(r[5]))}" fill="${n(r[4])?color:'var(--muted)'}" opacity=".7"/>`;if(i===0||i===a.length-1||i%Math.max(1,Math.floor(a.length/5))===0)s+=txt(xx,H-8,r[0].slice(5),'text-anchor="middle"');});
 s+=path(6,y,'var(--blue)')+path(7,y,'var(--amber)')+path(8,y,'#b58cf3');
 a.forEach((r,i)=>{s+=`<rect class="candle-hit" data-bar="${i}" x="${x(i)-step/2}" y="${T}" width="${step}" height="${V-T}" fill="transparent"><title>${esc(r[0])} O:${fmt(r[1])} H:${fmt(r[2])} L:${fmt(r[3])} C:${fmt(r[4])}</title></rect>`;});$('candle-chart').innerHTML=s+'</svg>';
 const detail=r=>{$('chart-detail').textContent=`${r[0]}　开 ${fmt(r[1])}　高 ${fmt(r[2])}　低 ${fmt(r[3])}　收 ${fmt(r[4])}　量 ${fmt(r[5],0)}　RSI ${fmt(r[9],1)}　DIF ${fmt(r[10],3)}　DEA ${fmt(r[11],3)}`;};detail(last);$('candle-chart').onpointermove=e=>{const i=e.target.dataset.bar;if(i!==undefined)detail(a[Number(i)]);};$('candle-chart').onclick=e=>{const i=e.target.dataset.bar;if(i!==undefined)detail(a[Number(i)]);};
 const ry=v=>12+(100-v)*.78;const mvals=a.flatMap(r=>[r[10],r[11],r[12]]).filter(n);const max=Math.max(.001,...mvals.map(Math.abs));const my=v=>155-v/max*39;
 let z=svgStart(207)+txt(4,12,'RSI(14)')+txt(4,110,'MACD');for(const level of [30,70])z+=line(L,ry(level),W-R,ry(level),'var(--muted)','stroke-dasharray="4 4"')+txt(L-6,ry(level)+4,level,'text-anchor="end"');z+=path(9,ry,'#b58cf3')+line(L,my(0),W-R,my(0))+txt(L-6,my(0)+4,'0','text-anchor="end"');a.forEach((r,i)=>{if(n(r[12]))z+=`<rect x="${x(i)-candleWidth/2}" y="${Math.min(my(0),my(r[12]))}" width="${candleWidth}" height="${Math.abs(my(r[12])-my(0))}" fill="${r[12]>=0?'var(--up)':'var(--down)'}" opacity=".7"/>`;});z+=path(10,my,'var(--blue)')+path(11,my,'var(--amber)')+txt(W-175,108,'DIF / DEA / 柱状图');$('indicator-chart').innerHTML=z+'</svg>';
}
function initV2(d){topics();review(d);$('chart-list').innerHTML=(d.chart_symbols||[]).map(r=>`<option value="${esc(r.symbol)}">${esc(r.name)}</option>`).join('');const current=$('chart-symbol').value;const preferred=(d.chart_symbols||[]).find(r=>r.symbol===current)||(d.chart_symbols||[]).find(r=>r.symbol==='NVDA')||d.chart_symbols?.[0];if(preferred)selectStock(preferred.symbol);else $('chart-status').textContent='暂无K线数据，请运行新版工作流。';}
$('topic-period').addEventListener('click',e=>{if(!e.target.dataset.key)return;v2.topicKey=e.target.dataset.key;$('topic-period').querySelectorAll('button').forEach(b=>b.classList.toggle('active',b===e.target));topics();});
$('chart-range').addEventListener('click',e=>{if(!e.target.dataset.days)return;v2.days=Number(e.target.dataset.days);$('chart-range').querySelectorAll('button').forEach(b=>b.classList.toggle('active',b===e.target));drawStock();});
$('chart-form').addEventListener('submit',e=>{e.preventDefault();selectStock($('chart-symbol').value);});
document.addEventListener('click',e=>{const stock=e.target.closest('[data-stock]');const topic=e.target.closest('[data-topic]');if(stock)selectStock(stock.dataset.stock,true);else if(topic){v2.topic=topic.dataset.topic;topics();}});
document.addEventListener('pulse:snapshot',e=>initV2(e.detail));if(state.data)initV2(state.data);
