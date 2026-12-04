import {t,unit,status,dateLocale} from './parking-i18n.js';
// Reviews are append-only notes, never parking or source-approval commands.
const $=id=>document.getElementById(id),base=`http://${location.hostname}:4182/api/reviews`;
const time=value=>new Date(value).toLocaleString(dateLocale,{timeZone:'Asia/Bangkok',hour12:false})+t(' Bangkok');
const labels={investigate:t('Needs investigation'),escalate:t('Ask supervisor'),checked:t('Checked · restrictions remain')};
let listRequest=null,detailRequest=null,listCursor=null,historyCursor=null,detail=null,pending=null,saving=false,serial=0;
async function read(url,signal){const response=await fetch(url,{cache:'no-store',signal});const value=await response.json();if(!response.ok)throw Error(typeof value.error==='string'?value.error:t('Review records unavailable. Refresh to retry.'));return value;}
function describe(record){return [record.workOrder||t('Order not recorded'),record.materialCode,record.description,record.quantity?`${record.quantity} ${unit(record.unit??'sets')}`:null].filter(Boolean).join(' · ');}
async function loadList(older=false){
 listRequest?.abort();const request=new AbortController();listRequest=request;$('reviews-refresh').disabled=true;$('reviews-more').disabled=true;
 try{
  const source=$('reviews-source').value,scope=$('reviews-scope').value,value=await read(`${base}?source=${source}&scope=${scope}${older&&listCursor?`&before=${listCursor}`:''}`,AbortSignal.any([request.signal,AbortSignal.timeout(5000)]));
  if(request.signal.aborted||request!==listRequest)return;
  if(value.storage!=='sqlserver'||value.source!==source||!Array.isArray(value.items)||value.items.length>50)throw Error(t('Invalid review list'));
  if(!older)$('reviews-list').replaceChildren();
  for(const item of value.items){
   if(!Number.isSafeInteger(item.id)||!item.record)throw Error(t('Invalid review row'));
   const row=document.createElement('article');row.className='incoming-record';const title=document.createElement('strong'),reason=document.createElement('p'),button=document.createElement('button');
   title.textContent=describe(item.record);reason.textContent=[item.historical?t('Earlier history · no movement action'):null,t(item.match?.reason)??t(item.reason)].filter(Boolean).join(' · ');
   button.type='button';button.textContent=t`Inspect row ${item.record.row}`;button.addEventListener('click',()=>openDetail(item.id));row.append(title,reason,button);$('reviews-list').append(row);
  }
  listCursor=Number.isSafeInteger(value.nextBefore)&&value.nextBefore>0?value.nextBefore:null;$('reviews-more').hidden=!listCursor;
  $('reviews-message').textContent=t`Source: ${status(value.status)}. ${value.items.length?t('Records include pending work and flagged rows.'):t('No queued records on this page.')} Review notes do not resolve source warnings or authorize movement.`;
 }catch(error){if(!request.signal.aborted){$('reviews-message').textContent=t(error.message);$('reviews-list').replaceChildren();$('reviews-more').hidden=true;}}
 finally{if(request===listRequest){$('reviews-refresh').disabled=false;$('reviews-more').disabled=false;}}
}
function appendHistory(items,append=false){
 if(!append)$('review-history').replaceChildren();
 for(const item of items){const li=document.createElement('li'),title=document.createElement('strong'),reason=document.createElement('p'),stamp=document.createElement('small');title.textContent=describe(item.record);reason.textContent=t(item.reason);stamp.textContent=t`Observation ${item.id} · ${time(item.observedAt)}`;li.append(title,reason,stamp);$('review-history').append(li);}
}
function renderDetail(value){
 $('review-detail-title').textContent=t`${value.sheet} · Row ${value.row}`;$('review-record-summary').textContent=describe(value.record);
 $('review-record-warning').textContent=[value.historical?t('This observation is before the live start and is historical only.'):null,t(value.reason),!value.present?t('This saved row is missing.'):null,value.sourceReviewRequired?t('The source requires review.'):null,t(value.sourceError),value.currentEventId!==value.eventId?t('A newer observation exists; close and refresh before recording a decision.'):null].filter(Boolean).join(' ');
 $('review-assignments').replaceChildren();
 if(!value.assignments.length){const p=document.createElement('p');p.textContent=t('No linked parking assignment or active position with the same order was found.');$('review-assignments').append(p);}
 for(const a of value.assignments){const p=document.createElement('p');p.textContent=`${a.positionId} · ${status(a.status)} · ${a.workOrder} · ${a.materialCode??t('Material not recorded')} · ${a.quantity} ${unit(a.unit)} · ${a.relationship==='source-row-link'?t('Linked to this source row'):t('Same order only — cart identity is not confirmed')}`;$('review-assignments').append(p);}
 $('review-history-boundary').textContent=t(value.historyBoundary);appendHistory(value.history);historyCursor=value.nextBefore;$('review-history-more').hidden=!historyCursor;
 $('review-notes-boundary').textContent=t(value.notesBoundary);$('review-notes').replaceChildren();
 if(!value.notes.length){const p=document.createElement('li');p.textContent=t('No reviewer decisions recorded for this source row.');$('review-notes').append(p);}
 for(const n of value.notes){const li=document.createElement('li'),title=document.createElement('strong'),reason=document.createElement('p'),stamp=document.createElement('small');title.textContent=`${labels[n.decision]??n.decision} · ${n.reportedBy}`;reason.textContent=n.reason;stamp.textContent=t`Observation ${n.eventId} · ${time(n.recordedAt)}`;li.append(title,reason,stamp);$('review-notes').append(li);}
 $('review-fields').disabled=!value.canSaveNote;$('review-save').disabled=!value.canSaveNote;
}
async function openDetail(id){
 if(saving)return;const current=++serial;detailRequest?.abort();const request=new AbortController();detailRequest=request;detail=null;pending=null;
 $('reviews-dialog').close();$('review-form').reset();$('review-detail-title').textContent=t('Reading saved record…');$('review-record-summary').textContent='';$('review-record-warning').textContent='';$('review-assignments').replaceChildren();$('review-history').replaceChildren();$('review-notes').replaceChildren();$('review-history-boundary').textContent='';$('review-notes-boundary').textContent='';$('review-history-more').hidden=true;$('review-fields').disabled=true;$('review-save').disabled=true;$('review-save-message').textContent=t('Loading…');$('review-detail-dialog').showModal();
 try{
  const value=await read(`${base}/${id}`,AbortSignal.any([request.signal,AbortSignal.timeout(5000)]));if(current!==serial||request.signal.aborted)return;
  if(value.storage!=='sqlserver'||value.eventId!==id||!Array.isArray(value.history)||!Array.isArray(value.notes)||!Array.isArray(value.assignments)||!Number.isInteger(value.reviewVersion)||typeof value.canSaveNote!=='boolean')throw Error(t('Invalid review details'));
  detail=value;renderDetail(value);$('review-save-message').textContent=t('Save your findings only. Source flags and parking states remain unchanged.');
 }catch(error){if(current===serial&&!request.signal.aborted)$('review-save-message').textContent=t(error.message);}
}
$('review-history-more').addEventListener('click',async()=>{
 if(!detail||!historyCursor||saving)return;const current=serial,id=detail.eventId,cursor=historyCursor;$('review-history-more').disabled=true;
 try{const value=await read(`${base}/${id}?before=${cursor}`,AbortSignal.timeout(5000));if(current!==serial)return;if(!Array.isArray(value.history))throw Error(t('Invalid history'));appendHistory(value.history,true);historyCursor=value.nextBefore;$('review-history-more').hidden=!historyCursor;}
 catch(error){if(current===serial)$('review-save-message').textContent=t(error.message);}
 finally{$('review-history-more').disabled=false;}
});
$('reviews-open').addEventListener('click',()=>{$('reviews-dialog').showModal();loadList();});
$('reviews-close').addEventListener('click',()=>{$('reviews-dialog').close();listRequest?.abort();});
$('reviews-source').addEventListener('change',()=>{listCursor=null;loadList();});$('reviews-scope').addEventListener('change',()=>{listCursor=null;loadList();});$('reviews-refresh').addEventListener('click',()=>loadList());$('reviews-more').addEventListener('click',()=>loadList(true));
window.addEventListener('trolley-live-start-closed',()=>{if($('reviews-dialog').open){listCursor=null;loadList();}});
function closeDetail(){if(!saving){serial++;detailRequest?.abort();$('review-detail-dialog').close();}}
$('review-detail-close').addEventListener('click',closeDetail);$('review-detail-dialog').addEventListener('cancel',event=>{if(saving)event.preventDefault();else{serial++;detailRequest?.abort();}});
$('review-form').addEventListener('submit',async event=>{
 event.preventDefault();if(saving||!detail?.canSaveNote)return;const current=detail;
 const value={expectedEventId:current.eventId,expectedReviewVersion:current.reviewVersion,decision:$('review-decision').value,reportedBy:$('review-staff').value.trim(),reason:$('review-reason').value.trim()};
 const fingerprint=JSON.stringify(value);if(!pending||pending.fingerprint!==fingerprint)pending={fingerprint,requestId:crypto.randomUUID()};
 saving=true;$('review-fields').disabled=true;$('review-save').disabled=true;$('review-detail-close').disabled=true;$('review-history-more').disabled=true;$('review-save-message').textContent=t('Saving review…');let conflict=false,saved=false;
 try{
  const response=await fetch(`${base}/${current.eventId}/notes`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...value,requestId:pending.requestId}),signal:AbortSignal.timeout(15000)});const receipt=await response.json();
  if(!response.ok){conflict=response.status===409;throw Error(typeof receipt.error==='string'?receipt.error:t('Review could not be saved. Keep details and retry.'));}
  if(receipt.storage!=='sqlserver'||receipt.eventId!==current.eventId||receipt.reviewVersion!==current.reviewVersion+1||receipt.parkingChanged!==false)throw Error(t('Receipt could not be verified. Retry the same details or close and reopen to check.'));
  saved=true;$('review-save-message').textContent=t('Review decision saved. Parking states and source restrictions are unchanged. Close and reopen to see the saved history.');
 }catch(error){$('review-save-message').textContent=error.name==='TypeError'||error.name==='TimeoutError'?t('Connection lost. Your decision may have saved. Keep the same details and retry safely, or close and reopen to check.'):t(error.message);}
 finally{saving=false;$('review-fields').disabled=conflict||saved;$('review-save').disabled=conflict||saved;$('review-detail-close').disabled=false;$('review-history-more').disabled=false;}
});
window.addEventListener('pagehide',()=>{serial++;listRequest?.abort();detailRequest?.abort();});
