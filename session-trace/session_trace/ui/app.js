'use strict';
const $=id=>document.getElementById(id);
const paths={
branch:'M6 3v12m0 0a3 3 0 1 0 0 6 3 3 0 1 0 0-6Zm0 0c0-6 12 0 12-6m0 0a3 3 0 1 0 0-6 3 3 0 1 0 0 6Z',
timeline:'M5 5h.01M5 12h.01M5 19h.01M5 7v3m0 4v3M10 5h10M10 12h7m-7 7h10',
graph:'M12 8v3M5 15v-4h14v4M9 2h6v6H9zM2 15h6v6H2zM16 15h6v6h-6z',
compare:'M3 4h7v16H3zM14 4h7v16h-7z',search:'M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0ZM16 16l6 6',
database:'M3 6c0-5 18-5 18 0s-18 5-18 0v12c0 5 18 5 18 0V6M3 12c0 5 18 5 18 0',
help:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0ZM9 9a3 3 0 1 1 4 3l-1 1v1m0 3h.01',
lock:'M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3M12 15v2',
user:'M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM4 21v-2a8 5 0 0 1 16 0v2',
assistant:'M10 3c0 6 2 9 8 9-6 0-8 3-8 9 0-6-2-9-8-9 6 0 8-3 8-9ZM19 2v6m-3-3h6',
call:'M3 5h18v14H3zM7 9l3 3-3 3m6 0h4',result:'M5 12l5 5L20 6',
error:'M12 3 2 21h20L12 3Zm0 7v4m0 3h.01',summary:'M4 5h16M4 12h16M4 19h10',
copy:'M9 9h12v12H9zM5 15H3V3h12v2',x:'M5 5l14 14M5 19 19 5',
up:'m6 15 6-6 6 6',down:'m6 9 6 6 6-6',right:'m9 6 6 6-6 6',back:'M21 12H3m7-7-7 7 7 7',
folder:'M2 5h8l2 3h10v12H2z',clock:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0ZM12 6v6l4 2',
claude:'M12 2v20M2 12h20M5 5l14 14M5 19 19 5M8 3l8 18M3 8l18 8M3 16l18-8M8 21l8-18',
codex:'M12 2 22 8v9l-10 5-10-5V8zM7 10l3 3-3 3m6 0h4'
};
const icon=(name,size=16)=>`<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[name]}"/></svg>`;
document.querySelectorAll('[data-icon]').forEach(n=>n.innerHTML=icon(n.dataset.icon,n.dataset.size||16));
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const tag=(text,style='')=>`<span class="pill ${style}">${esc(text)}</span>`;
const btn=(action,text,ico='',style='btn')=>`<button class="${style}" data-do="${action}">${ico?icon(ico):''}${text}</button>`;
const ib=(action,title,ico)=>`<button class="icon" aria-label="${title}" title="${title}" data-do="${action}">${icon(ico)}</button>`;

const filters=['provider','repo','involvement','action','branch','day','kind','role','mode','q'];
const actionNames={inspect:'Inspected',change:'Changed',commit:'Committed',push:'Pushed'};
const actorNames={performed:'Performed here',observed:'Observed here',failed:'Attempt failed',unresolved:'Unresolved'};
function actionGrid(e){
 if(!e.actions)return '';
 const cell=([key,label])=>{
  const f=e.actions[key];
  if(!f)return `<span aria-label="${label} · No evidence found" title="No evidence found">${label}<b>—</b></span>`;
  const detail=label+' · '+actorNames[f.actor]+' · '+(f.timestamp||'Undated')+' · '+f.reason;
  return `<button data-do="open:${f.ref}" class="${f.actor}" title="${esc(detail)}" aria-label="${esc(detail)}">${label}<b>${f.actor==='failed'?'Failed':actorNames[f.actor].split(' ')[0]}</b>${time(f)}</button>`;
 };
 return `<div class="actionGrid">${Object.entries(actionNames).map(cell).join('')}</div>`+
  (e.actions.review?`<button class="reviewLink" data-do="open:${e.actions.review.ref}">Needs review ↗</button>`:'');
}
const levels={checkout:'Checkout only',mentioned:'Mentioned only',unverified:'Unverified activity',inspected:'Inspected',changed:'Changed'};
function involvementOptions(counts,value){
 const select=$('involvement');
 select.hidden=!counts;
 if(!counts)return;
 const labels={'':'Any involvement',...levels,unverified:'Initially unverified',primary:'Primary checkout'};
 select.replaceChildren(...Object.entries(labels).map(([k,label])=>new Option(label+' · '+counts[k||'any'],k)));
 select.value=value;
}
paths.track=paths.search;
const views={timeline:'Timeline',track:'Track',graph:'Graph',compare:'Compare'};
const kinds={call:'Tool call',result:'Tool result',summary:'Summary boundary',user:'You',assistant:'Assistant'};
const statuses={reported_ok:'No error reported',error:'Error recorded'};
const mobile=()=>matchMedia('(max-width:980px)').matches;
const day=e=>e.timestamp?.slice(0,10)||'Undated';
const time=e=>e.timestamp?.slice(11,16)||'—';
const short=r=>r?.slice(0,10)||'—';
const leaf=p=>p?.split(/[\\/]/).pop()||'';
const title=e=>esc(leaf(e.repo)||leaf(e.cwd)||'Unknown checkout')+' · '+esc((e.worker||e.native||e.key||e.session).slice(0,10));
const provider=e=>e.provider==='claude'?`<span class="provider claude">${icon('claude')}Claude Code</span>`:`<span class="provider codex">${icon('codex')}Codex</span>`;
const kind=e=>kinds[e.kind==='message'?e.role:e.kind]||'Event';
function status(e){
 if(e.kind!=='result')return '';
 const fact=trace.activity?.find(s=>s.result===e.ref&&s.level>=3);
 if(fact)return tag(fact.reason,'teal');
 return tag(statuses[e.outcome]||'Unknown outcome',e.outcome==='error'?'err':e.outcome?'teal':'amber');
}
const desc=e=>e.kind==='summary'?'Earlier context summarised. Summary contents are excluded.':e.kind==='result'?'Output omitted by indexing policy.':e.text||e.tool||'No indexed text';
function preview(e){
 if(!e.anchor)return highlight(e.snippet)||kind(e);
 const action=e.actions?.[$('action').value]||e.actions?.push||e.actions?.commit||e.actions?.change||e.actions?.inspect;
 if(action)return esc(action.reason+(action.revision?' · '+action.revision.slice(0,10):''));
 const name=leaf($('repo').value);
 const message={mentioned:'Mentioned '+name+' in a message',unverified:'Activity on '+name+' needs verification',
  inspected:'Read or queried '+name,changed:'Recorded a local change in '+name};
 return esc(message[e.involvement]||name);
}
const empty=text=>`<div class="empty"><h2>${esc(text)}</h2></div>`;
let state={view:'timeline',pane:'main',ref:null,detail:null,edge:0};
let groups=[],selected=[],historyStack=[],trace={rows:[],links:[]},page=0,more=false,offset=0;
let sequence=0,delayed,toast,coverage='',queryText='',validation='';
function notify(message){
 $('notice').textContent=message;$('notice').hidden=false;
 clearTimeout(toast);toast=setTimeout(()=>$('notice').hidden=true,3500);
}
async function request(route,data={}){
 const response=await fetch('/api/'+route,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data),cache:'no-store'});
 if(!response.ok)throw Error('Request unavailable');
 return response.json();
}
function highlight(value){
 const text=esc(value);
 if(!queryText)return text;
 if($('mode').value==='phrase'&&text.includes('[['))return text.replace(/\[\[(.*?)\]\]/g,'<mark>$1</mark>');
 const idx=value.toLowerCase().indexOf(queryText.toLowerCase());
 if(idx<0)return text;
 return esc(value.slice(0,idx))+'<mark>'+esc(value.slice(idx,idx+queryText.length))+'</mark>'+esc(value.slice(idx+queryText.length));
}
const current=()=>trace.rows.find(e=>e.ref===state.ref);
const hits=()=>groups.find(g=>g[0].session===current()?.session)||[];
const hashWorkflow=()=>new URLSearchParams(location.hash.slice(1)).get('workflow')?.trim().slice(0,512);
const item=(action,label)=>btn(action,label,'','link');
function tabs(){
 $('tabs').innerHTML=Object.entries(views).map(([v,name])=>`<button data-do="view:${v}" aria-current="${state.view===v?'page':'false'}">${icon(v,18)}${name}${v==='compare'?`<span class="count">${selected.length}</span>`:''}</button>`).join('');
 $('layout').dataset.pane=state.pane;
 $('layout').className=state.view==='timeline'?'':'wide';
 $('mobile').innerHTML=[['results','Sessions'],['main',views[state.view]],...(state.view==='timeline'?[['side','Evidence']]:[])].map(([key,name])=>`<button class="btn" aria-pressed="${state.pane===key}" data-do="pane:${key}">${name}</button>`).join('');
}
function results(){
 const workflow=!!groups[0]?.[0].evidence;
 const count=groups.reduce((n,g)=>n+g.length,0);
 const range=count?`${offset+1}–${offset+count}`:'0';
 $('results').innerHTML=`<div class="listhead"><div class="sectionTitle"><h2>Sessions <span class="count">${groups.length}</span></h2>
 ${item('view:compare','Compare ('+selected.length+')')}</div><div class="sectionTitle"><small>${workflow?'Ranked sessions':queryText?'Event hits':'Sessions'} ${range} · UTC</small>
 <div class="row">${offset?ib('page:prev','Previous page','back'):''}${more?ib('page:next','Next page','right'):''}</div></div>
 ${groups.length?'<button class="btn primary" id="generateBrief">Generate brief'+(selected.length?' · '+selected.length+' selected':'')+'</button>':''}</div>`+
 (groups.length?groups.map((g,i)=>{
 const e=g[0],check=selected.some(x=>x.session===e.session);
 return `<div class="hit ${current()?.session===e.session?'current':''}"><button data-do="${workflow?'track':'open'}:${e.anchor||e.ref}"><span class="row between">${provider(e)}<time>${day(e)} ${time(e)}</time></span>
 <h3>${title(e)}</h3>${e.involvement&&!e.actions?.inspect&&!e.actions?.commit&&!e.actions?.push?tag(levels[e.involvement],['changed','inspected'].includes(e.involvement)?'teal':e.involvement==='unverified'?'amber':''):''}
 ${workflow?`<span class="row wrap stageTags">${e.stages.map(n=>tag(n)).join('')}</span>`:''}<span class="snippet">${preview(e)}</span>
 <span class="row branch">${icon('branch',14)}<code class="grow">${esc(e.branch||'Unknown branch')}</code>${e.worker?tag('Worker','teal'):''}${workflow?tag('Score '+e.score,'teal'):queryText?tag(g.length+(g.length===1?' hit':' hits')):''}</span></button>
 ${actionGrid(e)}<label class="check"><input aria-label="Compare ${title(e)}" type="checkbox" data-index="${i}" ${check?'checked':''}></label></div>`;
 }).join(''):empty(validation||'No matching evidence in indexed sources')+btn('reset','Clear filters'));
 $('status').textContent=coverage+' · '+groups.length+' sessions on this page';
}
function head(name,meta,buttons=''){
 return `<div class="mainhead"><div class="sectionTitle wrap"><div class="row">${historyStack.length?ib('back','Back to previous view','back'):''}<h1>${name}</h1></div><div class="row">${buttons}</div></div><div class="row meta wrap">${meta}</div></div>`;
}
function timeline(e){
 const m=hits()[0]?.evidence||hits(),idx=m.findIndex(h=>h.ref===state.ref);
 const first=trace.rows[0],last=trace.rows.at(-1);
 return head(title(e),`${provider(e)} ${icon('branch')}${esc(e.branch||'Unknown branch')} · ${day(e)} UTC ${e.state!=='ready'?tag(e.state,'amber'):''}`,(e.kind==='message'?btn('related:'+e.ref,'Related','search'):'')+btn('copy','Copy ref','copy'))+
 `<div class="matchbar row">${icon('timeline')}<b>Timeline</b>${trace.earlier?item('open:'+first.ref,'Earlier'):''}${trace.later?item('open:'+last.ref,'Later'):''}<span class="grow"></span>
 ${m.length&&queryText?`${idx<0?'Context':idx+1+' / '+m.length} ${ib('prev','Previous match','up')}${ib('next','Next match','down')}`:!m.length?'Outside current results':'Session context'}</div>
 <div class="events">${trace.rows.map((r,i)=>{
 const active=r.ref===state.ref,opened=state.detail===r.ref;
 return `<article class="event ${r.kind==='message'?r.role:r.kind} ${active?'selected':''} ${r.outcome==='error'?'failure':''}" id="event${i}">
 <time title="${esc(r.timestamp||'Missing timestamp')}">${time(r)}</time>
 <div class="track"><span class="badge">${icon(r.outcome==='error'?'error':r.kind==='message'?r.role:r.kind)}</span></div>
 <div class="bubble"><button data-do="event:${r.ref}" aria-expanded="${opened}">
 <span class="row between wrap"><strong>${kind(r)}</strong><span class="row wrap">${status(r)}${active?tag('Selected','teal'):''}${icon(opened?'up':'down',14)}</span></span></button>
 <p tabindex="0">${highlight(desc(r))}</p>
 ${r.paired_ref?item('open:'+r.paired_ref,r.kind==='call'?'Go to result →':'Go to call →'):['call','result'].includes(r.kind)?tag('Unpaired','amber'):''}
 ${opened?`<div class="detail">${esc(r.timestamp||'Time unknown')} · byte ${r.byte} · block ${r.block}<br>${r.call_id?'Call ID · '+esc(r.call_id)+'<br>':''}<code>${r.ref}</code><br>${item('copy','Copy reference')}</div>`:''}</div></article>`;
 }).join('')}</div>`;
}
function relation(l){
 return l.type==='worker'?(l.direction==='out'?'Worker':'Coordinator'):l.type==='parent'?(l.direction==='out'?'Parent':'Child'):(l.direction==='out'?'Fork origin':'Fork');
}
function card(l,i){
 return `<button class="related" aria-pressed="${state.view==='graph'&&i===state.edge}" data-do="edge:${i}"><span class="row between wrap">${relation(l)}${tag(l.basis,l.basis==='observed'?'teal':'amber')}</span>
 <strong>${l.peer?title(l.peer):'No indexed target'}</strong>
 <small>${l.layout_agrees?'Folder matches · ':''}${l.peer?esc(l.peer.start?.slice(0,10)||'Undated')+' · '+short(l.peer.key):'Evidence only'}</small></button>`;
}
function gitButton(f){
 if(!trace.gitHistory||!['commit','push'].includes(f.action)||!['performed','observed'].includes(f.actor)||!f.revision)return '';
 return `<div class="gitDetail"><button class="btn" aria-expanded="false" data-git="${trace.actions.indexOf(f)}">Show Git evidence</button><div role="status"></div></div>`;
}
function gitSummary(h,f){
 const date=value=>esc(new Date(value).toLocaleString());
 const push=h.records.findLast(r=>r.kind==='Push');
 const destination=push?`Git recorded a push to <code>origin/${esc(f.branch)}</code> on ${date(push.time)}.`:
  'No matching push could be verified in the local tracking log.';
 const files=h.files||[];
 const count=h.count===undefined?'File comparison unavailable':h.count+' file'+(h.count===1?'':'s')+' changed';
 const paths=files.map(file=>`<li><code>${esc(file.path)}</code>
  <small>${({M:'Modified',A:'Added',D:'Deleted',T:'Type changed'})[file.status]||'Changed'} · ${file.added===null?'Binary':`+${file.added} −${file.removed}`}</small>
  <small>${esc(file.modes.join(' → '))} · ${short(file.before)} → ${short(file.after)}</small></li>`).join('');
 return `<h3>${esc(h.subject)}</h3><p>${count}${h.parents.length>1?' against the first parent':''}.</p>
 ${h.incorporated?`<p class="sameFix">This merge brought in the same file changes as <code>${short(h.incorporated)}</code>. Count the fix once.</p>`:''}
 <p>${destination}</p>
 <small>Committed ${date(h.time)} · local time</small>
 ${paths?`<details><summary>Changed files (${files.length}${files.length<h.count?' of '+h.count:''})</summary><ol>${paths}</ol></details>`:''}
 ${h.limited?'<small>Comparison incomplete or over the size limit.</small>':''}
 <details><summary>Commit and ref history</summary>
 <small>Commit <code>${esc(f.revision)}</code></small>
 ${h.parents.map((id,i)=>`<small>Parent ${i+1} <code>${esc(id)}</code></small>`).join('')}
 ${h.records.map(r=>`<p><b>${esc(r.kind)}</b> · ${esc(r.scope)}<small>${date(r.time)} · ${short(r.before)} → ${short(f.revision)}</small></p>`).join('')}
 <small>Local records through the session event. Current remote state and publisher are not verified.</small></details>
 <small>Rechecked ${date(h.checked)} · local time</small>`;
}
async function toggleGit(button){
 const panel=button.nextElementSibling;
 const expand=button.getAttribute('aria-expanded')!=='true';
 button.setAttribute('aria-expanded',String(expand));
 button.textContent=expand?'Hide Git evidence':'Show Git evidence';
 panel.textContent=expand?'Checking local Git…':'';
 if(!expand)return;
 const f=trace.actions[Number(button.dataset.git)];
 const {repo,ref,revision,branch,action}=f;
 button.disabled=true;
 try{
  const h=await request('git-history',{repo,ref,revision,branch,action});
  if(!button.isConnected)return;
  if(!h)throw Error();
  panel.innerHTML=gitSummary(h,f);
 }catch{panel.textContent='Git evidence unavailable. Refresh the session or try again.'}
 finally{button.disabled=false}
}
function actionPanel(e){
 const repo=$('repo').value;
 if(!repo)return '';
 const facts=(trace.actions||[]).filter(f=>f.repo===repo);
 if(!facts.length)return '';
 const selected=f=>f.ref===e.ref||f.result===e.ref;
 facts.sort((a,b)=>Number(selected(b))-Number(selected(a))||Number(b.action===$('action').value)-Number(a.action===$('action').value));
 const entry=f=>`<div class="signal ${selected(f)?'activeFact':''}"><strong>${actionNames[f.action]||'Activity'}</strong>
 <div>${tag(actorNames[f.actor],f.actor==='performed'?'teal':f.actor==='observed'?'':'amber')}</div>
 <p>${esc(f.reason)}</p>
 ${f.actor==='observed'?'<small>This session checked the evidence. The original actor is unknown.</small>':''}
 ${f.revision?`<code title="${esc(f.revision)}">${esc(f.revision.slice(0,12))}</code> ${esc(f.branch)}`:''}
 <small>Session event · ${esc(f.timestamp||'Undated')}</small>
 ${f.reported?`<small>Action · ${esc(f.reported)}</small>`:''}
 ${f.checked?`<small>Git checked · ${esc(f.checked)}</small>`:''}
 <small>${esc(f.tree)}</small>
 ${gitButton(f)}
 ${item('open:'+f.ref,'Call')} ${f.result?item('open:'+f.result,'Result'):''}</div>`;
 return `<section class="activity"><h2>${esc(leaf(repo))} · Actions</h2>
 ${facts.slice(0,2).map(entry).join('')}
 ${facts.length>2?`<details><summary>More actions (${facts.length-2})</summary>${facts.slice(2).map(entry).join('')}</details>`:''}</section>`;
}
function activityPanel(e){
 const repo=$('repo').value;
 const signals=(trace.activity||[]).filter(s=>!repo||s.repo===repo);
 if(!signals.length&&!repo)return '';
 const entry=s=>`<div class="signal"><strong>${esc(s.operation)}</strong> · ${esc(s.reason)}
 <small>${esc(s.tree||s.repo)}</small>
 ${item('open:'+s.ref,s.result?'Call':s.operation==='Message'?'Message':'Source')}
 ${s.result?item('open:'+s.result,'Result'):''}</div>`;
 return `<section class="activity"><h2>${esc(leaf(repo)||'Repository evidence')}</h2>
 <small>Primary checkout · ${esc(e.repo||'Unknown')}</small>
 ${signals.slice(0,3).map(entry).join('')}
 ${signals.length>3?`<details><summary>More evidence (${signals.length-3})</summary>${signals.slice(3).map(entry).join('')}</details>`:''}
 <small>Indexed evidence only. Unsupported commands may be missing.</small></section>`;
}
function sidebar(e){
 const rows=[['Provider',e.provider],['Namespace',e.namespace],['Session',e.native],['Worker',e.worker],['Repository',e.repo||'Unresolved'],['Worktree',e.worktree||'Unresolved'],['Recorded cwd',e.cwd],['Source',e.path],['Position','Byte '+e.byte+' · block '+e.block],['Reference',e.ref]];
 return actionPanel(e)+activityPanel(e)+`<section><div class="sectionTitle"><h2>Connections</h2>${btn('view:graph','Graph','graph','link row')}</div>
 ${trace.links.length?`<details open><summary>Session links (${trace.links.length})</summary>${trace.links.map(card).join('')}</details>`:'<small>No relationship evidence in indexed sources.</small>'}</section>
 <section><h2>Event source</h2><dl>${rows.filter(r=>r[1]).map(([a,b])=>`<dt>${a}</dt><dd>${esc(b)}</dd>`).join('')}</dl>${item('copy','Copy reference')}</section>
 <section><small>Assistant messages are statements. Tool outcomes describe recorded results only. Deployment remains unverified.</small></section>`;
}
function graph(e){
 const link=trace.links[state.edge];
 const top=head('Session graph',`<span class="legend"></span> Recorded <span class="legend inferred"></span> Ambiguous or unavailable`,btn('view:timeline','Timeline','timeline'));
 if(!link)return top+empty('No relationship evidence in indexed sources');
 const proof=link.evidence;
 const explanation=link.type==='worker'?`Agent ${esc(proof.agent)} · ${link.candidates} candidate pairing(s). ${link.layout_agrees?'Worker directory matches this coordinator. This is supporting evidence only.':''}`:
 `Recorded ${link.type} ID · ${esc(proof.native)}<br>Header · ${esc(proof.source)} · byte ${proof.byte??'unknown'}${proof.boundary!=null?' · fork boundary '+proof.boundary:''}`;
 return top+`<div class="panel graphInfo"><div class="sectionTitle"><h2>${relation(link)} · ${link.peer?title(link.peer):'Missing target'}</h2>${tag(link.basis,link.basis==='observed'?'teal':'amber')}</div>
 <p>${explanation}</p><div class="row wrap">${link.peer?.anchor?btn('open:'+link.peer.anchor,'Open timeline','timeline','btn primary')+btn('explore:'+link.peer.anchor,'Explore','graph')+btn('pair:'+link.peer.anchor,'Compare pair','compare'):''}
 ${(proof.refs||[]).map(r=>item('open:'+r,'Delegation result · '+short(r))).join('')}</div></div>
 <div class="network"><div class="origin">${provider(e)}<h2>${title(e)}</h2><code>${short(e.session)}</code></div>
 <div class="children">${trace.links.map((l,i)=>`<div class="connection"><div class="wire ${l.basis==='observed'?'':'dashed'}">${tag(relation(l))}</div>${card(l,i)}</div>`).join('')}</div></div>`;
}

function investigation(){
 const top=head('Investigation track','Discussion evidence · times in UTC',btn('view:timeline','Timeline','timeline'));
 if(state.inferred){
  const source=current();
  return top+`<div class="panel graphInfo"><h2>Related to ${title(source)}</h2>
  <p>${kind(source)} · ${day(source)} ${time(source)} · ${item('open:'+source.ref,short(source.ref))}</p>
  <p>Inferred across all indexed sources. Shared text may be inherited. Commit-like strings have not been verified in Git. ${item('view:graph','Check recorded links')}</p></div>`+
  (state.inferred.length?state.inferred.map(r=>`<section class="panel"><div class="sectionTitle wrap">${provider(r)}<strong>${title(r)}</strong>${tag('Inferred · '+r.score,'purple')}</div>
  <p>${esc(r.snippet)}</p>${r.reasons.map(reason=>`<div class="proof row wrap">${tag(reason.type)}<code class="grow">${esc(reason.value)}</code>
  ${item('open:'+reason.target_ref,'Open '+short(reason.target_ref)+' ↗')}</div>`).join('')}
  <div class="row wrap">${btn('pair:'+r.ref,'Compare pair','compare')}${item('open:'+r.ref,'Open timeline')}</div></section>`).join(''):
  empty('No matching evidence in indexed sources'));
 }
 const available=groups.map(g=>g[0]).filter(r=>r.evidence);
 if(!available.length)return top+`<section class="panel"><h2>Find the history of a change</h2>
 <p>Choose Workflow and describe the projects and actions, for example “compare shared backend branches, slice, port, review and push”. Include a project name to narrow the results.</p>
 ${btn('workflow','Describe a workflow','search','btn primary')}</section>`;
 const checked=available.filter(r=>selected.some(s=>s.session===r.session));
 const chosen=checked.length?checked:[available.find(r=>r.session===current()?.session)||available[0]];
 const events=chosen.flatMap(r=>r.evidence);
 if(chosen.length>1)events.sort((a,b)=>(a.timestamp||'~').localeCompare(b.timestamp||'~'));
 return top+`<section class="panel graphInfo"><div class="sectionTitle wrap"><h2>${chosen.length} of ${available.length} ranked sessions</h2>${tag('Git state unverified','amber')}</div>
 <p>${esc(queryText)}</p><small>Tick sessions to combine evidence on this page. Scores rank discussion matches, not completion. An instruction to avoid pushing also counts as a push mention.</small>
 <details><summary>How were these sessions found?</summary><p>Started from the indexed term <strong>${esc(available[0].pivot)}</strong>. Messages naming the subjects and multiple stages together rank higher, especially user requests and transfer steps. Searches for past sessions are excluded when recognised. A missing stage means no mention was found in the matched messages.</p></details></section>
 ${chosen.map(r=>`<section class="panel"><div class="sectionTitle wrap">${provider(r)}<strong>${title(r)}</strong>${tag('Score '+r.score,'teal')}</div>
 <p>${esc(r.subjects.join(' · '))} · ${esc(r.worktree||r.cwd||'Checkout unknown')} · ${esc(r.branch||'Branch unknown')}</p>
 <div class="row wrap">${r.stages.map(name=>tag(name,'teal')).join('')}</div>
 ${r.gaps.length?`<p>Not found in matching messages · ${esc(r.gaps.join(', '))}</p>`:''}
 <div class="row wrap">${item('open:'+r.ref,'Strongest event ↗')}${item('related:'+r.ref,'Find related sessions')}</div></section>`).join('')}
 <section class="panel"><h2>Selected evidence · ${events.length}</h2><p>${chosen.length>1?'UTC order · undated events last':'Source order'} · up to 16 messages per session</p>
 ${events.map(r=>`<div class="milestone"><div class="row wrap">${provider(r)}<time>${day(r)} ${time(r)}</time>
 <strong>${r.role==='user'?'User message':'Assistant statement'}</strong><code>${short(r.native)}</code></div>
 <div class="row wrap">${r.stages.map(name=>tag(name)).join('')}</div>
 <p>${esc(r.snippet)}</p>${item('open:'+r.ref,'Trace '+short(r.ref)+' ↗')} ${item('related:'+r.ref,'Related')}</div>`).join('')}</section>`;
}

function comparison(){
 const top=head('Compare sessions','Evidence around each selected reference · up to three sessions',btn('choose','Choose sessions','compare'));
 if(selected.length<2)return top+empty('Tick at least two sessions to compare');
 const rows=[['Anchor',()=>true],['Request',e=>e.role==='user'],['Assistant',e=>e.kind==='message'&&e.role==='assistant'],['Tool call',e=>e.kind==='call'],['Tool result',e=>e.kind==='result']];
 return top+`<div class="gridwrap"><table aria-label="Selected evidence"><thead><tr><th>Evidence</th>${selected.map((e,i)=>`<th><div class="sectionTitle">${provider(e)}${ib('remove:'+i,'Remove session','x')}</div>${title(e)}<br><small>${day(e)} · ${esc(e.branch||'Branch unknown')}</small></th>`).join('')}</tr></thead>
 <tbody>${rows.map(([name,predicate])=>`<tr><th scope="row">${name}</th>${selected.map(s=>{
 const e=s.window?.find(predicate);
 return `<td>${e?`<button data-do="open:${e.ref}">${status(e)} ${esc(desc(e).slice(0,320))}${desc(e).length>320?'…':''}<span class="link">${short(e.ref)} ↗</span></button>`:tag('Outside window','amber')}</td>`;
 }).join('')}</tr>`).join('')}<tr><th>Deployment</th>${selected.map(()=>'<td>Unverified</td>').join('')}</tr></tbody></table>
 <p class="muted">Nearest event of each type within eight earlier and twelve later events. Proximity does not establish a tool pair. Open the timeline to inspect recorded pairings.</p></div>`;
}
function render(){
 tabs();results();
 const e=current();
 $('side').innerHTML=e&&state.view==='timeline'?sidebar(e):'';
 $('main').innerHTML=state.view==='track'?investigation():state.view==='compare'?comparison():!e?empty(validation||'No matching evidence in indexed sources'):state.view==='graph'?graph(e):timeline(e);
}
function locate(){
 $('main').scrollTop=0;$('side').scrollTop=0;
 const article=document.querySelector('article.selected');
 if(article)article.scrollIntoView({block:'nearest'});
}
function snapshot(){
 return {state:{...state},trace,selected:[...selected],scroll:$('main').scrollTop,left:$('results').scrollTop,
 right:$('side').scrollTop,horizontal:document.querySelector('.gridwrap')?.scrollLeft,focus:document.activeElement?.dataset.do};
}
function focus(action){
 const el=[...document.querySelectorAll('button[data-do]')].find(b=>b.dataset.do===action&&b.offsetWidth);
 el?.focus({preventScroll:true});
}
function back(){
 if(!historyStack.length)return;
 ++sequence;
 const old=historyStack.pop();state=old.state;selected=old.selected;trace=old.trace;
 render();$('main').scrollTop=old.scroll;$('results').scrollTop=old.left;$('side').scrollTop=old.right;
 if(old.horizontal)document.querySelector('.gridwrap').scrollLeft=old.horizontal;
 focus(old.focus);
}
function failed(n){
 if(n!==sequence)return;
 $('status').textContent='Local index unavailable';
 $('main').innerHTML=empty('Could not read the local index')+`<div class="panel">Check that the server is running and the index is available. ${btn('retry','Retry')}</div>`;
 notify('Unable to load evidence. Your filters are preserved.');
}
async function search(start=0){
 const n=++sequence;
 try{
  $('status').textContent='Searching…';
  const values=Object.fromEntries(filters.map(k=>[k,$(k).value]));
  const data=await request('search',{...values,offset:String(start)});
  if(n!==sequence)return;
  const grouped=new Map();
  for(const row of data.rows){
   if(!grouped.has(row.session))grouped.set(row.session,[]);
   grouped.get(row.session).push(row);
  }
  const ref=data.rows[0]?.anchor||data.rows[0]?.ref;
  const next=ref?await request('trace',{ref}):{rows:[],links:[]};
  if(n!==sequence)return;
  trace=next;groups=[...grouped.values()];offset=start;more=data.more;page=data.page;
  involvementOptions(data.counts,values.involvement);
  $('action').hidden=!data.actions;
  if(values.mode==='workflow'&&values.q.trim()!==queryText)selected=[];
  queryText=values.q.trim();validation=data.validation||'';historyStack=[];
  state={view:groups[0]?.[0].evidence?'track':'timeline',ref,pane:mobile()?'results':'main',edge:0,detail:null};
  render();$('results').scrollTop=0;locate();
 }catch{failed(n)}
}
async function navigate(ref,view='timeline',edge=0,pair=false,solo=false){
 const n=++sequence,prior=snapshot();
 try{
  let next=trace,choices=solo?[]:selected;
  if(view==='compare'){
   if(pair){
    const peer=await request('trace',{ref});
    if(!peer.rows.length)throw Error();
    choices=[current(),peer.rows.find(r=>r.ref===ref)];
   }
   choices=await Promise.all(choices.map(async s=>{
    const windowRows=(await request('trace',{ref:s.ref})).rows;
    const i=windowRows.findIndex(r=>r.ref===s.ref);
    if(i<0)throw Error();
    const ranked=windowRows.map((r,j)=>[Math.abs(i-j),r]).sort((a,b)=>a[0]-b[0]).map(x=>x[1]);
    return {...s,window:ranked};
   }));
   ref=state.ref;
  }else if(ref&&ref!==state.ref){
   next=await request('trace',{ref});
   if(!next.rows.length){notify('Event unavailable. Refresh the search.');return}
  }
  if(n!==sequence)return;
  historyStack.push(prior);if(historyStack.length>24)historyStack.shift();
  trace=next;selected=choices;
  state={ref,view,pane:'main',edge,detail:null};
  render();locate();focus(view==='timeline'?'event:'+ref:'back');
 }catch{failed(n)}
}
async function related(ref){
 const n=++sequence,prior=snapshot();
 try{
  $('status').textContent='Checking related messages…';
  notify('Finding related sessions…');
  const [next,data]=await Promise.all([ref===state.ref?trace:request('trace',{ref}),request('related',{ref})]);
  if(n!==sequence)return;
  $('notice').hidden=true;
  if(!next.rows.length){notify('Event unavailable. Refresh the search.');return}
  historyStack.push(prior);if(historyStack.length>24)historyStack.shift();
  trace=next;state={view:'track',ref,edge:0,pane:'main',detail:null,inferred:data.results};
  render();locate();focus('back');
 }catch{failed(n)}
}
function step(n){
 const m=hits()[0]?.evidence||hits();if(!m.length)return;
 const i=m.findIndex(r=>r.ref===state.ref);
 navigate(m[i<0?0:(i+n+m.length)%m.length].ref);
}
async function openHelp(){
 const guide=$('guide');
 guide.hidden=true;
 guide.open=false;
 $('help').showModal();
 $('help').scrollTop=0;
 let source;
 try{source=await request('guide')}catch{return}
 if(!source)return;
 const lines=source.split(/\r?\n/);
 const title=lines.findIndex(line=>line.startsWith('# '));
 if(title<0)return;
 guide.querySelector('summary').textContent='Walkthrough · '+lines[title].slice(2);
 // Escape the private text first. Only viewer routes can become links.
 const inline=line=>esc(line)
  .replace(/\*\*([^*]+)\*\*/g,'<strong>$1</strong>')
  .replace(/`([^`]+)`/g,'<code>$1</code>')
  .replace(/\[([^\]]+)\]\(http:\/\/127\.0\.0\.1:8731\/(#(?:brief|follow-ups|workflow=[\w+%-]+))\)/g,
   '<a href="/$2" target="_blank" rel="noopener">$1 ↗</a>');
 guide.querySelector('article').innerHTML=lines.slice(title+1).map(line=>{
  if(!line.trim()||line.startsWith('|---'))return '';
  if(line.startsWith('## '))return '<h3>'+inline(line.slice(3))+'</h3>';
  if(line.startsWith('|')){
   const [,label,meaning]=line.split('|');
   return '<p><strong>'+esc(label)+'</strong> · '+esc(meaning)+'</p>';
  }
  return '<p>'+inline(line)+'</p>';
 }).join('');
 guide.hidden=false;
}
function dispatch(action){
 const [op,key]=action.split(':');
 switch(op){
 case 'help':openHelp();break;
 case 'close':$('help').close();break;
 case 'back':back();break;
 case 'retry':init();break;
 case 'reset':clearTimeout(delayed);for(const k of filters)$(k).value=k==='mode'?'phrase':'';search();$('q').focus();break;
 case 'page':search(offset+(key==='next'?page:-page));break;
 case 'pane':state.pane=key;tabs();if(key==='main')locate();focus(action);break;
 case 'view':navigate(state.ref,key);break;
 case 'open':navigate(key);break;
 case 'track':navigate(key,'track',0,false,true);break;
 case 'related':related(key);break;
 case 'workflow':$('mode').value='workflow';$('q').focus();$('q').select();break;
 case 'explore':navigate(key,'graph');break;
 case 'pair':navigate(key,'compare',0,true);break;
 case 'choose':state.pane='results';tabs();$('results').querySelector('input')?.focus();break;
 case 'remove':selected.splice(+key,1);render();focus('choose');break;
 case 'prev':step(-1);break;
 case 'next':step(1);break;
 case 'edge':
  if(state.view!=='graph')navigate(state.ref,'graph',+key);
  else{state.edge=+key;render();$('main').scrollTop=0;focus(action)}
  break;
 case 'event':
  state.ref=key;state.detail=state.detail===key?null:key;render();focus(action);
  document.querySelector('article.selected')?.scrollIntoView({block:'nearest'});break;
 case 'copy':{
  const ref=state.ref;
  if(navigator.clipboard)navigator.clipboard.writeText(ref).then(()=>notify('Copied event reference'),()=>notify(ref));
  else notify(ref);
  break;
 }
 }
}
document.addEventListener('click',e=>{
 const git=e.target.closest('button[data-git]');
 if(git)return toggleGit(git);
 const b=e.target.closest('button[data-do]');
 if(b)dispatch(b.dataset.do);
});
document.addEventListener('change',e=>{
 const i=e.target.dataset.index;if(i===undefined)return;
 const group=groups[+i],first=group[0];
 if(e.target.checked&&selected.length>=3){e.target.checked=false;notify('Choose up to three sessions.');return}
 selected=e.target.checked?[...selected,current()?.session===first.session?current():first]:selected.filter(s=>s.session!==first.session);
 if(state.view==='compare')navigate(state.ref,'compare');
 else{if(state.view==='track'&&!state.inferred)render();else{tabs();results()}$('results').querySelector('[data-index="'+i+'"]')?.focus({preventScroll:true})}
});
for(const k of filters)$(k).addEventListener(k==='q'?'input':'change',()=>{
 if(k==='repo'){$('involvement').value='';$('action').value=''}
 if(['repo','involvement','action'].includes(k))selected=[];
 clearTimeout(delayed);++sequence;
 delayed=setTimeout(()=>search(),k==='q'?($('mode').value==='workflow'?550:240):0);
});
document.addEventListener('keydown',e=>{
 if($('help').open||$('reviews').open||$('generator').open)return;
 if(!$('brief').hidden){
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();$('browseIndex').click()}
  return;
 }
 if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();$('q').focus();$('q').select();return}
 if(e.altKey&&e.key==='ArrowLeft'&&historyStack.length){e.preventDefault();back();return}
 if(e.target===$('q')&&e.key==='Enter'){clearTimeout(delayed);search().then(()=>{if(current()){state.pane='main';tabs();locate();if(state.view==='track')$('main').focus();else focus('event:'+state.ref)}});return}
 if(e.target.matches('input,select')||e.ctrlKey||e.metaKey||e.altKey)return;
 if(e.key==='?')dispatch('help');
 if(state.view==='timeline'&&['j','k'].includes(e.key.toLowerCase()))step(e.key.toLowerCase()==='j'?1:-1);
});
async function init(){
 const n=++sequence;
 try{
  $('main').innerHTML=empty('Opening the local index…');
  const data=await request('options',{});
  if(n!==sequence)return;
  for(const k of ['provider','repo','branch']){
   const v=$(k).value;
   $(k).replaceChildren(new Option({provider:'All providers',repo:'All repositories',branch:'Primary branch'}[k],''),
    ...data[k].map(s=>{
     const option=new Option(k==='repo'&&data.repo.filter(r=>leaf(r)===leaf(s)).length===1?leaf(s):s,s);
     option.title=s;return option;
    }));
   $(k).value=v;
  }
  coverage=Object.entries(data.states).map(([k,v])=>v+' '+k).join(' · ')||'No sources indexed';
  if(data.pending)coverage+=' · '+data.pending+' awaiting metadata sync';
  $('coverage').textContent=coverage;
  const params=new URLSearchParams(location.hash.slice(1));
  const target=params.get('repo');
  if(target){
   const matches=data.repo.filter(r=>r===target||leaf(r)===target);
   if(matches.length===1){
    $('repo').value=matches[0];
    $('action').value=params.get('action')||'';
    const level=params.get('involvement');
    if([...Object.keys(levels),'primary'].includes(level))$('involvement').replaceChildren(new Option(level,level));
   }else notify('Repository unavailable or ambiguous. Showing all repositories.');
   history.replaceState(null,'',location.pathname+'#search');
  }
  await search();
 }catch{failed(n)}
}
function openWorkflow(){
 const term=hashWorkflow();
 if(!term)return;
 history.replaceState(null,'',location.pathname);
 clearTimeout(delayed);
 for(const key of filters)$(key).value='';
 $('mode').value='workflow';$('q').value=term;
 return true;
}
function openEvent(){
 const ref=new URLSearchParams(location.hash.slice(1)).get('event');
 if(!/^[a-f0-9]{64}$/.test(ref||''))return;
 history.replaceState(null,'',location.pathname);
 clearTimeout(delayed);
 return navigate(ref);
}
let initialSearch;
function showIndex(){
 $('app').classList.remove('opening','reading');
 $('brief').hidden=true;
 if(!initialSearch)initialSearch=init();
 return initialSearch;
}
function openIndexRoute(){
 if(initialSearch&&new URLSearchParams(location.hash.slice(1)).has('repo')){
  clearTimeout(delayed);
  for(const key of filters)$(key).value=key==='mode'?'phrase':'';
  selected=[];initialSearch=null;
 }
 const workflow=openWorkflow();
 const ready=initialSearch;
 showIndex().then(()=>{if(workflow){if(ready)search()}else openEvent()});
}
window.addEventListener('hashchange',()=>{if(location.hash!=='#brief')openIndexRoute()});
if(location.hash&&location.hash!=='#brief')openIndexRoute();
else setTimeout(()=>{if($('app').classList.contains('opening'))showIndex()},4000);
