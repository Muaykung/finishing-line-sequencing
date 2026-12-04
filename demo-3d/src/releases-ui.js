import {t,unit,status,dateLocale} from './parking-i18n.js';
// In automatic mode the backend processes scans; this page only displays results.
const $=id=>document.getElementById(id);
const endpoint=`http://${location.hostname}:4182/api/releases`;
const time=value=>new Date(value).toLocaleString(dateLocale,{timeZone:'Asia/Bangkok',hour12:false})+t(' Bangkok');
let data=null,cursor=null,request=null,context=null,selectedCandidate=null,pending=null,saving=false,stopped=false;
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
function validate(value){
 if(value.releaseMode!=null&&(!['automatic','manual'].includes(value.releaseMode)||(value.releaseMode==='automatic'&&typeof value.automaticReady!=='boolean')))throw Error(t('Invalid outgoing records'));
 if(value.storage!=='sqlserver'||value.source!=='paint'||value.sheet!=='PAINT IAM'||value.releaseEnabled!==true||!['not-started','monitoring','review','unavailable'].includes(value.status)||!Array.isArray(value.items)||value.items.length>50)throw Error(t('Invalid outgoing records'));
 for(const item of value.items){
  if(!Number.isSafeInteger(item.id)||item.id<1||!item.record||!Number.isInteger(item.record.row)||typeof item.record.workOrder!=='string'||!Number.isFinite(Date.parse(item.observedAt))||!['matched','selection-required','review','unmatched'].includes(item.match?.status)||typeof item.match.reason!=='string')throw Error(t('Invalid outgoing row'));
  if(item.match.status==='matched'&&(!uuid.test(item.match.assignmentId)||!/^[AB](?:[1-9]|1\d|2[0-5])$/.test(item.match.positionId)||!Number.isInteger(item.match.version)||item.match.version<0))throw Error(t('Invalid release match'));
  if(item.match.status==='selection-required'){
   const options=item.match.candidates,ids=new Set(),positions=new Set();
   if(!Array.isArray(options)||!options.length||options.length>50)throw Error(t('Invalid release choices'));
   for(const c of options){
    if(!uuid.test(c.assignmentId)||!/^[AB](?:[1-9]|1\d|2[0-5])$/.test(c.positionId)||!Number.isSafeInteger(c.version)||c.version<0||ids.has(c.assignmentId)||positions.has(c.positionId)||c.workOrder!==item.record.workOrder||typeof c.materialCode!=='string'||typeof c.quantity!=='string'||!Number.isFinite(Number(c.quantity))||Number(c.quantity)<=0||!['sets','pcs'].includes(c.unit)||!Number.isFinite(Date.parse(c.confirmedAt)))throw Error(t('Invalid release choice'));
    ids.add(c.assignmentId);positions.add(c.positionId);
   }
  }
 }
 return value;
}
function summary(){
 const automatic=data?.releaseMode==='automatic';$('release-confirm').hidden=automatic;
 $('outgoing-state').dataset.state=!data?'unavailable':data.status==='monitoring'?(automatic&&!data.automaticReady?'pending':'available'):data.status;
 const matched=data?.items.filter(i=>i.match.status==='matched').length??0,choices=data?.items.filter(i=>i.match.status==='selection-required').length??0;
 $('release-confirm').disabled=!(matched+choices)||data?.status!=='monitoring';
 $('release-confirm').textContent=t('Review matched releases');
 $('outgoing-state').textContent=!data?t('Outgoing records unavailable'):data.status==='monitoring'?t('Watching saved Paint rows'):data.status==='not-started'?t('Waiting for the first Paint read'):data.status==='review'?t('Paint source needs review'):t('Paint source unavailable');
 $('outgoing-match').textContent=choices?t`${matched} matched · ${choices} need a position choice on this page`:matched?t`${matched} matched on this page`:t('No matched load');
 if(automatic){
  $('outgoing-state').textContent=data.status==='monitoring'?(data.automaticReady?t('Automatic PAINT IAM release enabled'):t('Automatic release awaits live start or fresh source checks.')):$('outgoing-state').textContent;
  $('outgoing-match').textContent=matched?t`${matched} waiting for automatic release`:t('No whole-load match waiting');
  $('release-requirement').textContent=t('Matching whole loads are released automatically from PAINT IAM scans. Exceptions stay held for review.');
 }
}
function render(items,append){
 if(!append)$('outgoing-list').replaceChildren();
 if(!items.length&&!append){const p=document.createElement('p');p.textContent=t('No new outgoing rows. The first saved read establishes history and never frees spaces.');$('outgoing-list').append(p);}
 for(const item of items){
  const row=document.createElement('article');row.className='incoming-record';
  const title=document.createElement('strong'),detail=document.createElement('p'),reason=document.createElement('p'),meta=document.createElement('small');
  title.textContent=`${item.match.status==='matched'?item.match.positionId+t(' · Matched'):item.match.status==='selection-required'?t('Choose source position'):item.match.status==='review'?t('Needs review'):t('Unmatched')} · ${item.record.workOrder||t('Order not recorded')}`;
  detail.textContent=[item.record.materialCode,item.record.description,item.record.quantity?`${item.record.quantity} ${unit(item.record.unit)}`:null].filter(Boolean).join(' / ');
  reason.textContent=t(item.match.reason);meta.textContent=t`PAINT IAM · Row ${item.record.row} · Observed ${time(item.observedAt)}`;row.append(title,detail,reason,meta);
  if(data.releaseMode!=='automatic'&&['matched','selection-required'].includes(item.match.status)&&data.status==='monitoring'){
   const button=document.createElement('button');button.type='button';button.textContent=item.match.status==='selection-required'?t('Choose source position'):t`Review release of ${item.match.positionId}`;
   button.addEventListener('click',()=>openRelease(item));row.append(button);
  }
  $('outgoing-list').append(row);
 }
}
async function refresh(older=false){
 request?.abort();const current=new AbortController();request=current;$('outgoing-reload').disabled=true;$('outgoing-more').disabled=true;
 try{
  const response=await fetch(endpoint+(older&&cursor?`?before=${cursor}`:''),{cache:'no-store',signal:AbortSignal.any([current.signal,AbortSignal.timeout(5000)])});
  if(!response.ok)throw Error(t('Unavailable'));const result=validate(await response.json());
  if(current.signal.aborted||request!==current)return;data=result;cursor=Number.isSafeInteger(result.nextBefore)&&result.nextBefore>0?result.nextBefore:null;
  summary();render(result.items,older);$('outgoing-more').hidden=!cursor;
  $('outgoing-message').textContent=t(result.error)||t(result.releaseMode==='automatic'?'No website confirmation is needed. A later unique whole-load PAINT IAM scan frees its assigned space. Partial, duplicate or changed records stay held for review.':'Exact whole-load matches require a worker check. Repeated active orders require an explicit position choice. Partial quantities and source-review flags stay blocked.');
  $('outgoing-read-info').textContent=[result.baselineAt?t`Historical baseline ${time(result.baselineAt)}`:t('No historical baseline yet'),result.lastReadAt?t`Last read ${time(result.lastReadAt)}`:null,result.sourceSavedAt?t`Local file saved ${time(result.sourceSavedAt)}`:null].filter(Boolean).join(' · ')+t('. SharePoint sync freshness is not independently verified.');
 }catch{
  if(current.signal.aborted||request!==current)return;data=null;cursor=null;summary();$('outgoing-list').replaceChildren();$('outgoing-more').hidden=true;$('outgoing-read-info').textContent='';$('outgoing-message').textContent=t('Outgoing records could not be read. No spaces changed. Refresh to retry.');
 }finally{if(request===current){$('outgoing-reload').disabled=false;$('outgoing-more').disabled=false;}}
}
function paintSelectedPosition(){
 const m=selectedCandidate;
 $('release-title').textContent=m?t`Confirm departure from ${m.positionId}`:t('Choose the source parking position');
 $('release-checked').checked=false;$('release-checked').disabled=!m;$('release-save').disabled=!m;
 $('release-check-label').textContent=m?t`The work came from ${m.positionId}, the whole matching load has left, and this space is physically empty; nothing remains.`:t('Select the source position before confirming the empty-space check.');
 $('release-message').textContent=m?t('Verify the selected work and empty space. A Paint scan alone does not prove the space is empty.'):t('Choose the position the worker actually took this work from. Only exact eligible whole-load matches are listed.');
}
function openRelease(item){
 if(saving||!['matched','selection-required'].includes(item.match.status)||data?.status!=='monitoring')return;
 context=item;selectedCandidate=item.match.status==='matched'?item.match:null;pending=null;$('outgoing-dialog').close();$('release-form').reset();$('release-fields').disabled=false;
 $('release-record').textContent=t`${item.record.workOrder} · ${item.record.materialCode} · ${item.record.quantity} ${unit(item.record.unit)} · PAINT IAM row ${item.record.row}`;
 $('release-reason').value=t('Whole load departed and selected position physically checked empty');
 $('release-position-choice').hidden=item.match.status!=='selection-required';$('release-position-options').replaceChildren();
 if(item.match.status==='selection-required')for(const c of item.match.candidates){
  const label=document.createElement('label');label.className='release-choice';
  const radio=document.createElement('input');radio.type='radio';radio.name='release-position';radio.value=c.assignmentId;radio.required=true;radio.setAttribute('aria-label',t`Source position ${c.positionId}`);
  const info=document.createElement('span'),heading=document.createElement('strong'),details=document.createElement('span'),stamp=document.createElement('small');
  heading.textContent=c.positionId;details.textContent=`${c.workOrder} · ${c.materialCode} · ${c.quantity} ${unit(c.unit)}`;stamp.textContent=t`Placed / physically checked ${time(c.confirmedAt)}`;info.append(heading,details,stamp);label.append(radio,info);
  radio.addEventListener('change',()=>{selectedCandidate=c;paintSelectedPosition();});$('release-position-options').append(label);
 }
 paintSelectedPosition();$('release-dialog').showModal();
}
for(const id of ['outgoing-open','release-confirm'])$(id).addEventListener('click',()=>{$('outgoing-dialog').showModal();refresh();});
$('outgoing-close').addEventListener('click',()=>$('outgoing-dialog').close());
$('outgoing-reload').addEventListener('click',()=>refresh());$('outgoing-more').addEventListener('click',()=>refresh(true));
$('release-close').addEventListener('click',()=>{if(!saving)$('release-dialog').close();});
$('release-dialog').addEventListener('cancel',e=>{if(saving)e.preventDefault();});
$('release-form').addEventListener('submit',async event=>{
 event.preventDefault();if(saving||!context||!selectedCandidate||!$('release-checked').checked)return;
 const item=context,m=selectedCandidate,value={assignmentId:m.assignmentId,expectedVersion:m.version,reportedBy:$('release-staff').value.trim(),reason:$('release-reason').value.trim(),physicalChecked:true};
 if(item.match.status==='selection-required')value.positionSelected=true;
 const fingerprint=JSON.stringify({eventId:item.id,value});if(!pending||pending.fingerprint!==fingerprint)pending={fingerprint,requestId:crypto.randomUUID()};
 saving=true;$('release-fields').disabled=true;$('release-save').disabled=true;$('release-close').disabled=true;$('release-message').textContent=t('Saving departure…');let conflict=false;
 try{
  const response=await fetch(`${endpoint}/${item.id}/confirm`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...value,requestId:pending.requestId}),signal:AbortSignal.timeout(15000)});const result=await response.json();
  if(!response.ok){conflict=response.status===409;throw Error(typeof result.error==='string'?result.error:t('Could not save. Keep details and retry.'));}
  if(result.storage!=='sqlserver'||result.assignmentId!==m.assignmentId||result.positionId!==m.positionId||result.version!==m.version+1||result.status!=='available')throw Error(t('Save receipt could not be verified. Retry the same details or close and refresh to check.'));
  $('release-dialog').close();pending=null;document.dispatchEvent(new Event('parking:released'));await refresh();$('outgoing-dialog').showModal();$('outgoing-message').textContent=t`Departure from ${m.positionId} was saved in SQL Server. Check the refreshed map for current availability.`;
 }catch(error){$('release-message').textContent=error.name==='TypeError'||error.name==='TimeoutError'?t('Connection lost. The departure may have saved. Retry the same details safely, or close and refresh to verify.'):t(error.message);}
 finally{saving=false;$('release-fields').disabled=false;$('release-close').disabled=false;$('release-save').disabled=conflict;}
});
refresh();const poll=setInterval(()=>{if(!document.hidden&&!stopped&&!$('outgoing-dialog').open&&!$('release-dialog').open)refresh();},10000);
window.addEventListener('pagehide',()=>{stopped=true;clearInterval(poll);request?.abort();});
