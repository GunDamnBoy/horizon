/* 貼圖直接用數字算，不經過 canvas：iPhone 的 Safari 會在 canvas 讀出時加雜訊，漸層會出現黑斑 */
const TexGrad=(T,stops,h=512)=>{const d=new Uint8Array(h*4*4),hx=c=>[1,3,5].map(i=>parseInt(c.slice(i,i+2),16)),S=stops.map(s=>[s[0],hx(s[1])]);for(let y=0;y<h;y++){const t=1-(y+.5)/h;let i=0;while(i<S.length-2&&t>S[i+1][0])i++;const a=S[i],b=S[i+1],u=Math.min(1,Math.max(0,(t-a[0])/(b[0]-a[0])));for(let x=0;x<4;x++){const o=(y*4+x)*4;for(let k=0;k<3;k++)d[o+k]=Math.round(a[1][k]+(b[1][k]-a[1][k])*u);d[o+3]=255}}const t=new T.DataTexture(d,4,h,T.RGBAFormat);t.magFilter=t.minFilter=T.LinearFilter;t.needsUpdate=true;return t};
const TexGlow=(T,stops,n=128)=>{const d=new Uint8Array(n*n*4);for(let y=0;y<n;y++)for(let x=0;x<n;x++){const r=Math.min(1,Math.hypot(x+.5-n/2,y+.5-n/2)/(n/2)),o=(y*n+x)*4;let i=0;while(i<stops.length-2&&r>stops[i+1][0])i++;const a=stops[i],b=stops[i+1],u=Math.min(1,Math.max(0,(r-a[0])/(b[0]-a[0])));d[o]=d[o+1]=d[o+2]=255;d[o+3]=Math.round(255*(a[1]+(b[1]-a[1])*u))}const t=new T.DataTexture(d,n,n,T.RGBAFormat);t.magFilter=t.minFilter=T.LinearFilter;t.needsUpdate=true;return t};
/* 手機頁籤列：電腦版右上角的連結，在手機上變成站名下方一排可左右滑的頁籤。首屏往下捲時貼在頂端並標出現在位置；離開首屏後往上滑才出現 */
function MTabs(nav,stage,o={}){
const src=nav?[...nav.querySelectorAll('a')]:[];if(!src.length||!stage||document.querySelector('.mtabs'))return;
const st=document.createElement('style');st.textContent=`.mtabs{display:none}@media(max-width:${o.max||899}px){.mtabs{display:block;position:sticky;top:-56px;height:102px;margin-bottom:-102px;z-index:${o.z||25};pointer-events:none;transition:transform .28s,visibility .28s}.mtabs.off{transform:translateY(-104px);visibility:hidden}.reading .mtabs{display:none}.mtabs>div{position:absolute;inset:56px 0 0;pointer-events:auto;transition:background .25s}.mtabs.st>div{background:rgba(${o.k||'var(--k)'},.93)}.mtabs ul{display:flex;gap:0 22px;list-style:none;margin:0;padding:0 18px;overflow-x:auto;overscroll-behavior-x:contain;scrollbar-width:none;-webkit-mask-image:linear-gradient(90deg,#000 calc(100% - 44px),transparent);mask-image:linear-gradient(90deg,#000 calc(100% - 44px),transparent)}.mtabs.end ul{-webkit-mask-image:none;mask-image:none}.mtabs ul::-webkit-scrollbar{display:none}.mtabs li{flex:none;margin:0;padding:0}.mtabs a{display:flex;align-items:center;height:46px;font:500 15px/1 "Noto Sans TC","PingFang TC",sans-serif;letter-spacing:0;color:inherit;text-decoration:none;white-space:nowrap;box-shadow:none}.mtabs a[aria-current]{font-weight:700;box-shadow:inset 0 -2.5px currentColor}.mtabs a:focus-visible{outline:3px solid currentColor;outline-offset:-4px}}@media(max-width:${o.max||899}px) and (prefers-reduced-motion:reduce){.mtabs{transition:none}}`;document.head.append(st);
const bar=document.createElement('nav');bar.className='mtabs';bar.setAttribute('aria-label','頁籤');bar.innerHTML='<div><ul></ul></div>';const ul=bar.querySelector('ul'),L=src.map(a=>{const c=document.createElement('a');c.href=a.getAttribute('href');c.textContent=a.textContent;const li=document.createElement('li');li.append(c);ul.append(li);const h=c.getAttribute('href');return{c,id:h[0]==='#'?h.slice(1):''}});
bar.style.color=getComputedStyle(stage).color;stage.before(bar);
const calm=matchMedia('(prefers-reduced-motion:reduce)').matches;let on=null,py=scrollY,tk=0;
ul.addEventListener('click',e=>{const l=L.find(x=>x.c===e.target.closest('a')),t=l&&l.id&&document.getElementById(l.id);if(t){e.preventDefault();t.scrollIntoView({behavior:calm?'auto':'smooth'})}});
const end=()=>bar.classList.toggle('end',ul.scrollLeft+ul.clientWidth>=ul.scrollWidth-6);ul.addEventListener('scroll',end,{passive:true});
function upd(){tk=0;const y=scrollY,top=stage.getBoundingClientRect(),past=top.bottom<120;bar.classList.toggle('st',top.top<-48);
if(!past)bar.classList.remove('off');else if(o.own)bar.classList.add('off');else if(y>py+6)bar.classList.add('off');else if(y<py-10)bar.classList.remove('off');if(Math.abs(y-py)>6)py=y;
let c=null,m=-1e9;for(const l of L){const t=l.id&&document.getElementById(l.id);if(!t||!t.offsetParent&&!t.offsetHeight)continue;const r=t.getBoundingClientRect().top;if(r<innerHeight*.45&&r>m){m=r;c=l}}
if(c!==on){on&&on.c.removeAttribute('aria-current');on=c;if(c){c.c.setAttribute('aria-current','true');const li=c.c.parentNode;ul.scrollTo({left:li.offsetLeft-(ul.clientWidth-li.offsetWidth)/2,behavior:calm?'auto':'smooth'})}else ul.scrollTo({left:0,behavior:calm?'auto':'smooth'})}}
addEventListener('scroll',()=>{tk=tk||requestAnimationFrame(upd)},{passive:true});addEventListener('resize',()=>{end();upd()});end();upd()}
{
const $=i=>document.getElementById(i),$$=s=>[...document.querySelectorAll(s)],D=window.DATA,S=D.s,M=D.months,calm=matchMedia('(prefers-reduced-motion:reduce)').matches;
const css=k=>getComputedStyle(document.documentElement).getPropertyValue(k).trim(),nf=(x,d=0)=>x.toLocaleString('zh-TW',{minimumFractionDigits:d,maximumFractionDigits:d}),set=(i,t)=>{const e=$(i);if(e)e.textContent=t};
// 文字數字
const n=new Date(),left=Math.max(0,Math.round((new Date(2027,6,10)-new Date(n.getFullYear(),n.getMonth(),n.getDate()))/864e5));$$('[data-cd]').forEach(e=>e.textContent=left);
set('tsv',nf(S.ts.v));set('tsy',nf(S.ts.yr));set('lsv',nf(S.ls.v));set('lsy',nf(S.ls.yr));
const dp={air:1,twd:2,us10:2,hy:2,pcr:0};
$$('[data-v]').forEach(e=>e.textContent=nf(S[e.dataset.v].v,dp[e.dataset.v]));$$('[data-p]').forEach(e=>e.textContent=nf(S[e.dataset.p].p));$$('[data-y]').forEach(e=>e.textContent=nf(S[e.dataset.y].yr,dp[e.dataset.y]));
set('gn',D.gj.n);set('gr',D.gj.red);set('gx',D.gj.mx);set('gy',D.gj.days);set('pr',nf(D.pw.res,1));
set('sf',nf(D.sar.f));set('st',nf(D.sar.t));set('sp',D.sar.pm);set('se',D.sar.east);set('sd',D.sar.days);
// 跟著資料走的文字
const H=(i,t)=>{const e=$(i);if(e)e.innerHTML=t},md=t=>{const[,m,d]=t.split('-');return`${+m} 月 ${+d} 日`},ymd=t=>`${t.slice(0,4)} 年 ${md(t)}`,ch=(x,u,d)=>Math.abs(x)<3?'差不多':(x>0?u:d)+` ${nf(Math.abs(x))}%`;
{const[A,B]=D.yr,ad=A<=-45&&A>=-55;set('asof',D.d1.replace(/-/g,'.'));set('asof2',D.d1.replace(/-/g,'.'));
H('h1',`<span>${ad?'飛機少了一半':A<=-10?'飛機變少':A>=10?'飛機變多':'飛機沒什麼變'}，</span><span>${B>=10?(A<=-10?'船卻更多':'船也更多'):B<=-10?(A<=-10?'船也變少':'船卻變少'):'船沒什麼變'}。</span>`);
{const w=(x,i)=>x.slice(x.length-364*(i+1),x.length-364*i).reduce((p,q)=>p+q,0);if(D.air.length>=728)H('leadn',`比較的是最近 52 週和再前面 52 週：共機 ${nf(w(D.air,0))} 對 ${nf(w(D.air,1))} 架次。`)}H('lead',`過去一年，共機比前一年${ch(A,'多','少')}，中共船艦${A<=-10&&B>=10?'反而':''}${ch(B,'多','少')}。${A<=-10&&B>=10?'只看飛機，會誤以為海峽平靜了。':''}`);
const o=D.off.v;H('offn',`最近 28 日是每天 ${nf(o,1)} 艘，${o<2.8?'比那段期間少':o<=5?'和那段期間相當':'比那段期間更多'}。`);set('offc',nf(o,1));
const t=(S.ts.v/S.ts.yr-1)*100,l=(S.ls.v/S.ls.yr-1)*100,low=D.alerts.lines.ts.on||t<=-8;
H('tsh',low?'海峽的商船，<br>變少了。':'商船沒有<br>離開海峽。');H('tst',`和去年同期相比，台灣海峽${ch(t,'多','少')}，南邊的呂宋海峽${ch(l,'多','少')}。`+(low?(l>10?'海峽變少、南邊變多，這符合繞道的樣子，要優先查證。':'兩邊沒有同時移動，還看不出是不是繞道。'):l>10?'這不像避險繞道，因為海峽沒有明顯變少。':'沒有看到繞道的跡象。'));
const g=D.gj.red;H('gph',g?`有 ${g} 格，<br>定位受到干擾。`:'定位訊號，<br>目前乾淨。');
const q=D.sar,p=q.pct,x=q.ed/q.eb,df=p-q.base;H('sah',(p>=22.5&&p<27.5?'四分之一的船':p>=27.5&&p<31?'約三成的船':p>=31&&p<36?'三分之一的船':`${nf(p)}% 的船`)+'，<br>沒有回報位置。');
set('sea2',`東部平均每天 ${nf(q.ed,1)} 次，2026 年 5 月以後的平均是 ${nf(q.eb,1)} 次，`+(x>=1.5?'明顯偏多，要留意是否集結。':'沒有看到集結。'));set('sab',Math.abs(df)<4?'目前屬於正常範圍。':df>0?`目前高出 ${nf(df)} 個百分點。`:`目前低了 ${nf(-df)} 個百分點。`);set('sad',`${ymd(q.s)}至 ${md(q.e)}`);
set('gum',+S.gus.d.slice(5,7));const f=S.fi,mo=+f.m.slice(5),sell=f.v<0;set('fil',`外資 ${mo} 月${sell?'賣':'買'}超台股`);set('fnov',nf(Math.abs(f.v)));H('fit',`單位是億元。占成交值的比重，在 ${f.n} 個月裡排第 ${f.rank} 高。${f.now==null?'':`${mo%12+1} 月累計${f.now<0?'賣':'買'}超 ${nf(Math.abs(f.now))} 億元。`}`);
set('hyt',S.hy.p>=70?'信用市場要求的補償偏高。':S.hy.p<=30?'信用市場目前放鬆。':'信用市場大致平穩。');set('pct',S.pcr.p<=30?'賣權布局偏少，市場的保護不厚。':S.pcr.p>=70?'賣權布局偏多，市場已在避險。':'賣權布局接近平常。');
const w=D.pw,gs=w.mix['天然氣'],hh=+w.t.slice(11,13),c=['','一','二','三','四','五','六','七','八','九'][Math.round(gs/10)];H('pwh',`${Math.abs(gs-Math.round(gs/10)*10)<1?'':gs<Math.round(gs/10)*10?'將近':'超過'}${c}成的電，靠天然氣。`);set('pwt',`${md(w.t.slice(0,10))} ${w.t.slice(11,16)}`);set('pws',hh>=18||hh<6?'入夜後太陽能歸零，天然氣占比會比白天高。':hh>=9&&hh<16?'白天有太陽能，天然氣占比會比晚上低。':'');set('prt',w.res>=10?'供電充裕':w.res>=6?'供電吃緊':'供電警戒');
const pv=D.pm.find(z=>z[0].startsWith('封鎖')&&z[0].includes('6 月'));set('pmv',nf(pv[2]/1e4,pv[2]<1e5?1:0));set('pmd',`${ymd(D.pmd)}`);set('nwt',S.news.up?'，比前四週熱':'，比前四週冷');
const F=D.meta.fail;set('stat',`最近一次更新是台北時間 ${D.meta.built}。`+(F.length?`這次沒抓到、沿用舊值的有：${F.join('、')}。`:'所有來源都更新成功。'))}
if($('mb')){const m=D.sar.mon,k=m.findIndex(q=>q[0]=='2026-04');$('mb').innerHTML=m.map((q,i)=>`<i class="${i>=k?'n':''}" style="--h:${q[1]*3}%"></i>`).join('')+`<span style="left:0">2024.11，${nf(m[0][1])}%</span><span style="left:${k/m.length*100}%">換資料商</span><span style="right:0">${nf(m[m.length-1][1])}%</span>`}
// 川習會
$('mt').innerHTML=[['5/14 北京',8.89,3.71,11.5],['9/24 華府',6.82,5.29,7.21],['11/18 深圳',10.86,4.29,9.07],['12/16 邁阿密',6.25,2.29,6.27]].map(r=>`<div><span>${r[0]}</span><span class="bars">${r.slice(1).map((v,i)=>`<span><i class="${i==1?'h':''}" style="width:${v*4.9}%"></i><em>${v.toFixed(1)}</em></span>`).join('')}</span></div>`).join('');
// 高頻表
const T=[['ls','呂宋海峽通行船數','每日，約週更，IMF',0],['ts','台灣海峽通行船數','每日，約週更，IMF',0],['twd','美元兌台幣','每日，FRED',2],['us10','美國 10 年期殖利率，%','每日，FRED',2],['hy','美國高收益債利差，%','每日，FRED，近三年',2],['pcr','台指賣權／買權未平倉，%','每日，期交所',0],['vix','VIX 波動指數','每日，FRED',1],['gps','飛機定位不準占比，%','每日，GPSJam，近 400 天',2],['news','中台新聞，每萬篇','每日，GDELT，近 14 個月',1]];
$('ft').innerHTML=T.map(([k,t,f,d])=>{const s=S[k],L=s.line,a=Math.min(...L),b=Math.max(...L),x=s.p>=95||s.p<=5;
return `<tr><td><b>${t}</b><small>${f}，至 ${s.d.slice(5).replace('-','/')}</small></td><td class="num">${nf(s.v,d)}</td><td class="ln"><svg viewBox="0 0 300 56" preserveAspectRatio="none" aria-hidden="true"><polyline points="${L.map((v,i)=>(i/(L.length-1)*300).toFixed(1)+','+(54-(v-a)/(b-a)*52).toFixed(1)).join(' ')}" fill="none" stroke="${x?'#ff5426':'#d3c9e8'}" stroke-width="2" vector-effect="non-scaling-stroke"/></svg></td><td class="pos ${x?'x':''}"><i style="--p:${s.p}%"></i><span>第 ${nf(s.p)} 百分位，去年同期 ${nf(s.yr,d)}</span></td></tr>`}).join('');
// 發電、賭盤、新聞
{const m=Object.entries(D.pw.mix).sort((x,y)=>y[1]-x[1]),top=m.slice(0,2),rest=m.slice(2).reduce((s,x)=>s+x[1],0);$('mix').innerHTML=[...top,['其他來源',rest]].map(([k,v])=>`<div style="--w:${v};--p:${v}%"><span class="num">${nf(v)}%</span>${k}</div>`).join('');
$('pm').innerHTML=D.pm.map(r=>`<div class="pr"><div><b>${r[0]}</b><span class="num">${nf(r[1],1)}%</span></div><i style="--w:${r[1]*5}%"></i></div>`).join('');
const s=$('ns'),L=D.news,d0=Date.parse(D.newsd+'T00:00:00Z'),dr=()=>{const w=s.clientWidth,h=s.clientHeight,mx=Math.max(...L)*1.16,X=i=>i/(L.length-1)*w,Y=v=>h-22-v/mx*(h-22);let o=`<path d="M0 ${h-22}L${L.map((v,i)=>X(i).toFixed(1)+' '+Y(v).toFixed(1)).join('L')}L${w} ${h-22}Z" fill="#ff5426"/>`;
for(let k=1;k<=13;k+=w<600?3:1){const b=new Date(d0),t=new Date(Date.UTC(b.getUTCFullYear(),b.getUTCMonth()+k,1)),i=(t-d0)/864e5;if(i>=0&&i<L.length&&X(i)<w-24)o+=`<text x="${X(i)}" y="${h-4}" fill="#c98a9b" font-size="13">${t.getUTCMonth()+1} 月</text>`}
[['2025-12-29','軍演',1],['2026-04-12',w<600?'':'在野黨訪中',1],['2026-05-14','川習會',1]].forEach(([t,n])=>{const i=(Date.parse(t+'T00:00:00Z')-d0)/864e5;if(i>=0)o+=`<text x="${Math.max(4,X(i)+8)}" y="${Y(L[i])+6}" fill="#efeaf7" font-size="15" font-weight="700">${n}</text>`});s.setAttribute('viewBox',`0 0 ${w} ${h}`);s.innerHTML=o};const nro=new ResizeObserver(dr);nro.observe(s)}
// Google 搜尋熱度：三列各自以最高點為滿格
{const s=$('gt'),G=D.gt,n=G.m.length,t0=Date.parse(G.d0+'T00:00:00Z'),ix=t=>(Date.parse(t+'T00:00:00Z')-t0)/6048e5,dr=()=>{const w=s.clientWidth,h=s.clientHeight,sm=w<600,X=i=>i/(n-1)*w,rh=(h-26)/3,E=['2022-07-31','2023-04-09','2024-05-19','2024-10-13','2024-12-08','2025-03-30','2025-12-28'];
let o=E.map(t=>`<line x1="${X(ix(t))}" x2="${X(ix(t))}" y1="0" y2="${h-26}" stroke="#3a0a1a" stroke-opacity=".3"/>`).join('');
[['軍演',G.m,'#ff5426','2022-07-31','2022 年 8 月軍演'],['換美金',G.u,'#3a0a1a','2025-05-04','台幣急升'],['避難包',G.b,'#8d7ab8','2025-06-15',sm?'美方提醒':'美方提醒、災難預言']].forEach(([k,L,c,t,e],r)=>{const mx=Math.max(...L),b=rh*(r+1),Y=v=>b-v/mx*(rh-34),p=X(ix(t)),R=p>w*.55;
o+=`<path d="M0 ${b}L${L.map((v,i)=>X(i).toFixed(1)+' '+Y(v).toFixed(1)).join('L')}L${w} ${b}Z" fill="${c}"/><line x1="0" x2="${w}" y1="${b}" y2="${b}" stroke="#3a0a1a"/><text x="${r?0:p+10}" y="${b-rh+(r?32:44)}" font-size="${sm?20:26}" font-weight="900" fill="#3a0a1a" stroke="#efeaf7" stroke-width="5" paint-order="stroke">${k}</text><text x="${R?p-8:p+10}" y="${b-rh+(r?50:66)}" text-anchor="${R?'end':'start'}" font-size="14" fill="#3a0a1a" stroke="#efeaf7" stroke-width="4" paint-order="stroke">${e}</text>`});
for(let y=2022;y<=+G.d1.slice(0,4);y++)o+=`<text x="${X(Math.max(0,ix(y+'-01-01')))}" y="${h-6}" font-size="14" fill="#3a0a1a">${y}</text>`;s.setAttribute('viewBox',`0 0 ${w} ${h}`);s.innerHTML=o};new ResizeObserver(dr).observe(s)}
// 警戒線與首頁共用 update.py 的判定，長條只表示離門檻的距離。
{
const {lines,lit,state,direct,week,jwc,disruption,pending,last}=D.alerts;
set('lit',lit.length);
const status={normal:'平常',watch:'觀察',escalate:'升級'}[state];
set('state',status);
set('home-state',status);
set('reason',direct.length?'直接升級，'+direct.map(k=>({jwc:'戰爭險名單列入台灣',ts:'海峽 7 日平均低於 110 艘'})[k]).join('、'):'');
set('pending',pending?'航班與空域待人工確認':'');
if(jwc){
  $('jwc-source').href=jwc.source;
  set('jwc-source',`戰爭險高風險水域名單，${ymd(jwc.date)}（${jwc.circular}）`);
}
if(disruption){
  $('disrupt-source').href=disruption.source;
  set('disrupt-source',`${ymd(disruption.start)}，${disruption.detail}`);
}
const groups=[
  ['事件線','',['event']],
  ['實體中斷線','',['disrupt','ts','jwc']],
  ['常態壓力線','只看趨勢，不列入升級',['air','ship']],
  ['全球資金壓力線','只看金融緩衝，不列入升級',['twd','hy']]
];
const actions={
  event:['聯絡離島與航運客戶，確認近期船期與交貨安排。','核對航運與航空持股，追蹤航班和航道公告。','查核航班與空域公告，記錄事件起訖日。'],
  disrupt:['盤點受影響客戶的交貨日與還款安排。','重估受影響航線的運量與改道成本。','確認出差人員安全，安排替代交通與異地支援。'],
  ts:['請前二十大進出口客戶回報改道與延誤。','重估出口股的交期與運費假設。','核對保單的戰爭與扣押條款。'],
  jwc:['當日清查涉及台灣港口的貿易融資。','改用封控情境評估所有部位。','啟動營運持續計畫，召集應變小組。'],
  air:['通知離島與航運客戶的經辦，確認聯絡窗口。','不調整部位。過去台股沒有因此下跌。','核對異地備援與人員通報名單。'],
  ship:['更新航運、港口與離岸風電客戶的停工假設。','檢視航運與保險持股的消息風險。','登錄執法事件，重新評估執法階梯。'],
  twd:['對美元負債高的客戶做匯率壓力測試。','檢查外幣避險比率，評估外資賣壓。','確認美元流動性與交易對手額度。'],
  hy:['高槓桿新案改為加嚴審查。','檢視低評等債部位與現金水位。','流動性監控改為每日。']
};
const history=k=>{
  const dates=D.lit[k];
  if(!dates.length)return '還沒亮過。';
  const [y,m]=dates.at(-1).split('-');
  return `亮過 ${dates.length} 次，最近是 ${y} 年 ${+m} 月。`;
};
const notes={
  event:'同日共機至少 30 架次、船艦至少 16 艘。亮到最後達標日後 7 天。'+
    (last?`共 ${lines.event.episodes} 次，最近達標於 ${ymd(last)}。`:'還沒達標過。'),
  disrupt:'台灣航班因軍事活動取消，或台灣周邊空域劃危險區才算，保留區不算。亮到結束日後 7 天。'+(disruption?`最近紀錄至 ${ymd(disruption.end)}。`:'尚無紀錄。'),
  ts:`28 日平均。2025 年 11 月亮過一次，當時有颱風。目前 7 日平均${week==null?'資料不足':' '+nf(week,2)+' 艘'}。`,
  jwc:jwc?`${ymd(jwc.date)} 名單${lines.jwc.on?'列入':'沒有'}台灣。`:'尚無名單。',
  air:'28 日平均。'+history('air'),ship:'28 日平均。'+history('ship'),
  twd:'資料來自 FRED，和台北收盤價略有差異。'+history('twd'),
  hy:'每日。'+history('hy')
};
const unit={air:'架次',ship:'艘',ts:'艘',hy:'%',twd:''};
const meter=k=>{
  const {value,limit,on}=lines[k];
  if(limit==null){
    const label={event:'同日達標',disrupt:'航班或空域受阻',jwc:'列入台灣'}[k];
    return `<div class="flag"><b>${on?'亮燈':'未亮'}</b><span>${label}</span></div>`;
  }
  const width=Math.min(100,(k==='ts'?limit/value:value/limit)*100);
  const v=value.toLocaleString('zh-TW',{minimumFractionDigits:2,maximumFractionDigits:k==='twd'||k==='hy'?5:2});
  return `<div class="gap"><i style="--w:${width}%"></i><span><b class="num">${v}</b>${on?'亮燈':'未亮'}</span><span>${k==='ts'?'低於':'至少'} ${limit} ${unit[k]}</span></div>`;
};
const row=(k,r)=>`<div class="tr" data-on="${lines[k].on}">
  <div><h3>${lines[k].name}${k==='ship'?'<small>執法常態化</small>':''}</h3><small>${notes[k]}</small></div>
  ${meter(k)}<p>${k==='event'||k==='disrupt'?'<b>初擬</b>　':''}${actions[k][r]}</p></div>`;
const render=r=>H('tl',groups.map(([title,note,keys])=>
  `<div class="group"><h3>${title}</h3>${note?`<small>${note}</small>`:''}</div>${keys.map(k=>row(k,r)).join('')}`
).join(''));
render(0);
$$('.seg button').forEach(b=>b.addEventListener('click',()=>{
  $$('.seg button').forEach(x=>x.setAttribute('aria-pressed',x===b));
  render(+b.dataset.r);
}));
}
// 每週上下圖
{const c=$('wk'),W=[];for(let i=5;i+7<=D.air.length;i+=7){let a=0,s=0;for(let j=i;j<i+7;j++){a+=D.air[j];s+=D.ship[j]}W.push([i,a,s])}
let cur=W.length-1;const day=i=>new Date(Date.UTC(2022,10,16+i)),ma=Math.max(...W.map(w=>w[1])),ms=Math.max(...W.map(w=>w[2]));
const draw=()=>{const w=c.clientWidth,h=c.clientHeight,r=Math.min(devicePixelRatio||1,2);c.width=w*r;c.height=h*r;const g=c.getContext('2d');g.scale(r,r);const u=w/W.length,k=(h-34)/(ma+ms),y0=ma*k+17;
W.forEach((q,i)=>{const o=i==cur;g.fillStyle=o?'#1a050d':'#3a0a1a';g.fillRect(i*u,y0-q[1]*k-1,Math.max(u*.62,1),q[1]*k);g.fillStyle=o?'#1a050d':'#ff5426';g.fillRect(i*u,y0+1,Math.max(u*.62,1),q[2]*k)});
g.font='500 '+(w<700?15:20)+'px "Bodoni Moda",serif';g.textBaseline='top';for(let y=2023;y<=+D.d1.slice(0,4);y++){const i=W.findIndex(q=>day(q[0]).getUTCFullYear()==y),x=i*u;if(i<0)continue;g.fillStyle='#3a0a1a';g.fillRect(x,0,1,h);g.fillText(y,x+7,2)}
const q=W[cur],a=day(q[0]),b=day(q[0]+6),f=d=>`${d.getUTCMonth()+1}/${d.getUTCDate()}`;set('w0',`${a.getUTCFullYear()} 年 ${f(a)} 至 ${f(b)}`);set('w1',q[1]);set('w2',q[2])};
const at=e=>{const b=c.getBoundingClientRect();cur=Math.max(0,Math.min(W.length-1,Math.floor((e.clientX-b.left)/b.width*W.length)));draw()};c.addEventListener('pointermove',at);c.addEventListener('pointerdown',at);
const wro=new ResizeObserver(draw);wro.observe(c);if(document.fonts)document.fonts.ready.then(draw)}
// 月份讀數
const LM=M.length-1;$('mo').max=LM;let sel=LM,playing=0;const zones=[['N','北部',121.4,26.35],['C','中部',119.35,24.75],['SW','西南',118.7,22.1],['SE','東南',121.7,20.9],['E','東部',123.35,23.6]];
const month=i=>{sel=i;const m=M[i],[y,k]=m[0].split('-');set('rm',`${y} 年 ${+k} 月`);set('ra',nf(m[1]));set('rs',nf(m[2]));$('mo').value=i;zones.forEach((z,j)=>{if(z.el)z.el.querySelector('b').textContent=m[4+j]+' 天'})};
$('mo').addEventListener('input',e=>{stop();month(+e.target.value)});
const stop=()=>{clearInterval(playing);playing=0;$('pi').setAttribute('d','M5 2l13 8-13 8z');$('play').setAttribute('aria-label','播放五十個月')};
$('play').addEventListener('click',()=>{if(playing)return stop();$('pi').setAttribute('d','M4 2h4v16H4zM12 2h4v16h-4z');$('play').setAttribute('aria-label','暫停');if(sel==LM)month(0);playing=setInterval(()=>{sel<LM?month(sel+1):stop()},260)});
month(LM);
// 立體地圖
const view=$('view'),steps=$$('.step');
const fail=()=>{view.style.backgroundImage='url(fallback.jpg)';$('gl').style.display='none'};
try{ if(!window.THREE)throw 0;
const P=window.MAP,rd=new THREE.WebGLRenderer({canvas:$('gl'),antialias:true,powerPreference:'high-performance'}),sc=new THREE.Scene(),cam=new THREE.PerspectiveCamera(32,1,.1,90);sc.background=new THREE.Color('#1a050d');
const merc=(lo,la)=>{const s=65536,f=l=>(1-Math.asinh(Math.tan(l*Math.PI/180))/Math.PI)/2*s;return[(lo-120.98)/360*s/100,(f(la)-f(23.65))/100]};
const img=u=>new Promise((r,j)=>{const i=new Image();i.onload=()=>r(i);i.onerror=j;i.src=u}),tex=i=>{const t=new THREE.Texture(i);t.anisotropy=Math.min(8,rd.capabilities.getMaxAnisotropy());t.needsUpdate=true;return t};
const land=Uint8Array.from(atob(P.land),c=>c.charCodeAt(0)),isLand=(x,z)=>{const u=Math.floor((x-P.regbox[0])/P.regbox[2]*P.lw),v=Math.floor((z-P.regbox[1])/P.regbox[3]*P.lh);if(u<0||v<0||u>=P.lw||v>=P.lh)return 0;const i=v*P.lw+u;return land[i>>3]>>(7-(i&7))&1};
Promise.all([img(P.reg),img(P.tex),img(P.mask),img(P.h)]).then(([a,b,m,h])=>{
const [rx,rz,rw,rh]=P.regbox,sea=new THREE.Mesh(new THREE.PlaneGeometry(rw,rh),new THREE.MeshBasicMaterial({map:tex(a)}));sea.rotation.x=-Math.PI/2;sea.position.set(rx+rw/2,-.02,rz+rh/2);sc.add(sea);
const cv=document.createElement('canvas');cv.width=P.gw;cv.height=P.gh;const g2=cv.getContext('2d');g2.drawImage(h,0,0);const px=g2.getImageData(0,0,P.gw,P.gh).data;
const [tx,tz,tw,th]=P.twbox,geo=new THREE.PlaneGeometry(tw,th,P.gw-1,P.gh-1),ps=geo.attributes.position;for(let i=0;i<ps.count;i++)ps.setZ(i,(px[i*4]*256+px[i*4+1])/4/56000*6);
const isl=new THREE.Mesh(geo,new THREE.MeshBasicMaterial({map:tex(b),alphaMap:tex(m),alphaTest:.02,alphaToCoverage:true}));isl.rotation.x=-Math.PI/2;isl.position.set(tx+tw/2,.004,tz+th/2);sc.add(isl);
// 圈線：圈距＝該方向進入天數，線寬＝架次
const O=P.outline,N=O.length,C=[0,0];O.forEach(p=>{C[0]+=p[0]/N;C[1]+=p[1]/N});
const nor=O.map((p,i)=>{const a=O[(i+N-1)%N],b=O[(i+1)%N];let x=b[1]-a[1],z=-(b[0]-a[0]),l=Math.hypot(x,z);x/=l;z/=l;if(x*(p[0]-C[0])+z*(p[1]-C[1])<0){x=-x;z=-z}return[x,z]});
const za=[[0,.55],[285,.5],[232,.62],[160,.5],[95,.62]].map(([d,s])=>[d*Math.PI/180,s]),wt=nor.map(q=>{const t=Math.atan2(q[0],-q[1]);return za.map(([c,s])=>{let d=Math.abs(t-c)%(2*Math.PI);if(d>Math.PI)d=2*Math.PI-d;return Math.exp(-d*d/(2*s*s))})});
const off=new Float32Array(N).fill(.1),V=[],R=[],A=[],I=[],mx=Math.max(...M.map(q=>q[1]/q[3]));
M.forEach((q,k)=>{const inc=wt.map(w=>.017+.082*w.reduce((s,v,j)=>s+v*q[4+j]/Math.max(q[3],10),0)),lw=.007+.026*Math.pow(q[1]/Math.max(q[3],10)/mx,1.1),b0=V.length/3;
const sm=inc.map((_,i)=>{let s=0;for(let j=-6;j<=6;j++)s+=inc[(i+j+N)%N];return s/13});
for(let i=0;i<N;i++){off[i]+=sm[i];for(const e of[-1,1]){const d=off[i]+e*lw/2,x=O[i][0]+nor[i][0]*d,z=O[i][1]+nor[i][1]*d;V.push(x,0,z);R.push(k);A.push(isLand(x,z)?.28:1)}const n0=b0+i*2,n1=b0+((i+1)%N)*2;I.push(n0,n0+1,n1,n1,n0+1,n1+1)}});
const rg=new THREE.BufferGeometry();rg.setAttribute('position',new THREE.Float32BufferAttribute(V,3));rg.setAttribute('k',new THREE.Float32BufferAttribute(R,1));rg.setAttribute('al',new THREE.Float32BufferAttribute(A,1));rg.setIndex(I);
const U={s:{value:0},t:{value:0},f:{value:1}};
const ring=new THREE.Mesh(rg,new THREE.ShaderMaterial({uniforms:U,transparent:true,depthWrite:false,side:THREE.DoubleSide,vertexShader:'attribute float k,al;uniform float s,t;varying float vk,va;void main(){vk=k;va=al;vec3 p=position;p.y=.012+.02*sin(length(p.xz)*2.6-t*1.1)+.05*smoothstep(1.2,0.,abs(k-s));gl_Position=projectionMatrix*modelViewMatrix*vec4(p,1.);}',fragmentShader:'uniform float s,f;varying float vk,va;void main(){float on=1.-smoothstep(s,s+.9,vk);if(on<.01)discard;float y=smoothstep(36.,38.,vk);vec3 c=mix(vec3(.60,.33,.42),vec3(1.,.33,.15),y);float h=1.-smoothstep(.3,1.,abs(vk-s));c=mix(c,vec3(1.,.95,.92),h);gl_FragColor=vec4(c,on*va*f*mix(mix(.5,.9,y),1.,h));}'}));sc.add(ring);
// 商船流
const dot=TexGlow(THREE,[[0,1],[.76,1],[.88,0],[1,0]],32);
const lane=(pts,n,hot)=>{const cu=new THREE.CatmullRomCurve3(pts.map(p=>{const[x,z]=merc(...p);return new THREE.Vector3(x,.05,z)})),g=new THREE.BufferGeometry(),q=new Float32Array(n*3),c=[],o=[];for(let i=0;i<n;i++){o.push([(i*.61803)%1,(Math.sin(i*91.7)*.5)*.42,i%2?1:-1,.7+.6*((i*.377)%1)]);const w=i<n-hot;c.push(...(w?[.86,.82,.95]:[1,.36,.16]))}g.setAttribute('position',new THREE.BufferAttribute(q,3));g.setAttribute('color',new THREE.Float32BufferAttribute(c,3));
const pt=new THREE.Points(g,new THREE.PointsMaterial({size:.19,map:dot,vertexColors:true,transparent:true,opacity:0,depthWrite:false}));pt.frustumCulled=false;sc.add(pt);return{pt,run(t){o.forEach((e,i)=>{let u=(e[0]+e[2]*t*.012*e[3])%1;if(u<0)u+=1;const p=cu.getPoint(u),d=cu.getTangent(u),v=e[1]+e[2]*.12;q[i*3]=p.x-d.z*v;q[i*3+1]=.05;q[i*3+2]=p.z+d.x*v});g.attributes.position.needsUpdate=true}}};
const L1=lane([[117.2,21.9],[118.6,23.1],[119.7,24.5],[120.8,25.75],[122.2,27]],Math.round(S.ts.v),0),L2=lane([[117.4,20.3],[119.6,20.95],[121.4,21.25],[123,21.2],[125.4,21.6]],Math.round(S.ls.v),Math.max(0,Math.round(S.ls.v-S.ls.yr)));
// GPS 六角格
const hp=[],hc=[];D.hex.forEach(x=>{const n=(x.length-1)/2,P2=[];for(let i=0;i<n;i++)P2.push(merc(x[1+i*2],x[2+i*2]));const cx=P2.reduce((s,p)=>s+p[0],0)/n,cz=P2.reduce((s,p)=>s+p[1],0)/n,red=x[0]>10,c=red?[1,.33,.15]:x[0]>2?[.95,.72,.6]:[.62,.55,.78];for(let i=0;i<n;i++){const a=P2[i],b=P2[(i+1)%n],k=.86;[[cx,cz],a,b].forEach(p=>{hp.push(cx+(p[0]-cx)*k,.03,cz+(p[1]-cz)*k);hc.push(...c)})}});
const hg=new THREE.BufferGeometry();hg.setAttribute('position',new THREE.Float32BufferAttribute(hp,3));hg.setAttribute('color',new THREE.Float32BufferAttribute(hc,3));const hx=new THREE.Mesh(hg,new THREE.MeshBasicMaterial({vertexColors:true,transparent:true,opacity:0,depthWrite:false,side:THREE.DoubleSide}));sc.add(hx);
// 衛星雷達偵測
const sar=(L,col,y)=>{const p=[];L.forEach(([lo,la,n])=>{const[x,z]=merc(lo,la),r=.022+.017*Math.sqrt(n);for(let i=0;i<8;i++){const a=i*Math.PI/4,b=a+Math.PI/4;p.push(x,y,z,x+Math.cos(a)*r,y,z+Math.sin(a)*r,x+Math.cos(b)*r,y,z+Math.sin(b)*r)}});const g=new THREE.BufferGeometry();g.setAttribute('position',new THREE.Float32BufferAttribute(p,3));const m=new THREE.Mesh(g,new THREE.MeshBasicMaterial({color:col,transparent:true,opacity:0,depthWrite:false,side:THREE.DoubleSide}));sc.add(m);return m},s1=sar(D.sar.ais,'#a99cc9',.035),s2=sar(D.sar.dark,'#ff5426',.045);
// 標籤
const mk=(h,lo,la,st)=>{const e=document.createElement('div');e.className='lab';e.innerHTML=h;view.append(e);const[x,z]=merc(lo,la);return{el:e,p:new THREE.Vector3(x,.05,z),st}},labs=zones.map(z=>{const l=mk(`<b></b>${z[1]}空域`,z[2],z[3],1);z.el=l.el;return l});
labs.push(mk('台灣海峽',119.1,24.2,3),mk('呂宋海峽',121.7,20.75,3),mk('太平洋',123.6,23.4,2),mk('馬祖',120.35,26.45,5),mk('平潭',119.25,25.75,5),mk('台灣東部外海',122.9,23.6,5));month(sel);
// 鏡頭
const KF=[{p:[-3.4,9.6,10.6],t:[0,0,.1],o:[.235,.0],po:[0,.185],f:1},{p:[0,19.5,6.5],t:[-.2,0,.25],o:[.2,0],po:[0,.2],f:1},{p:[9.2,3.9,5.8],t:[.5,.1,.25],o:[.12,.05],po:[0,.24],f:.9},{p:[-1.2,14.6,10.8],t:[-.1,0,1.0],o:[.235,0],po:[0,.2],f:.22},{p:[4.2,14.2,9.6],t:[.1,0,.5],o:[.21,0],po:[0,.2],f:.1},{p:[-1.6,16,9],t:[-.35,0,-.1],o:[.2,0],po:[0,.275],f:.06}];
let W=1,H=1,prog=0,shown=0,mxp=0,myp=0,vis=true,t0=performance.now();const pos=new THREE.Vector3(),tar=new THREE.Vector3(),v=new THREE.Vector3(),cur={o:[0,0],f:1};
const size=()=>{W=view.clientWidth;H=view.clientHeight;rd.setPixelRatio(Math.min(devicePixelRatio||1,W<800?1.75:2));rd.setSize(W,H,false);cam.aspect=W/H};
const mro=new ResizeObserver(size);mro.observe(view);size();
addEventListener('pointermove',e=>{if(e.pointerType=='mouse'){mxp=e.clientX/innerWidth-.5;myp=e.clientY/innerHeight-.5}});
const where=()=>{const mid=innerHeight/2,c=steps.map(s=>{const b=s.getBoundingClientRect();return b.top+b.height/2});if(mid<=c[0])return 0;for(let i=0;i<c.length-1;i++)if(mid<c[i+1])return i+(mid-c[i])/(c[i+1]-c[i]);return c.length-1};
const io=new IntersectionObserver(e=>vis=e[0].isIntersecting);io.observe(view);prog=where();
const mix=(a,b,u)=>a+(b-a)*u;let last=t0;
const frame=now=>{requestAnimationFrame(frame);if(!vis)return;const dt=Math.min(.05,(now-last)/1000);last=now;const goal=where();prog=calm?goal:mix(prog,goal,1-Math.exp(-dt*6));
const i=Math.min(4,Math.floor(prog)),r=prog-i,u=r*r*(3-2*r),a=KF[i],b=KF[i+1],tall=W/H<.95,far=tall?Math.max(W/H>.6?1.26:1.02,.74/(W/H)*1.06):Math.max(1,1.45/(W/H));
pos.set(...a.p).lerp(v.set(...b.p),u).multiplyScalar(far);tar.set(...a.t).lerp(v.set(...b.t),u);const sw=calm?0:Math.sin(now/9000)*.35;cam.position.set(pos.x+mxp*1.6+sw,pos.y-myp*.8,pos.z);cam.lookAt(tar);
const oa=tall?a.po:a.o,ob=tall?b.po:b.o;cam.setViewOffset(W,H,-mix(oa[0],ob[0],u)*W,mix(oa[1],ob[1],u)*H,W,H);
const secs=calm?0:(now-t0)/1000,grow=calm?1:Math.min(1,secs/3.2),want=(1-Math.pow(1-grow,3))*(prog>.45?sel:LM);shown=grow<1?want:mix(shown,want,calm?1:1-Math.exp(-dt*9));U.s.value=prog>.45&&prog<1.6?shown:Math.max(shown,0)+(grow<1?0:(prog<=.45||prog>=1.6?.99:0));U.t.value=secs;U.f.value=mix(a.f,b.f,u);
const lo=Math.max(0,Math.min(1,(prog-2.35)/.5,(3.6-prog)/.4)),ho=Math.max(0,Math.min(1,(prog-3.35)/.5,(4.6-prog)/.4)),so=Math.max(0,Math.min(1,(prog-4.35)/.5));s1.visible=s2.visible=so>0;s1.material.opacity=so*.5;s2.material.opacity=so*.92;hx.material.opacity=ho*.34;hx.visible=ho>0;L1.pt.material.opacity=L2.pt.material.opacity=lo;if(lo>0){L1.run(secs);L2.run(secs)}
cam.updateMatrixWorld();labs.forEach(l=>{const on=Math.abs(prog-l.st)<.38;l.el.classList.toggle('on',on);if(on){v.copy(l.p).project(cam);const x=Math.max(8,Math.min(W-l.el.offsetWidth-8,(v.x+1)/2*W-l.el.offsetWidth/2));l.el.style.transform=`translate(${x}px,${Math.max(W<760?60:0,(1-v.y)/2*H-l.el.offsetHeight/2)}px)`}});
rd.render(sc,cam);window.__ready=grow>=1};
requestAnimationFrame(frame)}).catch(fail);
}catch(e){fail()}
}
MTabs(document.querySelector('.top nav'),document.querySelector('.stage'),{k:'26,5,13',max:760});
