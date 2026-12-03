'use strict';
// Client master record and case-specific INTERNAL answer drafts, never official PDF output.
const applicantRoot=id=>q()+'/clients/'+encodeURIComponent(id)+'/applicant';

async function renderApplicantCase(clientId){
 const clarifications=await api(q()+'/cases/'+encodeURIComponent(S.caseId)+'/timeline-clarifications');
 const historyCorrections=await api(q()+'/cases/'+encodeURIComponent(S.caseId)+'/timeline-clarifications/history-corrections');
 S.historyCorrections=historyCorrections.corrections;
 S.timelineClarifications=clarifications.requests;
 const supplemental=await api(q()+'/cases/'+encodeURIComponent(S.caseId)+'/repeatables/master-records');
 const [master,drafts,histories,evidence]=await Promise.all([
   api(applicantRoot(clientId)),api(q()+'/cases/'+encodeURIComponent(S.caseId)+'/answer-drafts'),
   api(q()+'/clients/'+encodeURIComponent(clientId)+'/histories'),
   api(q()+'/cases/'+encodeURIComponent(S.caseId)+'/history-evidence-review')]);
 if(S.timelineAudit&&S.timelineAudit.caseId===S.caseId){
   const previous=S.timelineAudit.data;
   const query='?start_date='+encodeURIComponent(previous.window_start)+
     '&end_date='+encodeURIComponent(previous.window_end);
   S.timelineAudit.data=await api(q()+'/cases/'+encodeURIComponent(S.caseId)+
     '/history-timeline-audit'+query);
 }
 S.applicantClientId=clientId;
 S.applicantMaster=master;
 S.applicantHistories=histories.records;
 S.applicantSupplemental=supplemental.records;
 let html='<div class="panel-body"><div class="warning-text">Development-only fictional data. Profile entries are not evidence verified and cannot be used as official IRCC form PDFs.</div>';
 const identity=master.profile?.identity||{};
 html+='<h3>Reusable applicant identity</h3>';
 for(const [name,key] of [['Given name','given_name'],['Family name','family_name'],
  ['Date of birth','date_of_birth'],['Citizenship','citizenship'],
  ['Passport number','passport_number'],['Passport expiry','passport_expiry'],
  ['Country of birth','country_of_birth']]){
   html+=keyValue(name,identity[key]);
 }
 html+='<p class="meta">Profile version: '+(master.profile?.version||'Not created')+'</p>';
 html+=btn('Edit identity profile','applicant:edit','primary smallbtn');
 html+='<h3>Family members</h3>';
 for(const person of master.family){
  html+='<div class="item-row"><div style="flex:1"><strong>'+h(person.given_name)+' '+h(person.family_name)+'</strong><div class="meta">'+h(person.relationship)+' · '+h(person.date_of_birth||'No DOB')+'</div></div>'+
    btn('Edit','applicant:family-edit:'+person.id,'smallbtn')+'</div>';
 }
 html+=btn('Add family member','applicant:family-add','smallbtn');
 html+='<h3>Address, education, employment and travel history</h3>';
 html+='<div class="callout">History entries are self-reported. Evidence checks do not verify a complete travel or residence timeline.</div>';
 for(const kind of ['address','education','employment','travel']){
  const entries=histories.records.filter(row=>row.kind===kind);
  html+='<h4>'+h(kind.charAt(0).toUpperCase()+kind.slice(1))+' ('+entries.length+')</h4>';
  for(const entry of entries){
   const summary=Object.entries(entry.details).filter(([key])=>!['start_date','end_date'].includes(key)).map(([key,val])=>h(key.replaceAll('_',' '))+': '+h(val)).join(' · ');
   const review=evidence.records.find(row=>row.record_id===entry.id);
   const discrepancies=(review?.fields||[]).filter(field=>field.status==='conflict_requires_review').length;
   html+='<div class="item-row"><div style="flex:1"><div class="item-title">'+h(entry.details.start_date)+' – '+h(entry.details.end_date||'present / not recorded')+'</div><div class="meta">'+summary+'</div><div class="meta">'+(discrepancies?discrepancies+' evidence discrepancy/discrepancies':'Not independently evidence-verified')+'</div></div><div class="push">'+btn('Link evidence','applicant:history-evidence:'+entry.id,'smallbtn')+' '+btn('Edit','applicant:history-edit:'+entry.id,'smallbtn')+'</div></div>';
  }
  html+=btn('Add '+kind,'applicant:history-add:'+kind,'smallbtn');
 }
 html+='<h3>Previous relationships and foreign residences</h3>';
 html+='<p class="meta">These are client-reported historical details, not verified official form fields. Only consultant-accepted entries are shown here.</p>';
 for(const kind of ['previous_relationship','foreign_residence']){
   const entries=supplemental.records.filter(r=>r.kind===kind);
   html+='<h4>'+h(kind.replaceAll('_',' '))+' ('+entries.length+')</h4>';
   for(const entry of entries){
     const summary=Object.entries(entry.details).map(([key,value])=>
       h(key.replaceAll('_',' '))+': '+h(value)).join(' · ');
     html+='<div class="item-row"><div style="flex:1"><div class="meta">'+summary+
       '</div><div class="meta">Unverified version '+h(entry.version)+'</div></div>'+btn('Link evidence','applicant:supplemental-evidence:'+entry.id,'smallbtn')+' '+btn('Correct record','applicant:supplemental-edit:'+entry.id,'smallbtn')+'</div>';
   }
 }
 html+='<h3>History timeline questions</h3>';
 html+='<p class="meta">Choose the date range for a manual review. This is not an IRCC-mandated lookback window. An unknown end date remains unresolved.</p>';
 html+= '<p>'+btn('Check selected timeline','applicant:timeline','smallbtn')+'</p>';
 if(S.timelineAudit&&S.timelineAudit.caseId===S.caseId){
   const audit=S.timelineAudit.data;
   html+='<div class="callout">'+audit.total_flags+' date question(s) from '+h(audit.window_start)+' to '+h(audit.window_end)+
     '. Dates and relevance need independent document review.</div>';
   for(const kind of ['address','employment','education']){
     const category=audit.categories[kind];
     html+='<h4>'+h(kind)+' · '+category.flags.length+' question(s)</h4>';
     for(const item of category.flags){
       html+='<div class="item-row"><div style="flex:1"><strong>'+h(item.type.replaceAll('_',' '))+'</strong>'+
       '<div class="meta">'+h(item.start_date||'')+(item.end_date?' to '+h(item.end_date):'')+
       (item.record_ids?.length?' · Record IDs: '+item.record_ids.map(h).join(', '):'')+
       '</div></div><div class="push">'+
       btn('Request clarification','applicant:clarify:'+kind+':'+item.flag_sha256,'smallbtn')+
       '</div></div>';
     }
     if(!category.flags.length)html+='<p class="meta">No mechanical date flags for this selected window. Not proof of a complete or verified history.</p>';
   }
 }
 html+='<h3>Client timeline clarifications</h3>';
 for(const request of clarifications.requests){
   html+='<div class="item-row" tabindex="-1" data-pulse-ref="'+h(request.id)+'"><div style="flex:1;min-width:0"><strong>'+h(request.kind)+
     ' · '+h(request.flag_type.replaceAll('_',' '))+'</strong>'+
     '<div class="meta">'+h(request.question)+'</div>'+
     '<div class="meta">Status: '+h(request.status.replaceAll('_',' '))+
     (request.reply?' · Client response: '+h(request.reply):'')+'</div></div>'+
     (request.decision==='reviewed'&&!historyCorrections.corrections.some(c=>c.request_id===request.id)
       ?'<div class="push">'+btn('Correct history','applicant:clarify-correct:'+request.id,'smallbtn')+'</div>':'')+
     (request.status==='awaiting_staff'?'<div class="push">'+
       btn('Reviewed','applicant:clarify-decision:'+request.id+':reviewed','smallbtn')+' '+
       btn('More information needed','applicant:clarify-decision:'+request.id+':needs_more_information','smallbtn')+
       '</div>':'')+'</div>';
 }
 html+='<h3>Linked history corrections</h3>';
 for(const item of historyCorrections.corrections){
   html+='<div class="item-row"><div style="flex:1"><strong>'+h(item.kind)+
     ' · '+h(item.operation)+'</strong><div class="meta">History record '+h(item.record_id)+
     ' · Version '+h(item.prior_version??'new')+' → '+h(item.new_version)+
     ' · '+h(item.correction_reason)+'</div></div></div>';
 }
 html+='<h3>Case-specific answer snapshots</h3><p class="meta">These snapshots preserve the source profile version. Every answer remains unverified until separately supported by source evidence and checked by staff.</p>';
 html+=btn('Create internal form-answer draft','applicant:draft','smallbtn');
 for(const draft of drafts){
   html+='<div class="item-row"><div style="flex:1"><strong>'+h(draft.form_code)+'</strong> · Profile version '+draft.profile_version+
   '<div class="meta">'+d(draft.created_at)+' · '+h(draft.status)+' · Missing fields: '+draft.unresolved_fields.length+'</div>'+
   '<div class="meta">'+Object.entries(draft.answers).map(([key,val])=>h(key)+': '+h(val)).join(' · ')+'</div></div></div>';
 }
 html+='</div>';
 return panel('Applicant and family · Internal answer drafts',html);
}

function applicantEdit(){
 const master=S.applicantMaster, current=master.profile?.identity||{};
 const fields=[['given_name','Given name','text'],['family_name','Family name','text'],
  ['date_of_birth','Date of birth','date'],['citizenship','Citizenship','text'],
  ['passport_number','Passport number','text'],['passport_expiry','Passport expiry','date'],
  ['country_of_birth','Country of birth','text']];
 const controls=fields.map(([key,label,type])=>fld(key,label,type,
  'value="'+h(current[key]||'')+'"')).join('');
 modal('<h2>Edit reusable applicant identity</h2><p>Only fictional records. Saving this profile does not verify evidence or update prior case snapshots.</p><form>'+
   controls+actions('Save profile')+'</form>',async form=>{
     const identity={};
     for(const [key] of fields){
       const value=form.elements.namedItem(key).value.trim();
       if(value)identity[key]=value;
     }
     const body={identity};
     if(master.profile)body.expected_version=master.profile.version;
     await api(applicantRoot(S.applicantClientId),{method:'PUT',body});
   });
}

function applicantFamily(existing){
 const fields='<div class="form-field"><label>Relationship</label><select name="relationship">'+
  ['spouse','common_law_partner','child','parent','sibling','other'].map(x=>'<option value="'+x+'"'+
  (existing?.relationship===x?' selected':'')+'>'+x.replaceAll('_',' ')+'</option>').join('')+
  '</select></div>'+fld('given_name','Given name','text','required maxlength="100" value="'+h(existing?.given_name||'')+'"')+
  fld('family_name','Family name','text','required maxlength="100" value="'+h(existing?.family_name||'')+'"')+
  fld('date_of_birth','Date of birth','date','value="'+h(existing?.date_of_birth||'')+'"')+
  fld('citizenship','Citizenship','text','maxlength="100" value="'+h(existing?.citizenship||'')+'"');
 modal('<h2>'+ (existing?'Edit':'Add') +' family member</h2><p>Fictional data only. All changes are attributed and version checked.</p><form>'+
   fields+actions(existing?'Save changes':'Add member')+'</form>',async form=>{
      const value=values(form);
      if(!value.date_of_birth)delete value.date_of_birth;
      if(!value.citizenship)delete value.citizenship;
      if(existing)value.expected_version=existing.version;
      await api(q()+'/clients/'+encodeURIComponent(S.applicantClientId)+'/family'+
        (existing?'/'+encodeURIComponent(existing.id):''),{
          method:existing?'PUT':'POST',body:value});
   });
}

async function applicantAction(action){
 if(action==='applicant:edit')return applicantEdit();
 if(action==='applicant:family-add')return applicantFamily(null);
 if(action.startsWith('applicant:family-edit:')){
   const id=action.split(':')[2];
   const person=S.applicantMaster?.family.find(row=>row.id===id);
   if(!person)return toast('Refresh the profile before editing');
   return applicantFamily(person);
 }
 if(action.startsWith('applicant:supplemental-edit:')){
   const existing=S.applicantSupplemental?.find(row=>row.id===action.split(':')[2]);
   if(!existing)return toast('Reload this profile');
   return applicantSupplementalEdit(existing);
 }
 if(action.startsWith('applicant:supplemental-evidence:')){
   const existing=S.applicantSupplemental?.find(row=>row.id===action.split(':')[2]);
   if(!existing)return toast('Reload this profile');
   return applicantSupplementalEvidence(existing);
 }
 if(action.startsWith('applicant:history-add:'))return applicantHistoryEditor(action.split(':')[2],null);
 if(action.startsWith('applicant:history-evidence:')){
  const existing=S.applicantHistories?.find(row=>row.id===action.split(':')[2]);
  if(!existing)return toast('Reload this profile');
  return applicantHistoryEvidence(existing);
 }
 if(action.startsWith('applicant:history-edit:')){
  const existing=S.applicantHistories?.find(row=>row.id===action.split(':')[2]);
  if(!existing)return toast('Reload this profile');
  return applicantHistoryEditor(existing.kind,existing);
 }
 if(action.startsWith('applicant:clarify:')){
   if(!S.timelineAudit||S.timelineAudit.caseId!==S.caseId)return toast('Run a current timeline audit first');
   const [, , kind, fingerprint]=action.split(':');
   const audit=S.timelineAudit.data;
   const flag=audit.categories[kind]?.flags.find(x=>x.flag_sha256===fingerprint);
   if(!flag)return toast('Refresh timeline and select a current finding');
   modal('<h2>Request client clarification</h2><p>The applicant can reply through their secure case portal. This does not edit or verify any history.</p><form>'+
     '<div class="form-field"><label>Question to applicant</label><textarea name="question" rows="4" required minlength="12" maxlength="600"></textarea></div>'+
     actions('Send clarification')+'</form>',async form=>{
       const question=form.elements.namedItem('question').value.trim();
       await api(q()+'/cases/'+encodeURIComponent(S.caseId)+'/timeline-clarifications',{
         method:'POST',body:{question,kind,flag_sha256:fingerprint,
           snapshot_sha256:audit.snapshot_sha256,
           start_date:audit.window_start,end_date:audit.window_end}});
       await render();return toast('Clarification requested from client');
   });return;
 }
 if(action.startsWith('applicant:clarify-decision:')){
   const [, , id, decision]=action.split(':');
   if(!confirm('Record a human review decision? This will not change applicant history or verify evidence.'))return;
   await api(q()+'/cases/'+encodeURIComponent(S.caseId)+
     '/timeline-clarifications/'+encodeURIComponent(id)+'/decide',{
       method:'POST',body:{decision}});
   await render();return toast('Review recorded; original history unchanged');
 }
 if(action.startsWith('applicant:clarify-correct:')){
   const requestId=action.split(':')[2];
   const request=S.timelineClarifications?.find(r=>r.id===requestId);
   if(!request||request.decision!=='reviewed')return toast('A reviewed client clarification is required');
   const kind=request.kind;
   const fields=applicantHistoryFields[kind];
   if(!fields)return toast('Unsupported correction type');
   const currentRecords=(S.applicantHistories||[]).filter(x=>x.kind===kind);
   let html='<h2>Link history correction to reviewed clarification</h2>'+
     '<p>This applies a new unverified history version. The original client explanation and prior record are retained.</p><form>'+
     '<div class="form-field"><label>Operation</label><select name="operation"><option value="create">Add missing period</option><option value="update">Correct flagged existing period</option></select></div>'+
     '<div class="form-field"><label>Existing record (for update)</label><select name="record_id"><option value="">New record</option>'+
     currentRecords.map(r=>'<option value="'+h(r.id)+'">'+h(r.details.start_date)+' / '+h(r.details.end_date||'unknown')+' · '+h(r.id)+'</option>').join('')+'</select></div>'+
     fld('start_date','Start date','date','required')+
     fld('end_date','End date','date','');
   for(const [name,label] of fields){
      if(name==='employment_status'){
       html+=selectField(name,label,['employed','self_employed','unemployed','student','other'].map(x=>[x,x.replaceAll('_',' ')]));
      }else{
       html+=fld(name,label,'text',(applicantHistoryRequired[kind].includes(name)?'required ':'')+'maxlength="160"');
      }
   }
   html+='<div class="form-field"><label>Reason for correction</label><textarea name="correction_reason" minlength="12" maxlength="600" required></textarea></div>'+
     actions('Apply versioned correction')+'</form>';
   modal(html,async form=>{
      const entries=values(form);
      const operation=entries.operation;
      const recordId=entries.record_id;
      const details={};
      for(const [name] of [['start_date'],['end_date'],...fields]){
        if(entries[name]?.trim())details[name]=entries[name].trim();
      }
      const payload={operation,details,correction_reason:entries.correction_reason.trim()};
      if(operation==='update'){
        const record=currentRecords.find(r=>r.id===recordId);
        if(!record)throw Error('Choose a current flagged history record for update');
        payload.record_id=record.id;
        payload.expected_version=record.version;
      }
      await api(q()+'/cases/'+encodeURIComponent(S.caseId)+'/timeline-clarifications/'+
        encodeURIComponent(requestId)+'/history-correction',{method:'POST',body:payload});
      S.timelineAudit=null;
      await render();
      return toast('Linked history correction recorded; independent evidence review remains required');
   });return;
 }
 if(action==='applicant:timeline'){
   modal('<h2>Check history dates</h2>'+
     '<p>Select the inclusive date range to check. This is an internal consistency check, not an IRCC history requirement.</p><form>'+
     fld('start_date','Start date','date','required')+
     fld('end_date','End date','date','required')+
     actions('Check date gaps and overlaps')+'</form>',async form=>{
       const v=values(form);
       const query='?start_date='+encodeURIComponent(v.start_date)+'&end_date='+encodeURIComponent(v.end_date);
       const data=await api(q()+'/cases/'+encodeURIComponent(S.caseId)+'/history-timeline-audit'+query);
       S.timelineAudit={caseId:S.caseId,data};
       await render();
   });
   return;
 }
 if(action==='applicant:draft'){
   if(!confirm('Create a new immutable INTERNAL answer snapshot? This does not create an official PDF.'))return;
   await api(q()+'/cases/'+encodeURIComponent(S.caseId)+'/answer-drafts',{method:'POST'});
   await render();return toast('Internal answer draft recorded');
 }
}

const applicantHistoryFields={
 address:[['line1','Street address'],['line2','Line 2'],['city','City'],['region','Province / region'],['country','Country'],['postal_code','Postal code']],
 education:[['institution','Institution'],['country','Country'],['program','Program'],['credential','Credential'],['field_of_study','Field of study'],['city','City'],['region','Province/state']],
 employment:[['employer','Employer'],['position','Position'],['country','Country'],['city','City'],['employment_status','Status']],
 travel:[['destination_country','Destination country'],['purpose','Purpose'],['origin_country','Origin country']]
};
const applicantHistoryRequired={
 address:['line1','city','country'],
 education:['institution','country','program'],
 employment:['employer','position','country','employment_status'],
 travel:['destination_country','purpose']
};
function applicantHistoryEditor(kind,existing){
 const fields=applicantHistoryFields[kind];
 if(!fields)return toast('Unsupported history category');
 const data=existing?.details||{};
 let html='<h2>'+h(existing?'Edit':'Add')+' '+h(kind)+' record</h2>'+
   '<p>Fictional data only. A missing end date means no end date was supplied, not automatically ongoing activity.</p><form>'+
   fld('start_date','Start date','date','required value="'+h(data.start_date||'')+'"')+
   fld('end_date','End date (optional)','date','value="'+h(data.end_date||'')+'"');
 for(const [name,label] of fields){
  const required=applicantHistoryRequired[kind].includes(name);
  if(name==='employment_status'){
   html+=selectField(name,label,['employed','self_employed','unemployed','student','other'].map(x=>[x,x.replaceAll('_',' ')]));
  }else{
   html+=fld(name,label,'text',(required?'required ':'')+'maxlength="160" value="'+h(data[name]||'')+'"');
  }
 }
 html+=actions(existing?'Update history':'Save history')+'</form>';
 modal(html,async form=>{
   const data=values(form);
   const details={};
   for(const [name,val] of Object.entries(data))if(String(val).trim())details[name]=String(val).trim();
   const payload={details};
   if(existing)payload.expected_version=existing.version;
   await api(q()+'/clients/'+encodeURIComponent(S.applicantClientId)+'/histories/'+kind+
     (existing?'/'+encodeURIComponent(existing.id):''),{
       method:existing?'PUT':'POST',body:payload});
 });
}

function applicantHistoryEvidence(record){
 const pdfs=(S.data.docs||[]);
 if(!pdfs.length)return toast('Upload a supporting document in the Documents tab first.');
 const fields=Object.entries(record.details).filter(([key,value])=>typeof value==='string'&&value.length>0);
 const html='<h2>Link documentary evidence</h2>'+
   '<p>Create a pending case fact based on an applicant history value and a document already in this case. A separate consultant review is required.</p><form>'+
   selectField('field_key','History field',fields.map(([key,value])=>[key,key.replaceAll('_',' ')+': '+value]))+
   selectField('document_id','Supporting case document',pdfs.map(doc=>[doc.id,doc.filename]))+
   fld('source_page','Source page (optional)','number','min="1"')+
   fld('source_excerpt','Source excerpt (optional)','text','minlength="10" maxlength="500"')+
   actions('Create pending fact')+'</form>';
 modal(html,async form=>{
   const valuesFromForm=values(form);
   const body={document_id:valuesFromForm.document_id};
   if(valuesFromForm.source_page)body.source_page=Number(valuesFromForm.source_page);
   if(valuesFromForm.source_excerpt)body.source_excerpt=valuesFromForm.source_excerpt;
   await api(q()+'/cases/'+encodeURIComponent(S.caseId)+'/histories/'+
      encodeURIComponent(record.id)+'/fields/'+encodeURIComponent(valuesFromForm.field_key)+
      '/evidence',{method:'POST',body});
   toast('Pending fact created: review it in Evidence.');
 });
}


function applicantSupplementalEvidence(record){
 const docs=S.data.docs||[], root=q(), caseId=S.caseId;
 if(!docs.length)return toast('Upload a fictional supporting document first.');
 const fields=Object.entries(record.details).filter(([key,value])=>typeof value==='string'&&value.length);
 modal('<h2>Link supplemental evidence</h2><p>Record a pending fact for this exact record version. Separate professional review is required.</p><form>'+
   selectField('field_key','Record field',fields.map(([key,value])=>[key,key.replaceAll('_',' ')+': '+value]))+
   selectField('document_id','Supporting case document',docs.map(d=>[d.id,d.filename]))+
   actions('Create pending fact')+'</form>',async form=>{
     if(q()!==root||S.caseId!==caseId)throw new Error('Case changed; reload the profile');
     const data=values(form);
     await api(root+'/cases/'+encodeURIComponent(caseId)+'/repeatables/master-records/'+encodeURIComponent(record.id)+
       '/fields/'+encodeURIComponent(data.field_key)+'/evidence',{method:'POST',body:{
         document_id:data.document_id,expected_record_version:record.version}});
     toast('Pending fact created: review it in Evidence.');
   });
}


function applicantSupplementalEdit(record){
 const root=q(), caseId=S.caseId, data=record.details;
 let html='<h2>Correct supplemental record</h2><p>Fictional data only. Correcting this record invalidates prior collection reviews. It does not verify new facts.</p><form>';
 for(const [key,label,kind,required] of (record.kind==='previous_relationship'?[
   ['family_name','Family name','text',true],['given_name','Given name','text',true],
   ['date_of_birth','Date of birth','date',false],['relationship_type','Relationship type','text',true]
 ]:[['country','Country','text',true],['status','Status','text',true],['status_other','Other status details','text',false]]).concat([
   ['start_date','Start date','date',true],['end_date','End date','date',true]
 ])){
   if(key==='relationship_type'){
     html+=selectField(key,label,[data[key],...['married','common_law'].filter(x=>x!==data[key])].map(x=>[x,x.replaceAll('_',' ')]));
   }else if(key==='status'){
     html+=selectField(key,label,[data[key],...['citizen','permanent_resident','visitor','worker','student','other','protected_person','refugee_claimant','foreign_national'].filter(x=>x!==data[key])].map(x=>[x,x.replaceAll('_',' ')]));
   }else{
     html+=fld(key,label,kind,(required?'required ':'')+'value="'+h(data[key]||'')+'"');
   }
 }
 html+=actions('Save corrected record')+'</form>';
 modal(html,async form=>{
   if(q()!==root||S.caseId!==caseId)throw new Error('Case changed; reopen the profile');
   const details=Object.fromEntries(Object.entries(values(form)).filter(([k,v])=>String(v).trim()));
   await api(root+'/cases/'+encodeURIComponent(caseId)+'/repeatables/master-records/'+encodeURIComponent(record.id),{
     method:'PUT',body:{details,expected_record_version:record.version}});
 });
}
