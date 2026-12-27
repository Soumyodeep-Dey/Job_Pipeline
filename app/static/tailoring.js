/* Render evidence as text, including untrusted words from the posting. */
function matchCard(match, info) {
  const card=node('section',undefined,'match-card');
  card.append(node('small',match.reviewed?'Reviewed requirements':'Estimated from the posting','eyebrow'),
    node('h3',info.priority),node('p','Skill coverage uses your active master. Verify the conditions separately.'));
  if(!match.master_id) card.append(node('p','Import a master résumé to compare skills.','error'));
  for(const [label,group] of [['Required',match.required_coverage],['Preferred',match.preferred_coverage]]) {
    const count=group.matched.length+group.missing.length;
    if(!count) {
      card.append(node('p',label+' skills unknown'));
      continue;
    }
    const line=node('div',undefined,'skill-group');
    line.append(node('strong',label+(group.percent==null?'':' · '+group.matched.length+'/'+count+' ('+group.percent+'%)')));
    if(group.matched.length) line.append(node('p','Found · '+group.matched.join(', ')));
    if(group.missing.length) line.append(node('p',(match.master_id?'No evidence · ':'To check · ')+group.missing.join(', ')));
    card.append(line);
  }
  for(const group of match.alternatives) {
    card.append(node('p','Check alternatives · '+group.quote),
      node('small','Master evidence · '+(group.supported.join(', ') || 'none found')+' · excluded from required score'));
  }
  if(match.unresolved.length) {
    const more=node('details');
    more.append(node('summary','Conditions to verify ('+match.unresolved.length+')'));
    for(const issue of match.unresolved) more.append(node('p',issue));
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
async function renderResumeReview(job, panel, version) {
  const path=`/jobs/${encodeURIComponent(job.job_id)}/resume-proposals`;
  const history=await api(path);
  if(version!==detailVersion) return;
  const current=history[0], section=node('section',undefined,'card');
  section.id='tailored-review';
  section.append(node('h2','Review job-specific résumé'),node('p','Check the requirements and every line of this version. Approval can enable automatic submission when all other checks pass.'));
  if(['Applied','Interview','Offer','Withdrawn'].includes(job.status)) {
    section.append(node('p','Application history is preserved. New proposals are disabled for submitted jobs.'));
    if(current?.status==='approved') addDownloads(current);
    panel.append(section); return;
  }
  const select=node('select');
  resumes.forEach(r=>select.append(option(r.id,r.filename)));
  if(current && resumes.some(r=>r.id===current.master_id)) select.value=current.master_id;
  const create=node('button',current?'Create fresh proposal from master':'Create proposal from master','secondary');
  create.type='button';
  create.onclick=()=>action(create,async()=>{
    await send(path,'POST',{resume_id:select.value});
    notice('New proposal awaits your approval. Previous approval cannot be reused.'); await refreshJob(job);
  });
  section.append(labelled('Master résumé',select),create);
  if(!current) {panel.append(section); return;}
  section.append(node('h3',`Version ${current.id.slice(0,8)} · ${current.status}`));
  if(current.stale_reason) section.append(node('p',current.stale_reason,'error'));
  section.append(node('p',current.evidence.automatic_change));
  section.append(node('p',current.evidence.review_note,'muted'));
  if(!current.evidence.requirements.length) section.append(node('p','Required skills are unknown. Check the original posting before applying.'));
  for(const project of current.evidence.selected_projects || []) {
    const details=node('details');
    details.append(node('summary',project.title),node('p',project.terms.length?'Relevant terms · '+project.terms.join(', '):'Additional example from the master'),node('p',project.source));
    section.append(details);
  }
  const quotes=node('details');
  quotes.append(node('summary','Compare required and preferred skills with the master'));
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
    await send(path,'POST',{resume_id:current.master_id,edits:[...current.evidence.edits,edit]});
    notice('Revision saved. Review and approve the new version before exporting.');await refreshJob(job);
  });};
  if(!current.stale_reason) section.append(editForm);
  if(current.status==='pending' && !current.stale_reason) {
    const [label,confirmed]=checkField('I reviewed this exact version and confirm its claims are truthful and supported');section.append(label);
    const approve=node('button','Approve this résumé and create exports'), reject=node('button','Reject this version','secondary');
    approve.onclick=()=>action(approve,async()=>{
      if(!confirmed.checked)throw new Error('Review the proposed text and confirm its claims first.');
      await send(`${path}/${current.id}/review`,'POST',{decision:'approve',content_sha256:current.content_sha256,confirmed_truthful:true});
      notice('Exact version approved. The sender can now use this PDF when the job is ready.');await refreshJob(job);
    });
    reject.onclick=()=>action(reject,async()=>{await send(`${path}/${current.id}/review`,'POST',{decision:'reject',content_sha256:current.content_sha256});await refreshJob(job);});
    section.append(approve,reject);
  }
  if(current.status==='approved' && !current.stale_reason) addDownloads(current);
  const older=node('details');older.append(node('summary',`Version history (${history.length})`));
  history.forEach(p=>older.append(node('p',`${p.id.slice(0,8)} · ${p.status} · ${p.created_at}${p.reviewed_by?' · reviewed by '+p.reviewed_by:''}`)));section.append(older);
  panel.append(section);
  function addDownloads(proposal) {
    for(const format of ['pdf','docx']) {
      const link=node('a',`Download approved ${format.toUpperCase()}`);link.href=`${path}/${proposal.id}/export/${format}`;link.style.marginRight='1rem';section.append(link);
    }
  }
}
