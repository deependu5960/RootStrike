const $ = (q) => document.querySelector(q);
const api = async (path, options={}) => {
  const response = await fetch(path, {headers:{"Content-Type":"application/json"}, ...options});
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
  return data;
};
const toast = (text) => { const el=$("#toast"); el.textContent=text; el.classList.add("show"); setTimeout(()=>el.classList.remove("show"),3000); };
const esc = (text) => String(text ?? "").replace(/[&<>"']/g, c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
function addMessage(role, text, meta="", task=null) {
  $("#welcome")?.remove();
  const article=document.createElement("article"); article.className=`message ${role} ${task?"task":""}`;
  article.innerHTML=`<div class="role">${role==="user"?"YOU":"RS"}</div><div style="min-width:0;flex:1"><div class="meta">${esc(meta || (role==="user"?"YOU":"ROOTSTRIKE"))}</div><div class="body">${esc(text)}</div>${task?.requires_approval?`<button class="approval" data-approve="${task.assessment_id}">Approve scope &amp; run Nmap</button><div class="meta">Execution starts only after your approval.</div>`:""}</div>`;
  $("#messages").append(article); article.querySelector("[data-approve]")?.addEventListener("click", approve); $("#messages").scrollTop=$("#messages").scrollHeight;
}
async function sendMessage(value) {
  const text=(value ?? $("#prompt").value).trim(); if(!text)return;
  $("#prompt").value=""; $("#prompt").style.height="auto"; addMessage("user",text,"YOU");
  const send=$("#send"); send.disabled=true;
  try { const r=await api("/api/chat",{method:"POST",body:JSON.stringify({message:text})}); addMessage("assistant",r.answer,r.intent.replaceAll("_"," ").toUpperCase(),r.requires_approval?r:null); await loadTasks(); }
  catch(e){addMessage("assistant",e.message,"CONTROLLER ERROR");}
  finally{send.disabled=false;$("#prompt").focus();}
}
async function approve(event){
  const button=event.currentTarget; button.disabled=true; button.textContent="Starting local Nmap…";
  try { const r=await api(`/api/assessments/${button.dataset.approve}/approve`,{method:"POST",body:"{}"}); button.textContent=`Nmap ${r.status}`; toast("Approved execution recorded."); setTimeout(loadTasks,500); }
  catch(e){button.disabled=false;button.textContent="Approve scope & run Nmap";toast(e.message);}
}
async function loadHistory(){
  const rows=await api("/api/history"); $("#messages").innerHTML="";
  if(!rows.length){$("#messages").innerHTML=$("#welcome").outerHTML;return;}
  for(const m of rows)addMessage(m.role,m.content,m.kind==="task"?"ASSESSMENT":"");
}
async function loadTasks(){
  try {const rows=await api("/api/tasks");$("#task-count").textContent=rows.length;$("#tasks-list").innerHTML=rows.length?rows.map(x=>`<article class="card"><span class="badge">${esc(x.status)}</span><h3 style="margin-top:13px">${esc(x.target)}</h3><p>${esc(x.objective)}</p><p>Task #${x.id}${x.tool_name?` · ${esc(x.tool_name)} ${esc(x.execution_status||"")}`:""}</p>${x.parsed_json?`<details><summary>Parsed results</summary><pre>${esc(JSON.stringify(JSON.parse(x.parsed_json),null,2))}</pre></details>`:""}${x.evidence_ids?`<p>Evidence: ${x.evidence_ids.split(",").map(id=>`<a href="/api/evidence/${esc(id)}" target="_blank" rel="noreferrer">execution log</a>`).join(" · ")}</p>`:""}${x.error?`<p class="error">${esc(x.error)}</p>`:""}</article>`).join(""):`<article class="card"><h3>No assessments yet</h3><p>Explicitly request an authorized assessment in chat to review a proposed task.</p></article>`;}
  catch(e){toast(e.message);}
}
async function loadTools(){
  try {const rows=await api("/api/tools");$("#tools-list").innerHTML=rows.map(x=>`<article class="card"><span class="badge">${x.installed?"DETECTED":"NOT INSTALLED"}</span><h3 style="margin-top:13px">${esc(x.name)}</h3><p>${esc(x.description)}</p><p>${x.executable?`<code>${esc(x.executable)}</code> · ${esc(x.version||"")}`:"Install locally, then refresh."}</p><p>${esc(x.risk)} risk · ${esc(x.output_format)}</p>${x.installed?`<label><input style="display:inline;width:auto" type="checkbox" data-tool="${esc(x.name)}" ${x.enabled?"checked":""}> Enabled for approved tasks</label>`:`<p>Debian/Ubuntu: <code>sudo apt install nmap</code></p>`}</article>`).join("");document.querySelectorAll("[data-tool]").forEach(el=>el.addEventListener("change",async()=>{try{await api("/api/tools/enable",{method:"POST",body:JSON.stringify({name:el.dataset.tool,enabled:el.checked})});toast("Tool registry updated.");}catch(e){el.checked=!el.checked;toast(e.message);}}));}
  catch(e){toast(e.message);}
}
async function openSettings(){
  const s=await api("/api/settings"),form=$("#settings-form"); form.llm_mode.value=s.llm_mode;
  for(const role of ["strategic","operational"]){form[`${role}_base_url`].value=s[role].base_url;form[`${role}_model`].value=s[role].model;}
  $("#settings-dialog").showModal();
}
$("#send").addEventListener("click",()=>sendMessage());
$("#prompt").addEventListener("keydown",e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();sendMessage();}});
$("#prompt").addEventListener("input",e=>{e.target.style.height="auto";e.target.style.height=`${Math.min(e.target.scrollHeight,120)}px`;});
document.querySelectorAll("[data-prompt]").forEach(b=>b.addEventListener("click",()=>sendMessage(b.dataset.prompt)));
$("#settings-open").addEventListener("click",()=>openSettings().catch(e=>toast(e.message)));
$("#settings-form").addEventListener("submit",async e=>{e.preventDefault();const f=e.currentTarget;const data={llm_mode:f.llm_mode.value};for(const role of ["strategic","operational"]){const api_key=f[`${role}_api_key`].value;data[role]={base_url:f[`${role}_base_url`].value,model:f[`${role}_model`].value,...(api_key?{api_key}:{})};}try{await api("/api/settings",{method:"POST",body:JSON.stringify(data)});$("#settings-status").textContent="Saved locally";f["strategic_api_key"].value="";f["operational_api_key"].value="";toast("Model configuration saved.");}catch(err){toast(err.message);}});
$("#refresh-tools").addEventListener("click",()=>loadTools().then(()=>toast("Tool registry refreshed.")));
$("#refresh-tasks").addEventListener("click",loadTasks);
$("#new-chat").addEventListener("click",async()=>{try{await api("/api/conversations",{method:"POST",body:"{}"});$("#messages").innerHTML=`<div class="welcome" id="welcome"><div class="eyebrow"><span class="spark">✳</span> SECURITY INTELLIGENCE, ON YOUR TERMS</div><h1>What are you<br><span>investigating?</span></h1><p>Ask a security question or describe an authorized assessment. ROOTSTRIKE keeps conversation and execution separate.</p><div class="suggestions"><button data-prompt="Explain the difference between XSS and CSRF."><span>↗</span><b>Learn a concept</b><small>Explain XSS vs. CSRF</small></button><button data-prompt="What is Nmap and how does service detection work?"><span>⌕</span><b>Understand a tool</b><small>Ask about Nmap</small></button><button data-prompt="Scan authorized target example.com"><span>◎</span><b>Start an assessment</b><small>Review scope before execution</small></button></div></div>`;document.querySelectorAll("[data-prompt]").forEach(b=>b.addEventListener("click",()=>sendMessage(b.dataset.prompt)));toast("New local conversation created.");}catch(e){toast(e.message);}});
document.querySelectorAll(".nav-item").forEach(b=>b.addEventListener("click",()=>{const view=b.dataset.view;document.querySelectorAll(".nav-item").forEach(n=>n.classList.toggle("active",n===b));document.querySelectorAll(".view").forEach(n=>n.classList.add("hidden"));$(`#view-${view}`).classList.remove("hidden");$("#section-title").textContent=b.textContent.trim();if(view==="tasks")loadTasks();if(view==="tools")loadTools();}));
api("/api/health").then(()=>{$("#connection").textContent="Connected · loopback";loadHistory();loadTasks();}).catch(()=>{$("#connection").textContent="Controller unavailable";});
