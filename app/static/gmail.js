/* No mail content is interpreted as HTML or used to construct external destinations. */
async function loadGmailTracking() {
  const panel=$('gmail-tracking');
  try {
    const data=await api('/gmail/tracking');
    const when=stamp=>new Date(stamp).toLocaleString('en-IN',{dateStyle:'medium',timeStyle:'short',timeZone:'Asia/Kolkata'})+' IST';
    const jobs=new Map(data.jobs.map(j=>[j.job_id,j]));
    const title=j=>j.company+' · '+j.role+' · '+(j.submitted_on || 'Submission date missing');
    const pending=data.events.filter(e=>e.decision==='pending');
    const linked=data.events.filter(e=>e.job_id);
    panel.replaceChildren(node('h2','Gmail application updates'),
      node('p',data.last_sync?'Last Gmail check · '+when(data.last_sync):'No Gmail check recorded yet.'),
      node('p',pending.length+' awaiting review · '+linked.length+' linked messages · '+jobs.size+' tracked applications'),
      node('p','Refresh reloads saved updates. Ask Codex to check connected Gmail for new replies. No email is sent.','muted'));
    const openMail=e=>{
      const link=node('a','Open original in Gmail ↗');
      link.href='https://mail.google.com/mail/u/0/#all/'+encodeURIComponent(e.message_id);
      link.target='_blank';link.rel='noopener noreferrer';
      return link;
    };
    for(const e of pending) {
      const box=node('div',undefined,'match-card');
      box.append(node('strong',e.kind+' · '+e.domain),node('p',when(e.received_at)),openMail(e));
      const form=node('form'), select=node('select');
      select.append(option('','Select the verified application'));
      for(const id of e.candidates) if(jobs.has(id)) select.append(option(id,title(jobs.get(id))));
      const [label,verified]=checkField('I checked the original sender, job and outcome in Gmail');
      const confirm=node('button',e.suggested_status?'Link and record '+e.suggested_status:'Link message only');
      const dismiss=node('button','Dismiss without changing job','secondary');
      dismiss.type='button';confirm.type='button';
      const feedback=node('p','','error');
      const decide=choice=>action(form,async()=>{
        const job=jobs.get(select.value);
        if(choice==='confirm' && (!job || !verified.checked)) {
          feedback.textContent='Choose the exact job and confirm the original message first.';
          return;
        }
        try {
          await send('/gmail/events/'+encodeURIComponent(e.message_id)+'/review','POST',
            choice==='dismiss'?{action:choice}:{action:choice,job_id:job.job_id,expected_status:job.status,verified:true});
          await loadApplications();
        } catch(error) {feedback.textContent=error.message;}
      });
      confirm.onclick=()=>decide('confirm');dismiss.onclick=()=>decide('dismiss');
      form.append(labelled('Application',select),label,confirm,dismiss,feedback);
      if(e.kind==='offer')box.append(node('p','Recording an offer does not accept it.'));
      box.append(form);panel.append(box);
    }
    for(const job of jobs.values()) {
      const group=node('details'), events=linked.filter(e=>e.job_id===job.job_id);
      group.append(node('summary',job.company+' · '+job.role+' · '+job.status+' ('+events.length+')'));
      if(!job.submitted_on) group.append(node('p','The job has a tracking status but no saved submission date. Receipt dates are shown separately.'));
      if(!events.length)group.append(node('p','No matching Gmail evidence yet. The job status is unchanged.'));
      for(const e of events) {
        group.append(node('p',when(e.received_at)+' · '+e.kind+' · '+e.domain+' · '+e.decision),openMail(e));
      }
      panel.append(group);
    }
  } catch(error) {panel.replaceChildren(node('p','Gmail updates unavailable. '+error.message,'error'));}
}
