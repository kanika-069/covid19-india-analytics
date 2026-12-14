"""07_build_web_dashboard.py - build the public interactive dashboard docs/index.html (GitHub Pages).

The page is self-contained: data is embedded as JSON and Chart.js is bundled next to it (docs/chart.umd.js),
so it needs no server and no outside website.
"""
import json
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
C, R, DOCS = ROOT / "data" / "clean", ROOT / "reports", ROOT / "docs"


def build_data():
    f = pd.read_csv(C / "fact_covid_daily.csv")
    s = pd.read_csv(C / "dim_state.csv")
    d = pd.read_csv(C / "dim_date.csv")
    v = pd.read_csv(C / "fact_vaccination.csv")
    st = pd.read_csv(R / "oracle_state_week_status.csv") if (R / "oracle_state_week_status.csv").exists() else pd.read_csv(R / "state_week_status.csv")
    k = json.loads((R / "kpis.json").read_text())
    states = s[s.state_code != "UN"].sort_values("state_name")
    codes = states.state_code.tolist()
    dates = d.sort_values("date_key").date_key.astype(str).tolist()
    pc = f.pivot(index="date_key", columns="state_code", values="new_confirmed").sort_index()
    pdth = f.pivot(index="date_key", columns="state_code", values="new_deceased").sort_index()
    un_c = pc["UN"].astype(int).tolist(); un_d = pdth["UN"].astype(int).tolist()
    vacc_dates = sorted(v.date_key.unique())
    v1 = v.pivot(index="date_key", columns="state_code", values="first_dose_cum").reindex(columns=codes).fillna(0)
    v2 = v.pivot(index="date_key", columns="state_code", values="second_dose_cum").reindex(columns=codes).fillna(0)
    weeks = sorted(st.week_start_key.unique())
    risk_code = {"LOW": 0, "MODERATE": 1, "HIGH": 2, "NO_TEST_DATA": 3}
    stp = st.set_index(["state_code", "week_start_key"])
    W = {}
    for c in codes:
        rows = stp.loc[c].reindex(weeks)
        W[c] = {"c": rows.weekly_cases.astype(int).tolist(),
                "t": [None if pd.isna(x) else int(x) for x in rows.weekly_tests],
                "r": [risk_code[x] for x in rows.risk_level],
                "s": [1 if x == "Y" else 0 for x in rows.surge_flag]}
    return {
        "dates": dates, "waveSplit": k["wave2_start"].replace("-", ""),
        "states": [{"c": r.state_code, "n": r.state_name, "g": r.region, "t": r.state_type, "p": int(r.population)} for r in states.itertuples()],
        "nationalPop": k["national_population_2021"],
        "cases": {c: pc[c].astype(int).tolist() for c in codes}, "deaths": {c: pdth[c].astype(int).tolist() for c in codes},
        "unCases": un_c, "unDeaths": un_d,
        "vaccDates": [str(x) for x in vacc_dates],
        "v1": {c: v1[c].astype(int).tolist() for c in codes}, "v2": {c: v2[c].astype(int).tolist() for c in codes},
        "weeks": [str(x) for x in weeks], "W": W,
    }


HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>COVID-19 India Dashboard - Kanika Singh</title>
<script src="chart.umd.js"></script>
<style>
:root{color-scheme:light;--bg:#f4f6f9;--surface:#fff;--border:#e3e7ee;--text:#191919;--muted:#666;--grid:#eceff3;
--cases:#257de0;--deaths:#f47230;--bar:#257de0;--faded:#c9d3e0;--v1:#257de0;--v2:#1b64be;
--low:#0aac23;--mod:#fbb315;--high:#dc3c3d;--none:#e3e7ee;--chip:#eef3fb;--chipOn:#1b64be;--band1:#eef3fb;--band2:#fdf0e8}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#111214;--surface:#191919;--border:#2c2f34;--text:#efefef;--muted:#9c9c9c;--grid:#2a2d31;
--cases:#338ced;--deaths:#e76624;--bar:#338ced;--faded:#3a4352;--v1:#338ced;--v2:#84b9f3;--none:#2c2f34;--chip:#22262c;--chipOn:#338ced;--band1:#18202b;--band2:#2a1f19}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:14px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif}
header,main,footer{max-width:1280px;margin:0 auto;padding-left:24px;padding-right:24px}
header{padding-top:20px;padding-bottom:6px}
h1{font-size:22px;margin:0 0 2px}
.sub{color:var(--muted);font-size:13px}.sub a{color:var(--cases)}
.filters{display:flex;flex-wrap:wrap;gap:6px;align-items:center;background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:10px 12px;margin:10px 0 14px}
.lbl{font-weight:600;margin:0 4px 0 6px}
.chip{border:1px solid var(--border);background:var(--chip);color:var(--text);border-radius:999px;padding:4px 11px;font-size:13px;cursor:pointer}
.chip.on{background:var(--chipOn);border-color:var(--chipOn);color:#fff}
.chip:focus-visible,select:focus-visible{outline:2px solid var(--cases);outline-offset:2px}
select{background:var(--chip);color:var(--text);border:1px solid var(--border);border-radius:8px;padding:4px 8px;font-size:13px}
.spacer{flex:1}#selTag{font-size:13px;color:var(--muted)}#selTag b{color:var(--text)}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:14px}
.kpi{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:12px 14px}
.kpi .k{color:var(--muted);font-size:12.5px}.kpi .v{font-size:23px;font-weight:650;margin-top:2px;font-variant-numeric:tabular-nums}.kpi .h{color:var(--muted);font-size:11.5px}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:12px}
.card{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:12px 14px;min-width:0}
.card h2{font-size:15px;margin:0}.note{color:var(--muted);font-size:12px;margin:2px 0 8px}
.cw{position:relative;height:320px}.cw.tall{height:460px}
#heat{width:100%;display:block;cursor:pointer}
.legend{display:flex;gap:14px;font-size:12px;color:var(--muted);margin:4px 0 6px;flex-wrap:wrap}.legend span{display:inline-flex;align-items:center;gap:5px}
.sw{width:11px;height:11px;border-radius:2px;display:inline-block}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
th,td{padding:5px 8px;border-bottom:1px solid var(--border);text-align:right;font-size:13px}th:first-child,td:first-child{text-align:left}
th{color:var(--muted);font-weight:600;font-size:12px}td{white-space:nowrap}
.st{font-weight:600;font-size:12px;display:inline-flex;gap:5px;align-items:center}
#tip{position:fixed;pointer-events:none;background:var(--surface);border:1px solid var(--border);border-radius:8px;padding:6px 9px;font-size:12px;box-shadow:0 4px 14px rgba(0,0,0,.15);display:none;z-index:5}
footer{color:var(--muted);font-size:12px;padding-bottom:28px}
@media (max-width:900px){.kpis{grid-template-columns:repeat(2,1fr)}.grid2{grid-template-columns:1fr}}
</style>
</head>
<body>
<header>
<h1>COVID-19 India: Pandemic Analytics and Alert Dashboard</h1>
<div class="sub">Kanika Singh &middot; Roll No. 2500320100606 &middot; CSE 21 &middot; ABES Engineering College &middot; Project 15 (Healthcare) &middot;
<a href="https://github.com/himanshusingh412/covid19-india-analytics">GitHub repository</a></div>
</header>
<main>
<div class="filters" role="group" aria-label="Filters">
<span class="lbl">Period</span>
<button class="chip" data-p="all">All (30 Jan 2020 &ndash; 12 Aug 2021)</button>
<button class="chip" data-p="w1">Wave 1</button>
<button class="chip" data-p="w2">Wave 2</button>
<span class="lbl">Region</span>
<select id="region" aria-label="Region"><option value="">All regions</option></select>
<span class="spacer"></span><span id="selTag"></span>
<button class="chip" id="reset">Reset</button>
</div>
<section class="kpis" id="kpis"></section>
<div class="grid2">
<div class="card"><h2>Daily new cases (7-day average)</h2><div class="note" id="trendNote">All of India.</div><div class="cw"><canvas id="cCases"></canvas></div></div>
<div class="card"><h2>Daily deaths (7-day average)</h2><div class="note">Same selection. Spikes after the peak include backlog deaths added later by states.</div><div class="cw"><canvas id="cDeaths"></canvas></div></div>
</div>
<div class="grid2">
<div class="card"><h2>Cases per million people</h2><div class="note">Selected period. Click a state to filter the whole page; click it again to clear.</div><div class="cw tall"><canvas id="cStates"></canvas></div></div>
<div class="card"><h2>Weekly test-positivity risk (PL/SQL alerts)</h2>
<div class="legend"><span><i class="sw" style="background:var(--low)"></i>Low &le; 5%</span><span><i class="sw" style="background:var(--mod)"></i>Moderate 5&ndash;10%</span><span><i class="sw" style="background:var(--high)"></i>High &gt; 10%</span><span><i class="sw" style="background:var(--none)"></i>No test data</span><span><i class="sw" style="background:#555;border-radius:50%;width:6px;height:6px"></i>surge week</span></div>
<canvas id="heat" height="460" aria-label="Weekly risk heatmap"></canvas></div>
</div>
<div class="grid2">
<div class="card"><h2>Vaccination progress</h2><div class="note" id="vNote">People with at least one dose and with two doses.</div><div class="cw"><canvas id="cVacc"></canvas></div></div>
<div class="card"><h2>Highest-risk weeks in the selection</h2><div class="note">From the PL/SQL weekly status table: top 12 by positivity among weeks with at least 1,000 cases.</div><div style="overflow:auto;max-height:320px"><table id="tAlerts"></table></div></div>
</div>
</main>
<footer>Data: covid19india.org archive (state-wise cases, recoveries, deaths, tests; CoWIN vaccination; 2021 population projections) and WHO data via
Our World in Data. Reported counts understate true infections and deaths. Built from the cleaned, Oracle-reconciled tables of this project:
with no filters, 32,076,986 cases, 429,702 deaths, 441 HIGH state-weeks.</footer>
<div id="tip"></div>
<script>
const D = __DATA__;
const css=n=>getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const fmt=n=>Math.round(n).toLocaleString('en-US');
const fmt1=n=>n.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
const short=n=>Math.abs(n)>=1e7?(n/1e7).toFixed(2)+' cr':Math.abs(n)>=1e5?(n/1e5).toFixed(2)+' L':fmt(n);
const mon=k=>{const s=String(k);return new Date(+s.slice(0,4),+s.slice(4,6)-1,1).toLocaleDateString('en-GB',{month:'short',year:'numeric'})};
const label=k=>{const s=String(k);return new Date(+s.slice(0,4),+s.slice(4,6)-1,+s.slice(6,8)).toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric'})};
const N=D.dates.length, wsI=D.dates.indexOf(D.waveSplit);
let period='all', region='', sel=null;
const SN=Object.fromEntries(D.states.map(s=>[s.c,s]));
const regions=[...new Set(D.states.map(s=>s.g))].sort();
const rs=document.getElementById('region'); regions.forEach(r=>{const o=document.createElement('option');o.value=r;o.textContent=r;rs.appendChild(o)});
rs.onchange=()=>{region=rs.value; if(sel&&SN[sel].g!==region&&region) sel=null; render()};
document.querySelectorAll('[data-p]').forEach(b=>b.onclick=()=>{period=b.dataset.p;render()});
document.getElementById('reset').onclick=()=>{period='all';region='';rs.value='';sel=null;render()};
function range(){ if(period==='w1') return [D.dates.indexOf('20200301'),wsI-1]; if(period==='w2') return [wsI,N-1]; return [0,N-1]; }
function codes(){ if(sel) return [sel]; return D.states.filter(s=>!region||s.g===region).map(s=>s.c); }
const includeUN=()=>!sel&&!region;
function series(key,cs){ const out=new Array(N).fill(0); cs.forEach(c=>D[key][c].forEach((v,i)=>out[i]+=v));
  if(includeUN()){const u=key==='cases'?D.unCases:D.unDeaths; u.forEach((v,i)=>out[i]+=v)} return out; }
function avg7(a){return a.map((_,i)=>i<6?null:+(a.slice(i-6,i+1).reduce((x,y)=>x+y,0)/7).toFixed(1))}
Chart.defaults.font.family=getComputedStyle(document.body).fontFamily;
let cCases,cDeaths,cStates,cVacc;
const bands={id:'bands',beforeDraw(c){const {ctx,chartArea:a,scales:{x}}=c; if(!a)return; const i1=D.dates.indexOf('20200301');
  ctx.save(); ctx.fillStyle=css('--band1'); ctx.fillRect(x.getPixelForValue(i1),a.top,x.getPixelForValue(wsI)-x.getPixelForValue(i1),a.height);
  ctx.fillStyle=css('--band2'); ctx.fillRect(x.getPixelForValue(wsI),a.top,a.right-x.getPixelForValue(wsI),a.height);
  ctx.fillStyle=css('--muted'); ctx.font='11px sans-serif'; ctx.fillText('Wave 1',x.getPixelForValue(i1)+4,a.top+12); ctx.fillText('Wave 2',x.getPixelForValue(wsI)+4,a.top+12); ctx.restore();}};
function lineChart(id,color,name){
  return new Chart(document.getElementById(id),{type:'line',plugins:[bands],data:{labels:D.dates.map(label),datasets:[{label:name,data:[],borderColor:color,backgroundColor:color,borderWidth:2,pointRadius:0,pointHoverRadius:4,tension:.2}]},
   options:{maintainAspectRatio:false,animation:false,interaction:{mode:'index',intersect:false},plugins:{legend:{display:false},tooltip:{callbacks:{label:c=>' '+name+': '+fmt(c.raw)+' a day'}}},
   scales:{x:{ticks:{autoSkip:false,maxRotation:0,callback:function(v){const s=D.dates[v];return s&&s.slice(6)==='01'&&['01','04','07','10'].includes(s.slice(4,6))?mon(s):null}},grid:{display:false}},
   y:{beginAtZero:true,ticks:{callback:v=>v>=1e5?(v/1e5).toFixed(1).replace('.0','')+' L':fmt(v)},grid:{color:css('--grid')}}}}});
}
function build(){
  Chart.defaults.color=css('--muted'); Chart.defaults.borderColor=css('--grid');
  cCases=lineChart('cCases',css('--cases'),'Cases'); cDeaths=lineChart('cDeaths',css('--deaths'),'Deaths');
  cStates=new Chart(document.getElementById('cStates'),{type:'bar',data:{labels:[],datasets:[{data:[],backgroundColor:[],borderRadius:3,barPercentage:.8}]},
   options:{indexAxis:'y',maintainAspectRatio:false,animation:false,plugins:{legend:{display:false},tooltip:{callbacks:{label:c=>' '+fmt(c.raw)+' cases per million'}}},
   scales:{x:{ticks:{callback:v=>fmt(v)},grid:{color:css('--grid')}},y:{grid:{display:false},ticks:{color:css('--text'),autoSkip:false,font:{size:10.5}}}},
   onClick:(e,els)=>{if(!els.length)return;const n=cStates.data.labels[els[0].index];const c=D.states.find(s=>s.n===n).c;sel=sel===c?null:c;render()},
   onHover:(e,els)=>{e.native.target.style.cursor=els.length?'pointer':'default'}}});
  cVacc=new Chart(document.getElementById('cVacc'),{type:'line',data:{labels:D.vaccDates.map(label),datasets:[
   {label:'At least one dose',data:[],borderColor:css('--v1'),backgroundColor:css('--v1'),borderWidth:2,pointRadius:0,tension:.2},
   {label:'Two doses',data:[],borderColor:css('--v2'),backgroundColor:css('--v2'),borderWidth:2,borderDash:[5,4],pointRadius:0,tension:.2}]},
   options:{maintainAspectRatio:false,animation:false,interaction:{mode:'index',intersect:false},plugins:{legend:{position:'bottom',labels:{usePointStyle:true,boxWidth:8}},
   tooltip:{callbacks:{label:c=>' '+c.dataset.label+': '+c.raw.toFixed(2)+'% of people'}}},
   scales:{x:{ticks:{maxTicksLimit:7,maxRotation:0},grid:{display:false}},y:{beginAtZero:true,ticks:{callback:v=>v+'%'},grid:{color:css('--grid')}}}}});
}
function heat(cs){
  const cv=document.getElementById('heat'), dpr=window.devicePixelRatio||1, W=cv.clientWidth, rows=cs.length;
  const lw=Math.min(150,W*0.3), rh=Math.max(9,Math.min(16,Math.floor(430/Math.max(rows,1)))), H=rows*rh+26;
  cv.width=W*dpr; cv.height=H*dpr; cv.style.height=H+'px'; const ctx=cv.getContext('2d'); ctx.scale(dpr,dpr); ctx.clearRect(0,0,W,H);
  const nw=D.weeks.length, cw=(W-lw-4)/nw, col=[css('--low'),css('--mod'),css('--high'),css('--none')];
  const [a,b]=range(), wa=D.dates[a], wb=D.dates[b];
  ctx.font='10.5px sans-serif'; ctx.textBaseline='middle';
  cs.forEach((c,r)=>{ctx.fillStyle=css('--text'); ctx.fillText(SN[c].n.length>22?SN[c].n.slice(0,21)+'…':SN[c].n,0,r*rh+rh/2);
    D.W[c].r.forEach((v,i)=>{const inP=D.weeks[i]>=wa&&D.weeks[i]<=wb; ctx.globalAlpha=inP?1:.25; ctx.fillStyle=col[v]; ctx.fillRect(lw+i*cw,r*rh+1,Math.max(cw-.6,1),rh-2);
      if(D.W[c].s[i]&&inP&&cw>3){ctx.fillStyle='rgba(0,0,0,.55)';ctx.beginPath();ctx.arc(lw+i*cw+cw/2,r*rh+rh/2,Math.min(1.8,cw/3),0,7);ctx.fill()}}); ctx.globalAlpha=1;});
  ctx.fillStyle=css('--muted'); D.weeks.forEach((w,i)=>{if(w.slice(6)<='07'&&['01','04','07','10'].includes(w.slice(4,6))&&lw+i*cw+52<W) ctx.fillText(mon(w),lw+i*cw,rows*rh+12)});
  cv.onmousemove=e=>{const rct=cv.getBoundingClientRect(),x=e.clientX-rct.left,y=e.clientY-rct.top,i=Math.floor((x-lw)/cw),r=Math.floor(y/rh),tip=document.getElementById('tip');
    if(i<0||i>=nw||r<0||r>=rows){tip.style.display='none';return} const c=cs[r],Wc=D.W[c],t=Wc.t[i];
    tip.innerHTML=`<b>${SN[c].n}</b><br>Week of ${label(D.weeks[i])}<br>${fmt(Wc.c[i])} cases, ${t==null?'no test data':fmt(t)+' tests'}<br>`+
     (t>0?`Positivity ${(Math.max(Wc.c[i],0)/t*100).toFixed(2)}% &middot; `:'')+['LOW','MODERATE','HIGH','NO TEST DATA'][Wc.r[i]]+(Wc.s[i]?' &middot; SURGE':'');
    tip.style.display='block'; tip.style.left=(e.clientX+12)+'px'; tip.style.top=(e.clientY+12)+'px'};
  cv.onmouseleave=()=>document.getElementById('tip').style.display='none';
  cv.onclick=e=>{const rct=cv.getBoundingClientRect(),r=Math.floor((e.clientY-rct.top)/rh); if(r>=0&&r<rows){const c=cs[r]; sel=sel===c?null:c; render()}};
}
function render(){
  document.querySelectorAll('[data-p]').forEach(b=>b.classList.toggle('on',b.dataset.p===period));
  const [a,b]=range(), cs=codes(), all=D.states.filter(s=>!region||s.g===region).map(s=>s.c);
  const pop=cs.reduce((x,c)=>x+SN[c].p,0);
  document.getElementById('selTag').innerHTML=sel?`State: <b>${SN[sel].n}</b>`:region?`Region: <b>${region}</b>`:'';
  const C=series('cases',cs), Dt=series('deaths',cs);
  const cases=C.slice(a,b+1).reduce((x,y)=>x+y,0), deaths=Dt.slice(a,b+1).reduce((x,y)=>x+y,0);
  const cum=C.slice(0,b+1).reduce((x,y)=>x+y,0);
  const wa=D.dates[a], wb=D.dates[b]; let wc=0,wt=0,hi=0,sg=0;
  cs.forEach(c=>D.weeks.forEach((w,i)=>{if(w<wa||w>wb)return; const W=D.W[c]; if(W.t[i]>0){wc+=Math.max(W.c[i],0);wt+=W.t[i]} if(W.r[i]===2)hi++; if(W.s[i])sg++}));
  const vi=D.vaccDates.filter(x=>x<=wb).length-1;
  const v1=vi<0?0:cs.reduce((x,c)=>x+D.v1[c][vi],0), v2=vi<0?0:cs.reduce((x,c)=>x+D.v2[c][vi],0);
  const pk=avg7(C).slice(a,b+1); let pi=0; pk.forEach((v,i)=>{if((v||0)>(pk[pi]||0))pi=i});
  const K=[['Cases in period',fmt(cases),label(wa)+' to '+label(wb)],['Deaths in period',fmt(deaths),'Case fatality '+(cases>0?fmt1(deaths/cases*100):'0.00')+'%'],
   ['Cases per million',fmt(cases/pop*1e6),'Population '+short(pop)],['Peak 7-day average',fmt(pk[pi]||0)+' a day',label(D.dates[a+pi])],
   ['Test positivity',wt?fmt1(wc/wt*100)+'%':'—','Complete weeks with test data'],['HIGH-risk state-weeks',fmt(hi),'Positivity above 10%'],
   ['Surge weeks',fmt(sg),'Cases ≥ 1.5× previous week'],['At least one dose',vi<0?'not started':fmt1(v1/pop*100)+'%',vi<0?'Vaccination began 16 Jan 2021':'By '+label(D.vaccDates[vi])+' ('+fmt1(v2/pop*100)+'% two doses)']];
  document.getElementById('kpis').innerHTML=K.map(k=>`<div class="kpi"><div class="k">${k[0]}</div><div class="v">${k[1]}</div><div class="h">${k[2]}</div></div>`).join('');
  const nm=sel?SN[sel].n:region?region+' region':'All of India';
  document.getElementById('trendNote').textContent=nm+'. Shaded: wave 1 (blue) and wave 2 (orange).';
  cCases.data.datasets[0].data=avg7(C); cDeaths.data.datasets[0].data=avg7(Dt);
  [cCases,cDeaths].forEach(ch=>{ch.options.scales.x.min=a; ch.options.scales.x.max=b; ch.update()});
  const rows=all.map(c=>{const s=D.cases[c].slice(a,b+1).reduce((x,y)=>x+y,0);return [SN[c].n,s/SN[c].p*1e6,c]}).sort((x,y)=>y[1]-x[1]);
  cStates.data.labels=rows.map(r=>r[0]); cStates.data.datasets[0].data=rows.map(r=>Math.round(r[1]));
  cStates.data.datasets[0].backgroundColor=rows.map(r=>!sel||r[2]===sel?css('--bar'):css('--faded')); cStates.update();
  cVacc.data.datasets[0].data=D.vaccDates.map((_,i)=>cs.reduce((x,c)=>x+D.v1[c][i],0)/pop*100);
  cVacc.data.datasets[1].data=D.vaccDates.map((_,i)=>cs.reduce((x,c)=>x+D.v2[c][i],0)/pop*100); cVacc.update();
  document.getElementById('vNote').textContent='Share of '+nm+(nm==='All of India'?'':'')+' population with at least one dose and with two doses (16 Jan to 11 Aug 2021).';
  heat(sel?[sel]:all.slice().sort((x,y)=>D.W[y].r.filter(v=>v===2).length-D.W[x].r.filter(v=>v===2).length));
  const al=[]; cs.forEach(c=>D.weeks.forEach((w,i)=>{if(w<wa||w>wb)return; const W=D.W[c]; if(W.t[i]>0&&W.r[i]>=1&&W.c[i]>=1000) al.push([c,w,W.c[i],W.t[i],Math.max(W.c[i],0)/W.t[i]*100,W.r[i],W.s[i]])}));
  al.sort((x,y)=>y[4]-x[4]);
  document.getElementById('tAlerts').innerHTML='<tr><th>State</th><th>Week of</th><th>Cases</th><th>Tests</th><th>Positivity</th><th>Level</th></tr>'+
   (al.length?al.slice(0,12).map(r=>`<tr><td>${SN[r[0]].n}</td><td>${label(r[1])}</td><td>${fmt(r[2])}</td><td>${fmt(r[3])}</td><td>${fmt1(r[4])}%</td><td><span class="st"><span style="color:${r[5]===2?'var(--high)':'var(--mod)'}">${r[5]===2?'▲':'●'}</span>${r[5]===2?'HIGH':'MODERATE'}${r[6]?' + SURGE':''}</span></td></tr>`).join(''):'<tr><td colspan="6">No MODERATE or HIGH weeks in this selection.</td></tr>');
}
build(); render();
window.addEventListener('resize',()=>render());
matchMedia('(prefers-color-scheme: dark)').addEventListener('change',()=>{[cCases,cDeaths,cStates,cVacc].forEach(c=>c.destroy());build();render()});
</script>
</body>
</html>"""


def main():
    DOCS.mkdir(exist_ok=True)
    data = json.dumps(build_data(), separators=(",", ":"))
    (DOCS / "index.html").write_text(HTML.replace("__DATA__", data))
    (DOCS / ".nojekyll").write_text("")
    print(f"Wrote docs/index.html ({len(data) / 1024:.0f} KB of data)")


if __name__ == "__main__":
    main()
