// shared by every page; data.js defines D
const $=id=>document.getElementById(id);
const esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const pct=v=>(v>0?"+":"")+v.toFixed(2)+"%";
const ym=s=>s.slice(0,7);
const label=r=>r.split("/").join(" ");
const tests=h=>S.tests[h];

const query=new URLSearchParams(location.search);
// two studies share the pages: a = subway against housing, b = everything else as well
const G=query.get("g")==="b"||location.pathname.endsWith("/factors.html")?"b":"a",S=D.studies[G]; // the factor page exists for b only
const GROUPS={a:"① 지하철 ↔ 부동산",b:"② 여러 요인 함께"};
const MENU=[["",[["index.html","요약"]]],
[GROUPS.a,[["forecast.html?g=a","지역별 예측"],["region.html?g=a","지역 상세"],["backtest.html?g=a","과거 검증"],["models.html?g=a","모델 설명"]]],
[GROUPS.b,[["forecast.html?g=b","지역별 예측"],["region.html?g=b","지역 상세"],["backtest.html?g=b","과거 검증"],["factors.html?g=b","요인 상관 분석"],["models.html?g=b","모델 설명"]]],
["공통",[["method.html","자료·방법"],["guide.html","용어 설명"]]]];
function tip(el){el.addEventListener("mousemove",e=>{const t=e.target.closest("[data-tip]");const b=$("tip");if(!t){b.style.display="none";return}
b.textContent=t.dataset.tip;b.style.display="block";b.style.left=Math.min(e.clientX+14,innerWidth-b.offsetWidth-8)+"px";b.style.top=(e.clientY+14)+"px"});
el.addEventListener("mouseleave",()=>$("tip").style.display="none")}
function preds(h,model){const p=$("p")?$("p").value:"";return S.predictions.filter(r=>r.horizon==h&&r.model===model&&(!p||r.region.startsWith(p+"/")))}
function ticks(lo,hi,n){const raw=(hi-lo)/n||1,mag=10**Math.floor(Math.log10(raw)),step=[1,2,5,10].map(k=>k*mag).find(s=>s>=raw);const out=[];for(let v=Math.ceil(lo/step)*step;v<=hi+1e-9;v+=step)out.push(+v.toFixed(6));return out}
function lines(el,months,series,opt={}){const W=960,H=260,L=48,R=opt.right||16,T=10,B=24,n=months.length;
const all=series.flatMap(s=>s.points.flatMap(p=>[p.y,p.lo,p.hi])).filter(v=>v!=null);
if(!all.length){el.innerHTML='<div class="sub">자료 없음</div>';return}
let lo=Math.min(...all),hi=Math.max(...all);const pad=(hi-lo)*.06||1;lo-=pad;hi+=pad;
const x=i=>L+i/(n-1||1)*(W-L-R),y=v=>T+(hi-v)/(hi-lo)*(H-T-B);
let s=`<svg viewBox="0 0 ${W} ${H}">`;
for(const t of ticks(lo,hi,5))s+=`<line x1="${L}" x2="${W-R}" y1="${y(t)}" y2="${y(t)}" stroke="var(--grid)"/><text x="${L-6}" y="${y(t)+4}" text-anchor="end">${t}</text>`;
months.forEach((m,i)=>{if(opt.every||m.slice(5,7)==="01")s+=`<text x="${x(i)}" y="${H-6}" text-anchor="middle">${m.slice(0,4)}</text>`});
if(opt.zero&&lo<0&&hi>0)s+=`<line x1="${L}" x2="${W-R}" y1="${y(0)}" y2="${y(0)}" stroke="var(--gray)"/>`;
for(const q of series){s+=`<g data-s="${esc(q.name)}">`;let d="",open=false;q.points.forEach(p=>{if(p.y==null){open=false;return}d+=(open?"L":"M")+x(p.i)+" "+y(p.y);open=true});
s+=`<path d="${d}" fill="none" stroke="var(--${q.color})" stroke-width="2" ${q.dash?'stroke-dasharray="5 4"':""}/>`;
if(q.marks)for(const p of q.points){if(p.y==null)continue;if(p.lo!=null)s+=`<line x1="${x(p.i)}" x2="${x(p.i)}" y1="${y(p.lo)}" y2="${y(p.hi)}" stroke="var(--${q.color})" stroke-width="3" opacity=".4"/>`;
if(p.tip)s+=`<circle cx="${x(p.i)}" cy="${y(p.y)}" r="5" fill="var(--${q.color})" stroke="var(--surface)" stroke-width="2"/>`}
s+="</g>"}
s+=`<line class="cross" y1="${T}" y2="${H-B}" stroke="var(--gray)" visibility="hidden"/><rect class="hit" x="${L-8}" y="${T}" width="${W-L-R+16}" height="${H-T-B}"/></svg>`;
el.innerHTML=s;const svg=el.firstChild,cross=svg.querySelector(".cross"),b=$("tip");
svg.onmousemove=e=>{const box=svg.getBoundingClientRect(),i=Math.max(0,Math.min(n-1,Math.round(((e.clientX-box.left)/box.width*W-L)/(W-L-R)*(n-1))));
const text=series.flatMap(q=>q.points.filter(p=>p.i===i&&p.y!=null&&!p.silent).map(p=>p.tip||`${q.name} ${p.y.toFixed(2)}`));
cross.setAttribute("x1",x(i));cross.setAttribute("x2",x(i));cross.setAttribute("visibility","visible");
b.textContent=[ym(months[i]),...text].join("\n");b.style.display="block";b.style.left=Math.min(e.clientX+14,innerWidth-b.offsetWidth-8)+"px";b.style.top=(e.clientY+14)+"px"};
svg.onmouseleave=()=>{cross.setAttribute("visibility","hidden");b.style.display="none"}}
// a legend whose entries are buttons: the chosen lines of the chart get thick and come to the front, the others fade.
// items: [series name, colour, text]. Call it after lines(); the choice is kept while the page redraws.
function legend(box,chart,items){box.chosen=box.chosen||new Set();
box.innerHTML=items.map(([name,color,text])=>`<button type="button" data-n="${esc(name)}"><i style="background:var(--${color})"></i>${esc(text||name)}</button>`).join("");
const apply=()=>{const some=items.some(([n])=>box.chosen.has(n));
for(const b of box.children)b.setAttribute("aria-pressed",box.chosen.has(b.dataset.n));
for(const g of [...chart.querySelectorAll("g[data-s]")]){const on=box.chosen.has(g.dataset.s);g.setAttribute("class",some?(on?"on":"off"):"");if(on)g.parentNode.insertBefore(g,g.parentNode.querySelector(".cross"))}};
box.onclick=e=>{const b=e.target.closest("button");if(!b)return;const n=b.dataset.n;box.chosen.has(n)?box.chosen.delete(n):box.chosen.add(n);apply()};
// a line itself can be clicked as well; a see-through rectangle for the tooltip lies on top, so the nearest line is looked for
chart.onclick=e=>{let found=null,near=9;for(const g of chart.querySelectorAll("g[data-s]")){const path=g.querySelector("path"),m=path.getScreenCTM(),length=path.getTotalLength();
for(let at=0;at<=length;at+=3){const q=path.getPointAtLength(at),d=Math.hypot(q.x*m.a+m.e-e.clientX,q.y*m.d+m.f-e.clientY);if(d<near){near=d;found=g.dataset.s}}}
if(found===null||!items.some(([n])=>n===found))return;box.chosen.has(found)?box.chosen.delete(found):box.chosen.add(found);apply()};
apply()}
// how a figure of one region stands against the same figure of all regions: red up, blue down, doubled when far apart.
// "error": apart by a share of the whole value (5% and 25%); "share": by percentage points (2 and 10).
const NEAR={error:[.05,.25],share:[2,10]};
function versus(value,whole,kind="share"){if(value==null||whole==null)return"";
const d=value-whole,size=kind==="error"?Math.abs(d)/(Math.abs(whole)||1):Math.abs(d),[small,big]=NEAR[kind],unit=kind==="error"?"%p":"%";
const text=kind==="error"?whole.toFixed(2):whole.toFixed(0),apart=`${d>0?"+":""}${kind==="error"?d.toFixed(2):d.toFixed(0)}%p`;
if(size<small)return` <span class="cmp same" title="전체 ${text}${unit}와 비슷 (${apart})">≈</span>`;
const far=size>=big,up=d>0;
return` <span class="cmp ${up?"up":"down"}${far?" far":""}" title="전체 ${text}${unit}보다 ${far?"크게 ":"조금 "}${up?"높음":"낮음"} (${apart})">${(up?"▲":"▼").repeat(far?2:1)}</span>`}
const VERSUS_KEY='<span class="cmp up">▲</span> 전체보다 조금 높음 <span class="cmp up far">▲▲</span> 크게 높음 <span class="cmp down">▼</span> 조금 낮음 <span class="cmp down far">▼▼</span> 크게 낮음 <span class="cmp same">≈</span> 비슷';
function addMonths(m,k){const t=+m.slice(0,4)*12+ +m.slice(5,7)-1+k;return`${Math.floor(t/12)}-${String(t%12+1).padStart(2,"0")}-01`}

function control(id){return $(id)?$(id).value:query.get(id)||""}
// the selection travels with the links, so that changing pages keeps it; a model belongs to one study only
function link(page,extra={}){const[file,own]=page.split("?"),q=new URLSearchParams(location.search);for(const id of ["h","m","p","r"])if($(id))q.set(id,$(id).value);
const target=new URLSearchParams(own||"");for(const[k,v]of Object.entries(extra))target.set(k,v);
if(!target.has("g")&&/^(forecast|region|backtest|factors|models)/.test(file))target.set("g",G);
if(target.get("g")&&target.get("g")!==G&&!("m" in extra))q.delete("m");
for(const[k,v]of target)q.set(k,v);const s=q.toString();return file+(s?"?"+s:"")}
const here=()=>location.pathname.split("/").pop()||"index.html";
function nav(){$("nav").innerHTML=MENU.map(([group,pages],i)=>`<div class="group">${group?`<span>${group}</span>`:""}`+(i?"":'<a href="/">🏠 홈</a>')+pages.map(([f,n])=>{const[name,own]=f.split("?");const on=name===here()&&(!own||own==="g="+G);
return`<a href="${esc(link(f))}"${on?' aria-current="page"':""}>${n}</a>`}).join("")+"</div>").join("");
if($("study"))$("study").textContent=GROUPS[G];
const repo=r=>{const name=r.url?`<a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.url.replace(/^https?:\/\//,""))}</a>`:esc(r.name);
const at=r.url?`<a href="${esc(r.url+"/commit/"+r.commit)}" target="_blank" rel="noopener">${esc(r.commit)}</a>`:esc(r.commit);
return`<div>${esc(r.role)} 코드: ${name} @ ${at}${r.dirty?" (commit 안 한 수정 포함)":""}</div>`};
$("meta").innerHTML=`<div>기준월 ${esc(ym(D.origin))} · 만든 시각 ${esc(D.generated)}</div>`+D.repos.map(repo).join("")}
function remember(){history.replaceState(null,"",link(here()));nav()}
// the model shown by default: the most accurate one; where that is "no change", the best of the others
const shown=h=>{const s=tests(h).scores;return Object.keys(s).filter(n=>n!=="flat").sort((a,b)=>s[a].mae-s[b].mae)[0]};
const standardModel=h=>tests(h).chosen==="flat"?shown(h):tests(h).chosen;
function selectors(render){const best=()=>standardModel($("h").value);
$("h").innerHTML=D.horizons.map(h=>`<option value="${h}">${h}개월</option>`).join("");
if(D.horizons.includes(+query.get("h")))$("h").value=query.get("h");
if($("m")){$("m").innerHTML=Object.entries(S.models).map(([k,v])=>`<option value="${k}">${esc(v)}</option>`).join("");
$("m").value=S.models[query.get("m")]?query.get("m"):best();$("m").onchange=()=>{render();remember()}}
$("h").onchange=()=>{if($("m"))$("m").value=best();render();remember()}}
function warnings(h,model){const t=tests(h),sc=t.scores[model],w=[];
if(model==="flat")w.push("'변화 없음'은 비교 기준선이라 모든 지역이 0%입니다. 다른 모델과 비교하는 용도입니다.");
else if(sc.mae>t.scores.flat.mae)w.push("선택한 모델은 과거 검증에서 '변화 없음'보다 오차가 컸습니다. 참고용으로만 보세요.");
else if(model!==t.chosen)w.push(`과거 검증에서 가장 정확했던 모델은 '${S.models[t.chosen]}'입니다.`);
if(t.chosen==="flat")w.push("이 기간은 어떤 모델도 '변화 없음'보다 정확하지 않았습니다.");
if(sc.covered!=null)w.push(`80% 범위가 과거에 실제값을 담은 비율은 ${sc.covered.toFixed(0)}%였습니다(그 시점에 알던 오차로 계산).`);
return w.map(s=>`<div class="note">${esc(s)}</div>`).join("")}
function tiles(h,model,rows){const t=tests(h),sc=t.scores[model],mean=rows.reduce((a,r)=>a+r.change_pct,0)/(rows.length||1);
return [["평균 예측 변화율",rows.length?pct(mean):"-",`${rows.length}개 시군구 단순평균, ${ym(addMonths(D.origin,+h))}까지`],
["상승 / 하락 지역",`${rows.filter(r=>r.change_pct>0).length} / ${rows.filter(r=>r.change_pct<0).length}`,"예측 방향"],
["과거 평균 오차",sc.mae.toFixed(2)+"%p",`'변화 없음'은 ${t.scores.flat.mae.toFixed(2)}%p`],
["방향 적중률",sc.direction==null?"-":sc.direction.toFixed(0)+"%",`${ym(t.from)} ~ ${ym(t.to)} 예측`]].map(([a,b,c])=>`<div class="tile"><span class="sub">${a}</span><b>${b}</b><span class="sub">${c}</span></div>`).join("")}
const withForecast=[...new Set(S.predictions.map(r=>r.region))];
