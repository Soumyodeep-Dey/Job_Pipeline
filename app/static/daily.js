/* Local preflight only. Opening a row never saves answers or enables the sender. */
let planVersion = 0;
const planActions = {
  'requirements-review': 'Check requirements', 'job-decision': 'Review job decision',
  'tailored-review': 'Review résumé', 'application-preparation': 'Check documents',
  profile: 'Check profile', automation: 'Inspect sender', detail: 'Open job', resumes: 'Check master'
};
async function openPlanItem(item) {
  const step = item.next_step;
  if (['profile','automation','resumes'].includes(step)) {
    show(step);
    if (step === 'automation') {
      const target = item.state === 'questions' ? 'application-questions' : 'dispatch-control';
      ($(target) || $('automation-view')).scrollIntoView();
    }
    return;
  }
  const job = await api('/dashboard/jobs/'+encodeURIComponent(item.job_id));
  await openJob(job);
  if (selected?.job_id === job.job_id) ($(step) || $('detail')).scrollIntoView({block:'start'});
}

async function loadDailyPlan() {
  const version = ++planVersion;
  const panel = $('daily-content');
  try {
    const data = await api('/dispatch/plan');
    if (version !== planVersion) return;
    const s = data.schedule;
    const summary = node('div',undefined,'daily-counts');
    for (const [value, title] of [[s.remaining,'Slots left'],[data.ready,'Locally ready'],
      [data.eligible_now,'Can proceed now'],[data.items.length-data.ready,'Need attention']]) {
      const cell=node('div');
      cell.append(node('strong',String(value)), node('span',title));
      summary.append(cell);
    }
    const status = !data.enabled ? 'Sender paused' : !s.window_open ? 'Waiting for 9 AM IST' :
      !s.remaining ? 'Daily limit reached' : 'Sender enabled';
    const stamp = new Date(data.checked_at).toLocaleTimeString('en-IN',{timeZone:'Asia/Kolkata',hour:'2-digit',minute:'2-digit'});
    const meta = node('p',status+' · '+s.date+' · '+stamp+' IST · '+s.used+' of '+s.daily_limit+' slots used');
    const info = node('p','All open India target roles, independent of filters. Slots are a limit. Live postings and employer forms still need verification. Checking here never sends anything.','muted');
    panel.replaceChildren(summary,meta,info);
    if (!data.items.length) {
      panel.append(node('p',data.targets.length?'No open India jobs match your target roles yet.':'Choose target roles in Background tasks.'));
      return;
    }
    const list=node('div',undefined,'daily-list');
    const labels={review:'Needs review',assisted:'Assisted only',questions:'Answers needed',hold:'Attempt on hold',ready:'Ready for live checks'};
    const items=[...data.items].sort((a,b)=>(a.position??Infinity)-(b.position??Infinity));
    for(const item of items) {
      const row=node('div',undefined,'daily-row'), details=node('div');
      const label=item.position!==null && item.position>s.remaining?'Beyond today’s limit':labels[item.state];
      details.append(node('strong',item.company+' · '+item.role), node('small',label));
      if(item.state==='review' && item.blockers.length) details.append(node('p',item.blockers[0],'muted'));
      if(item.blockers.length) {
        const why=node('details'), points=node('ul');
        why.append(node('summary','View checks ('+item.blockers.length+')'));
        item.blockers.forEach(reason=>points.append(node('li',reason)));
        why.append(points);details.append(why);
      }
      const go=node('button',item.state==='questions'?'Answer questions':planActions[item.next_step],'secondary');
      go.type='button';
      go.onclick=()=>action(go,()=>openPlanItem(item));
      row.append(details,go);list.append(row);
    }
    panel.append(list);
  } catch(error) {
    if(version===planVersion) panel.replaceChildren(node('p','Daily checks unavailable. '+error.message,'error'));
  }
}
