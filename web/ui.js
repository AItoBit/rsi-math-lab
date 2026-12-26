"use strict";
const $ = id => document.getElementById(id);
const paths = {
  lab:"M9 3h6M10 3v7L4 19q-1 2 2 2h12q3 0 2-2l-6-9V3M7 15h10",
  book:"M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14",
  chart:"M4 20V10m7 10V4m7 16v-7",
  help:"M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M9 9a3 3 0 1 1 5 2l-2 2v1m0 3h.01",
  grid:"M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  scan:"M9 4H4v5m11-5h5v5M4 15v5h5m11-5v5h-5M4 12h16",
  layers:"M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5",
  play:"M6 4l13 8-13 8z", arrow:"M4 12h16m-6-6 6 6-6 6",
  lock:"M5 10h14v11H5zM8 10V7a4 4 0 1 1 8 0v3", x:"M6 6l12 12M6 18 18 6",
  download:"M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5",
  check:"M5 12l4 4L19 6", next:"M9 6l6 6-6 6", clock:"M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M12 6v6l4 2",
  proof:"M12 2l8 3v7q0 6-8 10-8-4-8-10V5zM8 12l3 3 5-6",copy:"M8 8h12v13H8zM4 16V4h12"
};
const icon = name => `<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[name]}"/></svg>`;
document.querySelectorAll("[data-icon]").forEach(el => el.outerHTML=icon(el.dataset.icon));
const esc = s => String(s).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;");
const typeset = s => s.replaceAll("^2","²").replaceAll("^3","³").replaceAll("*","·").replaceAll("-","−");
const pretty = s => esc(typeset(s));
const num = n => n.toLocaleString("en-US");
const secs = n => n.toLocaleString("en-US",{maximumFractionDigits:2})+" s";
const stamp = t => new Date(t).toLocaleString("en-US",{day:"numeric",month:"short",hour:"2-digit",minute:"2-digit"});
const statuses = {proved:"Proved",refuted:"Refuted",open:"Unresolved",stopped:"Stopped"};
const mark = s => `<span class="mark ${s}" title="${statuses[s]}">${icon(s==="proved"?"check":s==="refuted"?"x":"clock")}</span>`;
let state, record, tab="summary", running=false, visible="lab";
const title = id => state.strategies[id]?.name || "Direct refutation";
const input = $("expression");

function drawSurface(){
  const ctx=$("surface").getContext("2d");
  ctx.scale(2,2);
  // Orthographic projection of a saddle, drawn back to front.
  function point(u,v){
    const z= Math.sin(2.15*u)*Math.cos(1.7*v) + .75*v*v - .36*u;
    return [203+108*u+79*v,130+33*v-26*u-62*z];
  }
  const n=28;
  for(let j=0;j<n;j++){
    for(let i=n-1;i>=0;i--){
      const u=i*2/n-1,v=j*2/n-1,d=2/n;
      ctx.beginPath();
      for(const [x,y] of [point(u,v),point(u+d,v),point(u+d,v+d),point(u,v+d)])ctx.lineTo(x,y);
      ctx.closePath();
      ctx.fillStyle=`hsl(${251+9*v} 88% ${91-4*u+4*v}%)`;
      ctx.fill();
      ctx.lineWidth=.85;
      ctx.strokeStyle=`hsla(${248+12*u},73%,52%,${.64+.23*v})`;
      ctx.stroke();
    }
  }
  for(const [u,v] of [[-.5,.36],[.57,.14],[.86,.86],[-.86,-.57]]){
    const [x,y]=point(u,v);
    ctx.beginPath();ctx.arc(x,y,4.2,0,Math.PI*2);
    ctx.fillStyle="#653be0";ctx.fill();ctx.strokeStyle="white";ctx.lineWidth=1.5;ctx.stroke();
  }
}
drawSurface();

async function api(route,body){
  const res=await fetch("/api/"+route,body?{method:"POST",headers:{"X-RSI":"1","Content-Type":"application/json"},body:JSON.stringify(body)}:{});
  const data=await res.json();
  if(!res.ok) throw new Error(data.error||"Check the local server connection.");
  return data;
}
function error(msg=""){
  $("error").hidden=!msg;
  $("error").textContent=msg==="Failed to fetch"?"The local server is offline. Run Start.cmd again.":msg;
}
function page(id){
  visible=id;
  for(const s of ["lab","book","learn"]) $(s).hidden=id!==s;
  document.querySelectorAll("nav button").forEach(b=>b.classList.toggle("selected",b.dataset.page===id));
  if(id==="lab")resize();
  window.scrollTo(0,0);
}
function resize(){
  if(visible!=="lab")return;
  input.style.height="auto";
  input.style.height=Math.max(68,input.scrollHeight)+"px";
}
function load(text, r=null){
  page("lab");
  input.value=typeset(text);
  record=r;
  tab="summary";
  if(r){$("bound").value=r.bound;$("limit").value=r.limit;}
  resize();renderResult();error();
}
function rows(items,compact){
  return items.map(r=>`<button class="row" data-id="${r.id}" title="${esc(r.expression)}">
    ${mark(r.status)}<span class="formula">${pretty(r.expression)}
    ${compact?"":`<small>${statuses[r.status]} · ${num(r.evidence.checked)} cases · ${secs(r.seconds)}</small>`}</span>
    ${compact?icon("next"):`<time>${stamp(r.created)}</time>`}</button>`).join("")||'<p class="empty">No matching investigations.</p>';
}
function filtered(){
  const q=$("filter").value.trim().toLowerCase();
  return state.history.filter(r=>{
    const example=state.examples.find(e=>e.normalized===r.expression);
    return (!$("status").value||r.status===$("status").value) &&
      [r.expression,pretty(r.expression),example?.title||""].some(s=>s.toLowerCase().includes(q));
  });
}
function renderBook(){
  const items=filtered();
  $("entries").innerHTML=rows(items,false);
  $("total").textContent=`${items.length} shown · ${state.total} saved. Showing up to 200 recent results.`;
  $("export").disabled=!items.length;
}
function renderResult(){
  const r=record, block=$("result");
  document.querySelectorAll("[data-tab]").forEach(b=>{
    b.classList.toggle("selected",b.dataset.tab===tab);
    b.disabled=!r && b.dataset.tab!=="summary";
  });
  $("count").textContent=r?.attempts.length??0;
  if(!r){
    block.innerHTML=`<h2>${running?"Investigation in progress":"Ready to investigate"}</h2><p class="empty">The lab searches for counterexamples first. Lean then tries to prove or refute the claim.</p>`;
    return;
  }
  const e=r.evidence, win=r.attempts.find(a=>a.ok);
  if(tab==="code"){
    block.innerHTML=r.source?`<span class="metric">${icon("proof")} Verified by Lean ${esc(r.lean)}</span>
      <pre>${esc(r.source)}</pre><div class="actions">
      <button class="outline" id="download">${icon("download")}Download .lean</button>
      <button class="link" id="copy">${icon("copy")}Copy</button></div>
      <details><summary>Axiom audit</summary><pre>${esc(win.output)}</pre></details>`:
      `<p class="muted">No certificate available. Here is the formal statement.</p><pre>${esc(r.statement)}</pre>`;
    return;
  }
  if(tab==="attempts"){
    block.innerHTML=r.attempts.map((a,i)=>`<details><summary>${i+1}. ${title(a.id)} · ${a.ok?"Accepted":"No proof"} · ${secs(a.elapsed)}</summary>
      <p class="detail">${state.strategies[a.id]?.description||"Checks that the witness contradicts the claim."}</p>
      <pre>${esc(a.output||"No messages")}</pre></details>`).join("") || '<p class="muted">No Lean tactics were attempted.</p>';
    if(r.attempts.length && r.status!=="refuted")block.innerHTML+=`<hr><p class="detail">Policy used · ${state.policies[r.policy]}<br>Next order after learning · ${r.next_order.map(title).join(" → ")}</p>`;
    return;
  }
  let detail="", msg="";
  if(r.status==="proved") msg=`Lean ${esc(r.lean)} verified the proof using ${title(win.id).toLowerCase()}.`;
  else if(r.status==="refuted"){
    msg=win?`Lean ${esc(r.lean)} verified the counterexample.`:"Numeric counterexample without a Lean certificate.";
    const values=Object.entries(e.witness).map(([v,n])=>v+" = "+n).join(", ");
    detail=`<p class="detail"><b>${values||"No variables"}</b> · Left side ${e.lhs} · Right side ${e.rhs}</p>`;
  }else if(r.status==="stopped")msg="Stopped before proof search finished.";
  else msg=`No counterexamples in 0–${r.bound}. ${!r.limit?"Numerical search only.":!r.lean?"Lean is unavailable.":"None of the tactics closed the proof."} The general claim remains open.`;
  block.innerHTML=`<div class="headline">${mark(r.status)}<div><h2>${statuses[r.status]}</h2><p>${msg}</p></div></div>
   <div class="formula big">${pretty(r.expression)}</div>${detail}
   <div class="metrics"><span class="metric">${icon("scan")}${num(e.checked)} cases</span>
   <span class="metric">${icon("layers")}${r.attempts.length} ${r.attempts.length===1?"attempt":"attempts"}</span>
   <span class="metric">${icon("clock")}${secs(r.seconds)}</span></div>
   ${win?`<div class="actions"><button id="download" class="link">${icon("download")}Download .lean certificate</button></div>`:""}`;
  if(r.suggestions.length) block.innerHTML+=`<h3>Suggested changes to test</h3><div class="suggestions">${r.suggestions.map((v,i)=>`<button class="example" data-suggestion="${i}"><small>${esc(v.reason)}</small><span class="formula">${pretty(v.expression)}</span></button>`).join("")}</div>`;
}

function renderStats(){
  const m=state.model;
  const bars=Object.entries(m.stats).sort((a,b)=>b[1].tried-a[1].tried).map(([id,s])=>
    `<div class="bar">${title(id)} <strong>${s.won} / ${s.tried}</strong><meter value="${s.won}" max="${s.tried||1}" aria-label="${title(id)}"></meter></div>`);
  $("stats").innerHTML=`<div class="numbers">
    <div class="panel">Generations<b>${m.generation}</b></div>
    <div class="panel">Evaluated attempts<b>${m.samples}</b></div>
    <div class="panel">Active policy<b>${state.policies[m.leader]}</b></div>
    </div><div class="columns"><div class="panel">
    <h2>Tactic performance</h2>
    <p class="muted">Lean proofs accepted out of attempts made. Each tactic sees a different mix of problems.</p>
    ${bars.join("")}</div>
    <div class="panel"><h2>Adaptive selection</h2>
    <p class="muted">Each proof search with at least one attempt counts as a generation. Two models learn from problem features and compete with a fixed set of rules.</p>
    <h3>Mean squared prediction error</h3>
    ${Object.entries(m.loss).map(([k,v])=>`<div class="bar">${state.policies[k]} ${m.leader===k?"· active":""}<strong>${m.samples?(v/m.samples).toFixed(4):"—"}</strong></div>`).join("")}
    <p class="muted">The lowest average error wins. Predictions are scored before training. Only tried tactics count. Counterexamples do not train the models.</p>
    <button class="link" data-open="library">Practice with examples ${icon("arrow")}</button></div></div>`;
}
async function refresh(){
  state=await api("state");
  $("lean").className=state.lean.available?"ready":"";
  $("lean").textContent=state.lean.available?"Lean "+state.lean.version:"Lean offline";
  $("recent").innerHTML=rows(state.history.slice(0,4),true);
  $("examples").innerHTML=state.examples.map((e,i)=>`<button class="example" data-example="${i}">${esc(e.title)}<span class="formula">${pretty(e.expression)}</span></button>`).join("");
  renderBook();renderStats();
}
function busy(value){
  running=value;
  $("busy").hidden=!value;
  for(const id of ["run","batch","exit","bound","limit","expression"])$(id).disabled=value;
  document.querySelectorAll("#symbols button,[data-example],[data-suggestion],[data-id],#try").forEach(b=>b.disabled=value);
}
async function watch(job){
  try{
    while(job.busy){
      busy(true);
      $("stop").disabled=job.stopping;
      $("phase").innerHTML=`<b>${job.current} / ${job.count} · ${esc(job.expression)}</b><br>${job.stopping?"Stopping after this attempt…":esc(job.phase)}`;
      await new Promise(done=>setTimeout(done,550));
      job=await api("job");
    }
    await refresh();
    const r=state.history.find(x=>x.id===job.last);
    if(r){
      record=r;input.value=typeset(r.expression);tab="summary";resize();
    }
    if(job.error)error(job.error);
  }finally{busy(false);renderResult();}
}
async function run(expressions){
  error();
  if(!$("editor").reportValidity())return;
  busy(true);
  try{
    const job=await api("run",{expressions,bound:Number($("bound").value),limit:Number($("limit").value)});
    record=null;tab="summary";renderResult();
    await watch(job);
  }catch(e){busy(false);error(e.message);}
}
function save(filename,content){
  const a=document.createElement("a");
  a.href=URL.createObjectURL(new Blob([content],{type:"text/plain;charset=utf-8"}));
  a.download=filename;a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),3000);
}
function edited(){
  record=null;tab="summary";error();resize();renderResult();
}
input.oninput=edited;
input.onkeydown=e=>{
  if(e.key==="Enter" && (e.ctrlKey||e.metaKey)){e.preventDefault();$("editor").requestSubmit();}
};
window.addEventListener("resize",resize);
$("editor").onsubmit=e=>{e.preventDefault();run([input.value]);};
$("filter").oninput=$("status").onchange=renderBook;
for(const s of ["²","³","×","%","≤","≥","≠","→","(",")","Clear"]){
  const b=document.createElement("button");
  b.type="button";b.textContent=s;
  if(s==="Clear")b.className="clear";
  b.onclick=()=>{
    if(s==="Clear")input.value="";
    else input.setRangeText("²³()".includes(s)?s:" "+s+" ",input.selectionStart,input.selectionEnd,"end");
    input.focus();edited();
  };
  $("symbols").append(b);
}
document.addEventListener("click",async ev=>{
  const b=ev.target.closest("button");
  if(!b||b.disabled)return;
  const d=b.dataset;
  try{
    if(d.page)page(d.page);
    if(d.open)$(d.open).showModal();
    if("close" in d)b.closest("dialog").close();
    if(d.tab){tab=d.tab;renderResult();}
    if(d.id){const r=state.history.find(x=>x.id===Number(d.id));load(r.expression,r);}
    if(d.example!==undefined){$("library").close();load(state.examples[d.example].expression);}
    if(d.suggestion!==undefined)load(record.suggestions[d.suggestion].expression);
    if(b.id==="try"){$("help").close();load("b ≤ a → a - b + b = a");}
    if(b.id==="batch"){
      $("library").close();load(state.examples[0].expression);
      await run(state.examples.map(e=>e.expression));
    }
    if(b.id==="stop"){b.disabled=true;await api("stop",{});}
    if(b.id==="download")save("lab-"+record.id+".lean",record.source);
    if(b.id==="copy"){await navigator.clipboard.writeText(record.source);b.textContent="Copied";}
    if(b.id==="export")save("notebook.json",JSON.stringify(filtered(),null,2));
    if(b.id==="exit"){
      await api("close",{});
      $("help").close();
      document.body.innerHTML='<main class="wrap"><div class="heading"><h1>Lab closed</h1></div><p>Your notebook is saved. Run Start.cmd to continue.</p></main>';
    }
  }catch(e){error(e.message);}
});
async function init(){
  busy(true);
  await refresh();
  const r=state.history[0];
  load(r?.expression||state.examples[0].expression,r);
  const job=await api("job");
  if(job.busy)await watch(job);
  else busy(false);
}
init().catch(e=>{busy(false);error(e.message);});
