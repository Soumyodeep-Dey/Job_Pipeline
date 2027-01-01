/* Render evidence as text, including untrusted words from the posting. */
function matchCard(match, info) {
  const card=node('section',undefined,'match-card');
  card.append(node('small',match.reviewed?'Reviewed requirements':'Estimated from the posting','eyebrow'),
    node('h3',info.priority),node('p','Skill coverage uses your active master. Verify the conditions separately.'));
  const coverage=match.evidence_coverage;
  if(coverage.percent!=null) {
    card.append(node('h3',coverage.supported+' of '+coverage.total+' supported · '+coverage.percent+'%'),
      node('p','Counts each required skill and each unresolved statement once. This is an evidence check, not a hiring probability.'));
  }
  if(!match.master_id) card.append(node('p','Import a master résumé to compare skills.','error'));
  for(const [label,group] of [['Required keywords only',match.required_coverage],['Preferred',match.preferred_coverage]]) {
    const count=group.matched.length+group.missing.length;
    if(!count) {
      card.append(node('p',label+' skills unknown'));
      continue;
    }
    const line=node('div',undefined,'skill-group');
    const percent=match.unresolved.length?'':' ('+group.percent+'%)';
    line.append(node('strong',label+(group.percent==null?'':' · '+group.matched.length+'/'+count+percent)));
    if(group.matched.length) line.append(node('p','Found · '+group.matched.join(', ')));
    if(group.missing.length) line.append(node('p',(match.master_id?'No evidence · ':'To check · ')+group.missing.join(', ')));
    card.append(line);
  }
  for(const group of match.alternatives) {
    card.append(node('p','Check alternatives · '+group.quote),
      node('small','Master evidence · '+(group.supported.join(', ') || 'none found')+' · excluded from required score'));
  }
  if(match.unresolved.length) {
    const more=node('details');more.open=true;
    more.append(node('summary','Conditions to verify ('+match.unresolved.length+')'));
    for(const hint of match.condition_hints) {
      more.append(node('p',hint.condition));
      const quotes=[...new Set(hint.evidence.map(r=>r.source_quote))];
      more.append(node('small',quotes.length?'Check this master evidence · '+quotes.join(' / '):'No direct skill evidence identified. Verify manually.','muted'));
    }
    card.append(more);
  }
  const nav=node('div',undefined,'review-links');
  for(const [id,text] of [['requirements-review','1. Check requirements'],['tailored-review','2. Review résumé']]) {
    const link=node('a',text);
    link.href='#'+id;
    link.onclick=e=>{ e.preventDefault(); $(id)?.scrollIntoView({block:'start'}); };
    nav.append(link);
  }
  card.append(nav);
  return card;
}
function showSources(container,match) {
  const list=node('details');
  list.append(node('summary','Check wording against the master'));
  for(const row of match.claim_sources || []) {
    list.append(node('strong',row.heading),node('p',row.claim),node('p','Source · '+row.source,'muted'));
  }
  if(match.omitted?.length) list.append(node('p','Left out of this draft · '+match.omitted.map(x=>x.split(' / ')[0]).join(', ')));
  if(match.edits?.length) list.append(node('p','Manual edits are separate. Verify each change against the original before approving.'));
  if(match.claim_sources?.length) container.append(list);
}
async function renderResumeReview(job, panel, version, dispatch) {
  const path=`/jobs/${encodeURIComponent(job.job_id)}/resume-proposals`;
  const history=await api(path);
  if(version!==detailVersion) return;
  const current=history[0], section=node('section',undefined,'card');
  section.id='tailored-review';
  section.append(node('h2','Review job-specific résumé'),node('p','Check the requirements and every line of this version. Approval can enable automatic submission when all other checks pass.'));
  if(['Applied','Interview','Offer','Withdrawn'].includes(job.status)) {
    section.append(node('p','Application history is preserved. New proposals are disabled for submitted jobs.'));
    if(current?.status==='approved') addDownloads(current);
    panel.append(section); return current;
  }
  const summary=node('div',undefined,'match-card');
  summary.append(node('strong','Before applying · '+job.company+' · '+job.role));
  summary.append(node('p','Job · '+job.status+'   |   Résumé · '+(current?.stale_reason?'needs review':current?.status || 'no draft')));
  const issues=node('ul');
  for(const blocker of dispatch.blockers || []) issues.append(node('li',blocker));
  summary.append(issues);
  const links=node('div',undefined,'review-links');
  for(const [id,title] of [['requirements-review','Requirements'],['job-decision','Job decision'],['application-preparation','Preparation checklist']]) {
    const link=node('a',title);
    link.href='#'+id;
    link.onclick=e=>{e.preventDefault();$(id)?.scrollIntoView({block:'start'});};
    links.append(link);
  }
  summary.append(links);
  section.append(summary);
  const preview=node('button','Preview tailored résumé','secondary'),box=node('div');
  preview.type='button';
  section.append(preview,box);
  preview.onclick=()=>action(preview,async()=>{
    box.replaceChildren(node('p','Checking wording and both export formats…'));
    try {
      const result=await api('/jobs/'+encodeURIComponent(job.job_id)+'/resume-preview');
      if(version!==detailVersion)return;
      const save=node('button','Save as pending résumé');
      box.replaceChildren(node('h3','Preview only · no changes saved'),
        node('p',result.original_words+' → '+result.words+' words · '+result.pages+' PDF page(s) · PDF and DOCX text checked'),
        node('p',result.changes.join(' ')),node('pre',result.content));
      showSources(box,result.match);
      box.append(node('p','Saving replaces the current draft. Changed wording requires your approval before sending.'),save);
      save.onclick=()=>action(save,async()=>{
        try {
          await send(path,'POST',{resume_id:result.master_id,preview_token:result.token});
          await refreshJob(job);
          if(selected?.job_id===job.job_id)$('tailored-review')?.scrollIntoView();
        } catch(error){box.append(node('p',error.message,'error'));}
      });
    } catch(error){box.replaceChildren(node('p',error.message,'error'));}
  });
  if(!current) {panel.append(section); return;}
  section.append(node('h3',`Version ${current.id.slice(0,8)} · ${current.status}`));
  if(current.stale_reason) section.append(node('p',current.stale_reason,'error'));
  showSources(section,current.evidence);
  if(current.evidence.version!=='focused-12.2') section.append(node('p','Earlier version. Preview the focused draft above before applying.','error'));
  section.append(node('p',current.evidence.automatic_change));
  section.append(node('p',current.evidence.review_note,'muted'));
  if(!current.evidence.requirements.length) section.append(node('p','Required skills are unknown. Check the original posting before applying.'));
  for(const project of current.evidence.selected_projects || []) {
    const details=node('details');
    details.append(node('summary',project.title),node('p',project.terms.length?'Relevant terms · '+project.terms.join(', '):'Additional example from the master'),node('p',project.source));
    section.append(details);
  }
  const quotes=node('details');
  quotes.append(node('summary','Skill evidence at draft creation'));
  for(const row of [...current.evidence.requirements,...(current.evidence.preferred || [])]) {
    const item=node('div',undefined,'card');
    item.append(node('strong',`${row.requirement}: ${row.supported?'text evidence found':'not supported'}`));
    if(row.source_quote) item.append(node('p',row.source_quote));
    if(current.evidence.preferred?.includes(row)) item.prepend(node('small','Preferred · '));
    quotes.append(item);
  }
  section.append(quotes);
  for(const [title,text] of [['Proposed final text',current.proposed],['Original master',current.original],['Before and after changes',current.diff || 'No wording changes']]) {
    const details=node('details');details.open=title==='Proposed final text';details.append(node('summary',title));
    const pre=node('pre',text);pre.style.whiteSpace='pre-wrap';pre.style.overflowWrap='anywhere';details.append(pre);section.append(details);
  }
  if(current.evidence.edits.length) section.append(jsonDetails('Edit reasons and source quotes',current.evidence.edits));
  const editForm=node('form');editForm.append(node('h3','Propose a wording revision'));
  const fields={};
  for(const [key,label] of [['before','Exact passage in proposed text'],['after','Replacement wording'],['source_quote','Supporting quote copied from original master'],['reason','Why this change helps this job']]) {
    const field=node('textarea');field.rows=2;field.required=true;field.maxLength=key==='reason'?1000:4000;fields[key]=field;editForm.append(labelled(label,field));
  }
  editForm.append(node('p','Evidence quotes are checked against the master. You must still verify that revised claims are actually supported. Revisions create a new pending version.','muted'),node('button','Save revision for review'));
  editForm.onsubmit=e=>{e.preventDefault();const edit=Object.fromEntries(Object.entries(fields).map(([k,v])=>[k,v.value]));action(editForm,async()=>{
    const result=await send(path,'POST',{resume_id:current.master_id,edits:[...current.evidence.edits,edit]});
    notice(result.status==='approved'?'Unchanged wording. Existing approval retained.':'Revision saved. Review and approve the new version before exporting.');await refreshJob(job);
  });};
  if(!current.stale_reason) section.append(editForm);
  if(current.status==='pending' && current.evidence.version==='focused-12.2' && !current.stale_reason) {
    const [label,confirmed]=checkField('I reviewed this exact version and confirm its claims are truthful and supported');section.append(label);
    const approve=node('button','Approve this résumé and create exports'), reject=node('button','Reject this version','secondary');
    const feedback=node('p','Tick the confirmation above before approving. Both downloads will appear here.');
    feedback.setAttribute('role','status');
    section.append(feedback);
    confirmed.onchange=()=>{
      feedback.className='';
      feedback.textContent=confirmed.checked?'Ready to create PDF and DOCX files.':'Tick the confirmation above before approving.';
    };
    approve.onclick=()=>action(approve,async()=>{
      if(!confirmed.checked) {
        feedback.className='error';
        feedback.textContent='Review the text and tick the confirmation box above to approve this version.';
        confirmed.focus();
        return;
      }
      feedback.className='';
      feedback.textContent='Creating PDF and DOCX files...';
      confirmed.disabled=reject.disabled=true;
      try {
        await send(`${path}/${current.id}/review`,'POST',{decision:'approve',content_sha256:current.content_sha256,confirmed_truthful:true});
      } catch(error) {
        confirmed.disabled=reject.disabled=false;
        feedback.className='error';
        feedback.textContent=error instanceof SyntaxError?'Could not verify the export. Refresh the workspace to check the saved version.':error.message;
        return;
      }
      if(version!==detailVersion) return;
      label.remove(); approve.remove(); reject.remove();
      feedback.textContent='Approved. PDF and DOCX are ready.';
      addDownloads(current);
      await refreshJob(job);
      if(selected?.job_id===job.job_id) $('tailored-review')?.querySelector('a')?.scrollIntoView({block:'center'});
    });
    reject.onclick=()=>action(reject,async()=>{await send(`${path}/${current.id}/review`,'POST',{decision:'reject',content_sha256:current.content_sha256});await refreshJob(job);});
    section.append(approve,reject);
  }
  if(current.status==='approved' && !current.stale_reason) addDownloads(current);
  const older=node('details');older.append(node('summary',`Version history (${history.length})`));
  history.forEach(p=>older.append(node('p',`${p.id.slice(0,8)} · ${p.status} · ${p.created_at}${p.reviewed_by?' · reviewed by '+p.reviewed_by:''}`)));section.append(older);
  panel.append(section);
  return current;
  function addDownloads(proposal) {
    section.append(node('p','Approved exports are ready. Download either file below. Application status is tracked separately.'));
    for(const format of ['pdf','docx']) {
      const link=node('a',`Download approved ${format.toUpperCase()}`);link.href=`${path}/${proposal.id}/export/${format}`;link.style.marginRight='1rem';section.append(link);
    }
  }
}
