// Draft materials are private. Only the explicitly confirmed PDF becomes active.
async function showMasterDraft() {
  const host = $('master-draft');
  host.replaceChildren(node('p','Loading source files…'));
  const draft = await api('/master');
  host.replaceChildren(node('h2','Master résumé'));
  if (!draft.available) {
    host.append(node('p','Run scripts/resume_sources.py on your computer to index your résumé folder.'));
    return;
  }
  const {files,unique_documents,evidence,changes,duplicates} = draft.inventory;
  const errors = Object.keys(files).filter(name => files[name].error);
  const count = Object.keys(files).length;
  host.append(node('p', (count-errors.length)+' of '+count+' files read · '+unique_documents+
    ' distinct texts · '+duplicates.length+' duplicate groups','muted'));
  if (errors.length) host.append(node('p','Could not read '+errors.join(', '),'error'));
  const notes = node('details');
  notes.append(node('summary','Review notes and source changes'));
  for (const note of draft.review) notes.append(node('p',note));
  for (const [kind,names] of Object.entries(changes)) {
    if (names.length) notes.append(node('p',kind+' ('+names.length+') — '+names.join(', ')));
  }
  for (const group of duplicates) notes.append(node('p','Same text — '+group.join(', ')));
  host.append(notes);
  const details = node('details');
  details.append(node('summary','Search evidence across versions'));
  const search = node('input'), results = node('div'), recent = node('input');
  search.type = 'search';
  search.placeholder = 'Employer, skill, project or filename';
  recent.type = 'checkbox';
  const recentLabel = node('label');
  recentLabel.append(recent,document.createTextNode(' Only new text since the last changed scan'));
  function filter() {
    const term = search.value.trim().toLowerCase();
    const rows = evidence.filter(item => (!recent.checked || item.new) &&
      (item.text.toLowerCase().includes(term) || Object.keys(item.sources).some(s=>s.toLowerCase().includes(term))));
    results.replaceChildren(node('p',rows.length+' matching lines · showing up to 40','muted'));
    for (const row of rows.slice(0,40)) {
      const item = node('details');
      item.append(node('summary',row.text));
      for (const [name,line] of Object.entries(row.sources)) item.append(node('p',name+' · extracted line '+line,'muted'));
      results.append(item);
    }
  }
  search.oninput = recent.onchange = filter;
  details.append(labelled('Find supporting text',search),recentLabel,results);
  filter();
  host.append(details);
  const actions = node('p');
  if (draft.has_docx) {
    const word = node('a','Download Word draft');
    word.href = '/master/draft/docx';
    actions.append(word,document.createTextNode('   '));
  }
  host.append(actions);
  if (!draft.pdf_id) return;
  const pdf = node('a','Review PDF');
  pdf.href = '/master/draft/pdf?version='+draft.pdf_id;
  actions.append(pdf);
  if (draft.active_id === draft.pdf_id) {
    host.append(node('p','This PDF is active. New source files stay separate until you review an updated PDF.'));
    return;
  }
  const form = node('form'), confirm = node('input'), label = node('label');
  confirm.type = 'checkbox';
  confirm.required = true;
  label.append(confirm,document.createTextNode(' I reviewed this PDF and confirm that its content is accurate.'));
  form.append(node('p','Changing the master clears open job scores and retires old résumé proposals. Review each new job version before sending.'),label,node('button','Use reviewed PDF as master'));
  form.onsubmit = event => {
    event.preventDefault();
    action(form,async()=>{
      await send('/master/activate','POST',{pdf_id:draft.pdf_id,active_id:draft.active_id,confirmed:confirm.checked});
      await loadResumes();
      await showMasterDraft();
      await loadJobs();
      notice('Master résumé updated. Reassess open jobs against this version.');
    });
  };
  host.append(form);
}
