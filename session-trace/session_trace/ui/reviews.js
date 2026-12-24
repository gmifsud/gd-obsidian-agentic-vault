'use strict';
(()=>{
 const dialog=$('reviews'),body=$('reviewBody'),message=$('reviewStatus');
 const when=t=>t?t.slice(0,16).replace('T',' ')+' UTC':'Unknown time';
 const label=x=>x.provider+' · '+x.native.slice(0,8)+' · '+when(x.timestamp);
 const source=(x,title)=>x?'<a target="_blank" rel="noopener" href="/#event='+esc(x.ref)+'">'+esc(title)+' ↗</a> <small>'+esc(label(x))+' · '+esc(x.state)+'</small>':'<strong>Source unavailable</strong>';
 const options=values=>values.map(([value,text])=>'<option value="'+esc(value)+'">'+esc(text)+'</option>').join('');
 const states=['pending','confirmed','resolved','superseded'];
 let items=[],filter='pending',generation=0,track='',mode='',version='',suggestion=null,watch=null;
 function card(x,expanded){
  const latest=x.history[0];
  const refs=new Map();
  if(suggestion?.id===x.id)refs.set(suggestion.ref,'Suggested report · '+suggestion.date);
  for(const r of [...x.hits,...x.history.map(d=>d.citation)])if(r)refs.set(r.ref,label(r));
  return `<details data-key="${x.id}" ${expanded?'open':''}>
   <summary><span class="pill ${latest.status==='pending'?'amber':'teal'}">${latest.status}</span>
   <span><small>${esc(x.track)}</small><b>${esc(x.title)}</b></span>
   <span class="muted">${x.hits.length}${x.more?'+':''} later session${x.hits.length===1?'':'s'}</span></summary>
   <section><p>${esc(latest.note)}</p>
   <div>${source(x.start,'Original event')}</div>
   ${latest.evidence?'<div>'+source(latest.citation,'Reviewed evidence')+'</div>':''}
   <h2>Later sessions</h2><p class="muted">Latest match per other session for ${esc(x.terms)}. Mentions can repeat earlier claims.</p>
   ${x.hits.map(r=>'<div class="lead">'+source(r,r.role+' · '+r.kind)+' <small> · '+r.matches+(r.matches===1?' match':' matches')+'</small> '+(r.timestamp>latest.stamp?tag('After review','purple'):'')+'<p>'+esc(r.excerpt)+'</p></div>').join('')||'<p>No later matches available in this index.</p>'}
   ${x.more?'<small>Showing the 12 most recent sessions.</small>':''}
   <h2>Decision history</h2>
   ${x.history.map(d=>`<div class="decision"><b>${d.status}</b> · ${when(d.stamp)}<p>${esc(d.note)}</p>${d.evidence?source(d.citation,'Citation'):''}</div>`).join('')}
   <form><input type="hidden" name="id" value="${x.id}"><input type="hidden" name="revision" value="${latest.revision}">
   <label>Decision<select name="status">${options(states.map(s=>[s,s==='pending'?'Pending · keep open or reopen':s[0].toUpperCase()+s.slice(1)]))}</select></label>
   <label>Later evidence<select name="evidence">${options([['','No citation · pending only'],...refs,['custom','Paste another event reference…']])}</select></label>
   <label hidden>Reference from Copy ref<input name="custom" pattern="[a-f0-9]{64}" maxlength="64"></label>
   <label>Why did the status change?<textarea name="note" required maxlength="600" rows="2"></textarea></label>
   <button class="btn primary">Save review</button></form></section></details>`;
 }
 function draw(expand){
  const shown=items.filter(x=>filter==='all'||x.history[0].status===filter);
  body.innerHTML=`<div class="row wrap"><select id="reviewFilter" aria-label="Filter decisions">${options([...states,'all'].map(s=>[s,s[0].toUpperCase()+s.slice(1)+' ('+items.filter(x=>s==='all'||x.history[0].status===s).length+')']))}</select>
   <button class="btn" id="reloadReviews">Refresh</button><span class="grow"></span>
   <button class="btn primary" id="newFinding" ${current()?.timestamp?'':'disabled'}>Track selected event</button></div>
   <div id="newForm"></div>${shown.map(x=>card(x,x.id===expand)).join('')||'<p>No findings in this view. Select a dated timeline event to start tracking.</p>'}`;
  $('reviewFilter').value=filter;
  $('reviewFilter').onchange=e=>{filter=e.target.value;draw();$('reviewFilter').focus()};
  $('reloadReviews').onclick=()=>load();
  $('newFinding').onclick=()=>{
   const r=current();
   if(!r?.timestamp)return;
   $('newForm').innerHTML=`<form><input type="hidden" name="origin" value="${esc(r.ref)}">${source(r,'Selected event')}
   <label>Investigation<input name="track" maxlength="80" required value="${esc(track||items[0]?.track||'')}"></label>
   <label>Pending work<input name="title" maxlength="140" required></label>
   <label>Search phrases · up to six, separated by commas<input name="terms" maxlength="180" required></label>
   <label>What would resolve this?<textarea name="note" required maxlength="600"></textarea></label>
   <div class="row"><button class="btn primary">Save pending</button><button type="button" class="btn" id="cancelNew">Cancel</button></div></form>`;
   $('cancelNew').onclick=()=>{$('newForm').replaceChildren()};
   $('newForm').querySelector('[name=title]').focus();
  };
  if(expand)body.querySelector('[data-key="'+expand+'"]')?.scrollIntoView({block:'start'});
 }
 async function load(expand){
  const id=++generation;
  message.textContent='Checking later sessions…';
  try{
   const data=await request('findings');
   if(id!==generation)return;
   items=data.items;
   if(expand)filter=items.find(x=>x.id===expand)?.history[0].status||filter;
   message.textContent='Local reviews · '+(data.latest?'Latest indexed event '+when(data.latest):'Index read-only')+' · '+syncLabel();
   draw(expand);
  }catch{message.textContent='Could not load reviews. Check the viewer and local database.'}
 }
 body.onchange=e=>{
  if(e.target.name!=='evidence')return;
  const input=e.target.form.elements.custom;
  input.parentElement.hidden=e.target.value!=='custom';
  input.required=!input.parentElement.hidden;
  input.disabled=input.parentElement.hidden;
 };
 body.onsubmit=async e=>{
  e.preventDefault();
  const form=e.target,data=Object.fromEntries(new FormData(form));
  if(data.evidence==='custom')data.evidence=data.custom;
  delete data.custom;
  const button=form.querySelector('button');
  button.disabled=true;
  const error=document.createElement('p');
  error.role='alert';
  form.querySelector('[role=alert]')?.remove();
  try{
   const res=await fetch('/api/review',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
   if(!res.ok)throw Error(res.status===409?'Duplicate or stale review. Refresh and check the history.':res.status===400?'Check the fields. Closing requires a dated event from another session after the origin.':'Review unavailable. Refresh to check the history.');
   const saved=await res.json();
   $('briefHome').hidden=false;
   if(data.track&&brief.hidden){track=data.track;mode=''}
   filter=data.status||'pending';
   await load(saved.id);
  }catch(err){error.textContent=err.message;form.append(error);button.disabled=false}
 };
 function open(expand){if(!dialog.open)dialog.showModal();load(expand)}
 $('follow').hidden=false;
 $('follow').onclick=()=>open();
 $('dismiss').onclick=()=>dialog.close();
 function route(){if(location.hash==='#follow-ups')open()}
 dialog.onclose=()=>{if(location.hash==='#follow-ups')history.replaceState(null,'',location.pathname)};
 window.addEventListener('hashchange',route);
 route();
 const brief=$('brief');
 let briefVersion=0;
 let lastContent='';
 function syncLabel(){
  if(!watch)return 'Following local index changes · No scanner in this viewer';
  if(watch.state==='retrying')return 'Sync failed · Retrying in one minute';
  if(!watch.checked)return 'Checking session folders…';
  return 'Auto-sync · Last checked '+when(watch.checked);
 }
 const reviewLink=(id,title)=>`<button class="link" data-review="${Number(id)}">${esc(title)} →</button>`;
 function renderBrief({case:c,findings,tracks,authored,localStory}){
  track=c.track;
  const updates=findings.filter(x=>x.update);
  const change=x=>x.update?`<details class="report"><summary>${tag(x.update.status,'purple')} ${esc(x.update.date)}</summary>
    <p>${esc(x.update.text)}</p><a target="_blank" rel="noopener" href="/#event=${esc(x.update.ref)}">Read later session ↗</a></details>`:'';
  const active=findings.filter(x=>['pending','confirmed'].includes(x.status));
  active.sort((a,b)=>Number(b.update?.status==='Reported resolved')-Number(a.update?.status==='Reported resolved'));
  const reviewed=findings.filter(x=>x.revision>(c.reviewRevision||1)&&x.available);
  const settled=findings.filter(x=>!active.includes(x));
  const action=x=>x.update?.status==='Reported resolved'?
   ['Verify reported resolution · '+x.title,'A later session reports this was done. Check its evidence and record your decision.']:
   x.revision===c.reviewRevision&&Array.isArray(c.actions[x.id])?c.actions[x.id]:[x.title,x.note];
  const commits=(c.commits||[]).filter(r=>/^https:\/\/[^\s]+$/.test(r.url))
   .map(r=>`<p><a href="${esc(r.url)}" target="_blank" rel="noreferrer">${esc(r.label)} ↗</a></p>`).join('');
  const next=active[0];
  const verified=authored&&!c.generated&&c.verifiedOn&&c.git;
  const row=x=>{
   const [title,note]=action(x);
   return `<div class="task"><div><h3>${esc(title)}</h3><p>${esc(note)}</p>
    ${x.available?'':tag('Check source availability','amber')}</div>
    ${change(x)}${reviewLink(x.id,x.status==='pending'?'Evidence':x.status)}</div>`;
  };
  brief.innerHTML=`<div class="paper">
   <div class="sectionTitle wrap"><span class="overline">Investigation brief　 /　 ${esc(c.date)}</span>
     <button id="browseIndex" class="btn">${icon('search')} Search sessions</button></div>
   <div class="row wrap briefControls"><select id="chooseBrief" aria-label="Investigation">${options(tracks.map(t=>[t,t]))}</select>
    ${localStory?'<button id="localStory" class="btn primary" aria-pressed="'+(mode==='story')+'">Local story</button>':''}
    ${authored&&mode!=='written'?'<button id="switchMode" class="btn">Show written brief</button>':''}
    ${localStory&&mode!=='automatic'?'<button id="extracts" class="btn">Session extracts</button>':''}
    <button class="btn" id="refreshBrief">Refresh</button></div>
   <div id="syncState" class="muted">${esc(syncLabel())}</div>
   ${localStory?'<div class="muted" role="status" id="storyStatus">Local story uses Qwen3 4B on this computer. Only selected evidence and reviews go to Ollama.</div>':''}
   <h1>${esc(c.track)}</h1>
   ${c.generated?'<p class="muted">Automatic brief · Local session extracts, not independently verified. '+c.sources.map((ref,i)=>'<a target="_blank" rel="noopener" href="/#event='+esc(ref)+'">Source '+(i+1)+' ↗</a>').join(' · ')+'</p>':''}
   ${updates.length||reviewed.length?`<section class="updates" aria-live="polite"><h2>What changed since the original brief</h2>
    <p id="latestText"></p>
    ${updates.map(x=>`<div>${esc(x.title)} · ${esc(x.update.status)} · <a target="_blank" rel="noopener" href="/#event=${esc(x.update.ref)}">Check session ↗</a></div>`).join('')}
    ${reviewed.filter(x=>!x.update).map(x=>`<div>${esc(x.title)} · ${reviewLink(x.id,x.status)}</div>`).join('')}
    </section>`:''}
   <div class="briefGrid">
    <div>
     ${verified?`<div class="overline">Local Git checked · ${esc(c.verifiedOn)}</div>
      <h2>${esc(c.headline)}</h2><p>${esc(c.delivery)}</p>
      <details><summary>Published branches and commits</summary><p>${esc(c.git)}</p>${commits}</details>`:
      `<h2 id="storyHeadline">${esc(c.headline)}</h2><p id="deliveryText">${esc(c.delivery)}</p>`}
    </div>
    <section class="resume"><div class="overline">Resume here</div>
    ${next?`<h2>${esc(action(next)[0])}</h2><p>${esc(action(next)[1])}</p>${change(next)}${reviewLink(next.id,'Review evidence')}`:'<h2>No open findings tracked</h2>'}</section>
   </div>
   <div class="briefGrid lower">
    <div>
     <section><h2>${c.generated?'Original request':'Why we did this'}</h2><p id="objectiveText">${esc(c.objective)}</p></section>
     <section><h2>${c.generated?'Reported checks':'Did the fixes pass?'}</h2>
      ${verified?`<p>${esc(c.quality)}</p><details><summary>Test results and scope</summary><p>${esc(c.checks)}</p></details>`:
       `<p id="qualityText">${esc(c.quality)}</p>`}
      ${findings.some(x=>x.id===c.qualityId)?reviewLink(c.qualityId,'Review test evidence'):''}</section>
     ${verified?`<section><h2>What remains unresolved</h2><p>${esc(c.pending)}</p></section>
      ${mode==='story'?'<details><summary id="storyHeadline">Earlier session reports</summary><p id="deliveryText"></p><p id="qualityText"></p></details>':''}`:''}
     <section><h2>${verified?'Earlier session evidence':'What happened'}</h2>
      ${c.timeline.map(s=>`<details><summary><time>${esc(s.date)}</time><strong>${esc(s.title)}</strong></summary>
        <p>${esc(s.text)}</p>${s.ref?`<a href="/#event=${esc(s.ref)}" target="_blank" rel="noopener">Open session ↗</a>`:'Source unavailable'}</details>`).join('')}
      ${c.git&&!verified?`<details><summary><time>Git</time><strong>Published branches and commits</strong></summary><p>${esc(c.git)}</p>${commits}</details>`:''}
     </section>
    </div>
    <section class="decisions"><div class="sectionTitle"><h2>Other findings</h2>${tag(active.length+' open in total','amber')}</div>
     ${active.slice(1).map(row).join('')||'<p>No additional open findings.</p>'}
     ${settled.length?'<h2>Recorded outcomes</h2>'+settled.map(row).join(''):''}
    </section>
   </div>
   <p class="muted">Later reports refresh after index sync. Saved decisions control which items stay open.</p>
  </div>`;
  $('chooseBrief').value=track;
  $('chooseBrief').onchange=e=>{track=e.target.value;mode='';showBrief()};
  $('refreshBrief').onclick=showBrief;
  if($('switchMode'))$('switchMode').onclick=()=>{mode='written';showBrief()};
  if($('localStory'))$('localStory').onclick=()=>{mode='story';showBrief()};
  if($('extracts'))$('extracts').onclick=()=>{mode='automatic';showBrief()};
  brief.onclick=e=>{
   const button=e.target.closest('[data-review]');
   if(!button)return;
   const id=Number(button.dataset.review),x=findings.find(r=>r.id===id);
   suggestion=x?.update?{id,...x.update}:null;
   open(id);
  };
  $('browseIndex').onclick=()=>{
   ++briefVersion;
   history.replaceState(null,'',location.pathname+'#search');
   showIndex().then(()=>$('q').focus());
  };
 }
 async function narrate(id){
  const status=$('storyStatus');
  status.textContent='Writing locally with Qwen3 4B… The original brief stays available below.';
  try{
   const response=await fetch('/api/story',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({track,version})});
   if(id!==briefVersion)return;
   if(response.status===409){showBrief();return}
   if(!response.ok)throw Error();
   const result=await response.json();
   if(id!==briefVersion)return;
   if(result.error){
    const messages={offline:'Ollama is unavailable.',busy:'Another brief is being written. Try Refresh.',
     missing:'Qwen3 4B is unavailable.',insufficient:'No usable evidence.',invalid:'The draft failed validation.'};
    status.textContent=messages[result.error]+' Showing the original brief.';
    return;
   }
   for(const [key,section] of Object.entries(result.sections)){
    const target=$(key+'Text');
    if(!target)continue;
    target.textContent=section.text;
    const sources=section.sources.map((s,i)=>s.ref?
     '<a href="/#event='+esc(s.ref)+'" target="_blank" rel="noopener">Session '+(i+1)+' ↗</a>':
     reviewLink(s.id,'Review '+(i+1)));
    target.insertAdjacentHTML('afterend','<details class="storySources"><summary>Local draft · View sources</summary><div class="row wrap">'+sources.join(' ')+'</div></details>');
   }
   if(result.sections.delivery&&$('storyHeadline')?.tagName==='H2')$('storyHeadline').textContent='How the work progressed';
   status.textContent='Qwen3 4B · Generated on this computer. Check the linked sources. Sections without a local draft label retain their original wording.';
  }catch{if(id===briefVersion)status.textContent='Local generation unavailable. Showing the original brief.'}
 }
 async function showBrief(background=false){
  const id=++briefVersion;
  try{
   const data=await request('brief',{track,mode});
   if(id!==briefVersion)return;
   if(!data){$('briefHome').hidden=true;showIndex();return}
   watch=data.watch;
   version=data.version;
   if(!mode)mode=data.localStory?'story':data.authored?'written':'automatic';
   if(mode==='story'&&!data.localStory)mode=data.authored?'written':'automatic';
   const content=JSON.stringify([mode,data.case,data.findings,data.tracks]);
   if(background===true&&content===lastContent&&$('brief').querySelector('.storySources'))return;
   lastContent=content;
   renderBrief(data);
   history.replaceState({track,mode},'',location.href);
   $('app').classList.remove('opening');
   $('app').classList.add('reading');
   brief.hidden=false;
   $('briefHome').hidden=false;
   if(mode==='story'&&data.localStory)narrate(id);
  }catch{if(id===briefVersion){track='';mode='';showIndex();notify('Brief unavailable. Showing session search.')}}
 }
 $('briefHome').onclick=()=>{history.replaceState(null,'',location.pathname+'#brief');showBrief()};
 dialog.addEventListener('close',()=>{suggestion=null;if(!brief.hidden)showBrief()});
 const generator=$('generator');
 let pins=[];
 document.addEventListener('click',e=>{
  if(!e.target.closest('#generateBrief'))return;
  pins=selected.length?[...selected]:[current()].filter(Boolean);
  if(!pins.length){notify('Select a dated session first.');return}
  $('generateScope').textContent=(selected.length?'Selected sessions':'Current session')+' · '+pins.map(x=>label(x)).join(', ');
  $('trackName').value=queryText.slice(0,80);
  $('useStory').checked=true;
  $('localChoice').hidden=true;
  request('brief-version').then(r=>{$('localChoice').hidden=!r.localStory}).catch(()=>{});
  $('generateError').textContent='';
  generator.showModal();
  $('trackName').focus();
 });
 $('cancelGenerate').onclick=()=>generator.close();
 $('generateForm').onsubmit=async e=>{
  e.preventDefault();
  const submit=e.target.querySelector('button');
  submit.disabled=true;
  try{
   const res=await fetch('/api/generate',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({track:$('trackName').value,refs:pins.map(x=>x.ref).join(',')})});
   if(!res.ok)throw Error(res.status===409?'That name belongs to another investigation. Choose a different name.':'Check the name and select dated sessions.');
   track=(await res.json()).track;mode=$('useStory').checked?'story':'automatic';
   generator.close();
   history.replaceState(null,'',location.pathname+'#brief');
   await showBrief();
  }catch(err){$('generateError').textContent=err.message}
  finally{submit.disabled=false}
 };
 async function checkUpdates(){
  if(brief.hidden||document.hidden||dialog.open||!version)return;
  const id=briefVersion;
  try{
   const data=await request('brief-version');
   if(id!==briefVersion||dialog.open)return;
   watch=data.watch;
   if($('syncState'))$('syncState').textContent=syncLabel();
   if(version!==data.version)await showBrief(true);
  }catch{notify('Could not check for new evidence. Refresh to retry.')}
 }
 document.addEventListener('visibilitychange',checkUpdates);
 setInterval(checkUpdates,10000);
 window.addEventListener('hashchange',()=>{if(location.hash==='#brief')showBrief();else ++briefVersion});
 if($('app').classList.contains('opening')){
  track=history.state?.track||'';
  mode='';
  showBrief();
 }
 else $('briefHome').hidden=false;
})();
