import {t,dateLocale} from './parking-i18n.js';
import {validPreview,validReceipt,startRequest} from './live-start-model.js';

const $=id=>document.getElementById(id);
const base=`http://${location.hostname}:4182/api/live-start`;
const time=value=>new Date(value).toLocaleString(dateLocale,{timeZone:'Asia/Bangkok',hour12:false});
let preview=null,pending=null,busy=false,loading=false,uncertain=false,applied=false,serial=0,reader=null;
const ready=()=>preview?.enabled&&preview.blockers.length===0;

function controls(){
 $('live-start-fields').disabled=busy||loading||uncertain||applied||Boolean(pending)||!ready();
 $('live-start-review').disabled=busy||loading||!ready();
 $('live-start-review').hidden=Boolean(pending)||applied;
 $('live-start-refresh').disabled=busy||loading||uncertain;
 $('live-start-history-load').disabled=busy||loading;
 $('live-start-close').disabled=busy;
 $('live-start-confirm').disabled=busy||applied||!pending;
 $('live-start-back').disabled=busy||uncertain;
 $('live-start-confirm').textContent=t(uncertain?'Retry same start request':'Confirm live start');
}

function renderPreview(value){
 $('live-start-sources').replaceChildren();
 for(const source of value.sources){
  const card=document.createElement('article'),title=document.createElement('strong'),file=document.createElement('small'),saved=document.createElement('p'),rows=document.createElement('p');
  title.textContent=source.source==='station1'?t('Source 1 · Scan Mould'):t('Source 2 · PAINT IAM');
  file.textContent=typeof source.filename==='string'?source.filename:source.sheet;
  saved.textContent=source.available===false?t('Unavailable'):t`Saved locally: ${time(source.fileModifiedAt)}`;
  rows.textContent=source.available===false?t('Read the source again after it is available.'):t`${source.historicalRows} existing rows will remain history.`;
  card.append(title,file,saved,rows);$('live-start-sources').append(card);
  const restriction=document.createElement('p');restriction.textContent=t(source.reviewRequired?'Restriction will be cleared for future work only.':'No existing source restriction.');card.append(restriction);
  if(typeof source.readAt==='string'&&Number.isFinite(Date.parse(source.readAt))){const read=document.createElement('small');read.textContent=t`Read locally: ${time(source.readAt)}`;card.append(read);}
 }
 $('live-start-writer').textContent=t(value.writer?.enabled===true&&value.writer.access==='available'?'Column M access check passed. A real save and sync still need the floor trial.':'Column M access is blocked, disabled or unconfirmed.');
 $('live-start-inventory-summary').textContent=t`Checked spaces: ${value.inventory.checked} of ${value.inventory.total}. Unchecked spaces remain unavailable.`;
 $('live-start-blockers').replaceChildren();
 for(const blocker of value.blockers){const li=document.createElement('li');li.textContent=t(blocker);$('live-start-blockers').append(li);}
 $('live-start-blockers').hidden=value.blockers.length===0;
}

async function loadPreview(){
 if(busy||uncertain)return;
 const current=++serial;reader?.abort();reader=new AbortController();loading=true;preview=null;pending=null;applied=false;
 $('live-start-confirmation').hidden=true;
 for(const id of ['historical','whole-load','sources-ack','inventory'])$('live-start-'+id).checked=false;
 $('live-start-sources').replaceChildren();$('live-start-blockers').replaceChildren();$('live-start-receipt').replaceChildren();$('live-start-writer').textContent='';
 $('live-start-message').textContent=t('Reading both saved sources…');controls();
 try{
  const response=await fetch(base,{cache:'no-store',signal:AbortSignal.any([reader.signal,AbortSignal.timeout(30000)])});
  const value=await response.json();
  if(current!==serial)return;
  if(!response.ok||!validPreview(value))throw Error('Both sources could not be read. Refresh to try again.');
  preview=value;renderPreview(value);
  $('live-start-message').textContent=t(value.blockers.length?'Resolve every listed blocker, then read both sources again.':'Review both sources and complete all acknowledgments before confirming.');
 }catch(error){if(current===serial&&!reader.signal.aborted)$('live-start-message').textContent=t('Both sources could not be read. Refresh to try again.');}
 finally{if(current===serial){loading=false;controls();}}
}

function success(receipt){
 applied=true;uncertain=false;pending=null;$('live-start-confirmation').hidden=true;
 $('live-start-message').textContent=t`Live tracking started at ${time(receipt.startedAt)}. Earlier scans remain in history; parking spaces and Excel cells were unchanged.`;
 $('live-start-receipt').replaceChildren(receiptDetails(receipt));
 window.dispatchEvent(new Event('trolley-live-started'));controls();
}

function receiptDetails(receipt){
 const section=document.createElement('div'),id=document.createElement('p');id.textContent=t`Start ID: ${receipt.startId}`;section.append(id);
 const staff=document.createElement('p');staff.textContent=`${receipt.reportedBy} · ${receipt.reason}`;section.append(staff);
 for(const source of receipt.sources){
  const item=document.createElement('p');item.textContent=[source.sheet,t`Event boundary: ${source.eventBoundary}`,t`Historical rows: ${source.historicalRows}`,`SHA-256: ${source.sha256}`].join(' · ');section.append(item);
 }
 return section;
}

async function apply(){
 if(busy||!pending)return;
 busy=true;controls();let definitive=false,conflictMessage='Start was not accepted. Read a new preview before confirming.';
 $('live-start-message').textContent=t('Recording the supervised start…');
 try{
  const response=await fetch(base,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(pending.payload),signal:AbortSignal.timeout(30000)});
  definitive=[400,403,409,415].includes(response.status);
  const value=await response.json();
  if(value?.error==='Close both Excel workbooks, wait for saving and sync, then read a new preview.')conflictMessage=value.error;
  if(!response.ok)throw Error('Start was not accepted. Read a new preview before confirming.');
  if(!validReceipt(value,pending.payload,pending.preview))throw Error('The receipt could not be verified.');
  success(value);
 }catch(error){
  if(definitive){
   preview=null;pending=null;uncertain=false;$('live-start-confirmation').hidden=true;
   $('live-start-message').textContent=t(conflictMessage);
  }else{
   uncertain=true;
   $('live-start-message').textContent=[error.message==='The receipt could not be verified.'?t(error.message):'',t('The start may have applied. Keep the same details and retry, or check recorded starts.')].filter(Boolean).join(' ');
  }
 }finally{busy=false;controls();}
}

async function history(){
 if(busy||loading)return;
 $('live-start-history-load').disabled=true;
 try{
  const response=await fetch(base+'/history',{cache:'no-store',signal:AbortSignal.timeout(10000)}),value=await response.json();
  if(!response.ok||value.storage!=='sqlserver'||!Array.isArray(value.items)||value.items.length>20)throw Error();
  $('live-start-history').replaceChildren();
  for(const item of value.items){
   if(typeof item.startId!=='string'||!Number.isFinite(Date.parse(item.startedAt))||typeof item.reportedBy!=='string'||typeof item.reason!=='string'||!Array.isArray(item.sources)||item.sources.length!==2)throw Error();
   const li=document.createElement('li'),stamp=document.createElement('strong');stamp.textContent=time(item.startedAt);li.append(stamp,receiptDetails(item));$('live-start-history').append(li);
  }
  if(pending&&uncertain){
   const saved=value.items.find(item=>item.startId===pending.payload.requestId);
   if(saved&&validReceipt(saved,pending.payload,pending.preview))success(saved);
   else $('live-start-message').textContent=t('No matching confirmed receipt found. Retry the same request; do not assume the start failed.');
  }else if(!value.items.length)$('live-start-message').textContent=t('No supervised starts have been recorded.');
 }catch{$('live-start-message').textContent=t('Recorded starts could not be read. Keep the same request details if the result is uncertain.');}
 finally{controls();}
}

function close(){
 if(busy)return;++serial;reader?.abort();loading=false;$('live-start-dialog').close();
 $('reviews-dialog').showModal();$('live-start-open').focus();window.dispatchEvent(new Event('trolley-live-start-closed'));
}

$('live-start-open').addEventListener('click',()=>{
 if(document.documentElement.dataset.tvDisplay==='true')return;
 $('reviews-dialog').close();$('live-start-dialog').showModal();
 if(uncertain&&pending){controls();return;}
 loadPreview();
});
$('live-start-close').addEventListener('click',close);
$('live-start-dialog').addEventListener('cancel',event=>{event.preventDefault();close();});
$('live-start-refresh').addEventListener('click',loadPreview);
$('live-start-history-load').addEventListener('click',history);
$('live-start-form').addEventListener('submit',event=>{
 event.preventDefault();if(busy||loading||!ready())return;
 const fields={reportedBy:$('live-start-staff').value,reason:$('live-start-reason').value,
  historicalOnly:$('live-start-historical').checked,wholeLoad:$('live-start-whole-load').checked,
  authoritativeSources:$('live-start-sources-ack').checked,inventoryAcknowledged:$('live-start-inventory').checked};
 try{
  pending={payload:startRequest(preview,fields,crypto.randomUUID()),preview:structuredClone(preview)};
  $('live-start-confirmation').hidden=false;$('live-start-message').textContent=t('Review the final confirmation. No start has been applied yet.');
  controls();$('live-start-confirm').focus();
 }catch{$('live-start-message').textContent=t('Enter the supervisor name, reason and all acknowledgments.');}
});
$('live-start-back').addEventListener('click',()=>{if(busy||uncertain)return;loadPreview();});
$('live-start-confirm').addEventListener('click',apply);
window.addEventListener('pagehide',()=>{++serial;reader?.abort();});
