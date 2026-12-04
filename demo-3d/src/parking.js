import {t,unit,serviceStatus,dateLocale} from './parking-i18n.js';
import {createParkingPositions,parkingSummary,restoreSelection,isPositionId,normalizeParkingSnapshot,identifyModel,rankParkingSuggestions,finishingLoads} from './parking-model.js';
import {normalizePriorities,priorityForPosition,locatePriority,collectionView} from './finishing-priority.js';

const $=id=>document.getElementById(id);
let positions=createParkingPositions();
const storageKey='trolley-parking-selection-v1';
const labels={'needs-check':t('Needs check'),available:t('Available'),reserved:t('Reserved'),occupied:t('Occupied')};
function instructionSummary(assignment){
 if(!assignment?.automatic)return '';
 return t(({pending:'Space assigned. Waiting to write column M; do not move the cart using this instruction yet.',saved:'Space assigned. Follow column M in Excel to park the cart. Physical arrival is not confirmed.',review:'Excel needs review; do not use this instruction. The space stays assigned.'})[assignment.instruction?.status]??'Excel instruction status unavailable. Keep the space assigned.');
}
function positionLabel(position){return position.assignment?.automatic?t('Assigned'):labels[position.status];}
function canCheck(position){return position.status==='needs-check'||(position.status==='available'&&position.availabilityBasis==='paint-scan');}
let saved;try{saved=localStorage.getItem(storageKey);}catch{}
let selected=restoreSelection(saved),statusRequest=null,parkingRequest=null,stopped=false;
let parkingConnected=false,initialCheckEnabled=false;
let finishingFilter='';
let schedulingPriorities=[],schedulingExpires=0,schedulingExpiryTimer=null,schedulingRequest=null,schedulingData=null;
const buttons=new Map();
for(const position of positions){
 const button=document.createElement('button');button.type='button';button.className='parking-position';button.dataset.position=position.id;button.dataset.lane=position.lane;button.style.setProperty('--slot-column',String(position.number+1));
 const id=document.createElement('strong');id.textContent=position.id;
 const state=document.createElement('span');state.className='slot-state';button.append(id,state);
 const model=document.createElement('span');model.className='slot-model';model.hidden=true;button.append(model);
 const priority=document.createElement('span');priority.className='slot-priority';priority.hidden=true;button.append(priority);
 button.addEventListener('click',()=>{selected=position.id;paintSelection();try{localStorage.setItem(storageKey,selected);}catch{}});
 buttons.set(position.id,button);$('parking-positions').append(button);
}
function paintSelection(){
 const position=positions.find(p=>p.id===selected),assignment=position.assignment;
 $('position-id').textContent=position.id;$('position-lane').textContent=t`Lane ${position.lane} · Position ${position.number}`;
 $('position-status').textContent=positionLabel(position);$('position-status').dataset.state=position.status;
 const summaries={'needs-check':t('No confirmed availability. Check this position before offering it to a worker.'),available:t('This position is recorded as available in SQL Server.'),reserved:t('This position is reserved; physical placement still needs confirmation.'),occupied:t('A saved load assignment occupies this position.')};
 $('position-summary').textContent=position.availabilityBasis==='paint-scan'?t('Available based on a PAINT IAM scan; the empty space was not physically checked.'):instructionSummary(assignment)||summaries[position.status];
 $('parking-work-order').textContent=assignment?.workOrder??t('Not assigned');
 $('parking-material').textContent=assignment?[assignment.materialCode,assignment.description].filter(Boolean).join(' / ')||t('Not recorded'):t('Not assigned');
 $('parking-model').textContent=identifyModel(assignment)?.label??t('Model not identified');
 $('parking-model').hidden=!identifyModel(assignment);
 $('parking-quantity').textContent=assignment?`${assignment.quantity} ${unit(assignment.unit)}`:t('Not recorded');
 $('parking-placement-time').textContent=assignment?.placedAt?new Date(assignment.placedAt).toLocaleString(dateLocale,{timeZone:'Asia/Bangkok',hour12:false})+t(' Bangkok'):t('Not recorded');
 $('initial-check-open').disabled=!parkingConnected||!initialCheckEnabled||!canCheck(position);
 $('parking-history-open').disabled=!parkingConnected;
 for(const [id,button] of buttons)button.setAttribute('aria-pressed',String(id===selected));
}
function paintInventory(){
 const summary=parkingSummary(positions);
 for(const [key,id] of [['available','parking-available'],['reserved','parking-reserved'],['occupied','parking-occupied'],['needsCheck','parking-needs-check']])$(id).textContent=summary[key];
 for(const position of positions){
  const button=buttons.get(position.id),a=position.assignment,model=identifyModel(a),marker=button.querySelector('.slot-model');
  button.dataset.state=position.status;button.querySelector('.slot-state').textContent=positionLabel(position);marker.hidden=!a;marker.textContent=model?.label??'?';
  const detail=[position.id,positionLabel(position),position.availabilityBasis==='paint-scan'?t('Available from PAINT IAM scan'):null,instructionSummary(a),a?.description,a?.materialCode,a?.workOrder,a?`${a.quantity} ${unit(a.unit)}`:null,a?.placedAt?new Date(a.placedAt).toLocaleString(dateLocale,{timeZone:'Asia/Bangkok',hour12:false})+t(' Bangkok'):null].filter(Boolean).join(' · ');
  button.title=detail;button.setAttribute('aria-label',detail);
 }
 paintSelection();
 paintSchedulingPriorities();
 paintModelHighlights();if($('finishing-dialog').open)paintFinishing();
 if($('slot-overview-dialog').open)paintSlotOverview();
}
async function refreshParking(){
 if(stopped)return;
 parkingRequest?.abort();const request=new AbortController();parkingRequest=request;
 try{
  const response=await fetch(`http://${location.hostname}:4182/api/parking`,{cache:'no-store',signal:AbortSignal.any([request.signal,AbortSignal.timeout(5000)])});
  if(!response.ok)throw Error(t('Unavailable'));const data=await response.json();const next=normalizeParkingSnapshot(data);
  if(parkingRequest!==request||request.signal.aborted)return;
  parkingConnected=true;initialCheckEnabled=data.capabilities?.initialCheck===true;positions=next;$('parking-records-status').textContent=t('Connected');$('parking-records-status').dataset.state='available';
  const warning=typeof data.warning==='string'?data.warning.slice(0,300):'';
  $('parking-notice').textContent=t(warning)||t('Parking records are saved in SQL Server. Check initial inventory before offering spaces. Incoming work shows later saved Station 1 rows.');
 }catch{
  if(parkingRequest!==request||request.signal.aborted)return;
  parkingConnected=false;initialCheckEnabled=false;positions=createParkingPositions();$('parking-records-status').textContent=t('Unavailable');$('parking-records-status').dataset.state='unavailable';
  $('parking-notice').textContent=t('Parking records could not be read. Availability is unconfirmed; refresh to retry. Existing SQL records have not been changed.');
 }finally{if(parkingRequest===request&&!request.signal.aborted)paintInventory();}
}
async function refreshExcelWriteback(){
 const label=$('excel-writeback-status'),note=$('excel-writeback-note'),message=$('excel-writeback-message');
 try{
  const response=await fetch(`http://${location.hostname}:4182/api/excel-writeback`,{cache:'no-store',signal:AbortSignal.timeout(5000)});
  if(!response.ok)throw Error();const status=await response.json();
  if(typeof status.enabled!=='boolean'||!['pending','review','saved'].every(k=>Number.isSafeInteger(status[k])&&status[k]>=0))throw Error();
  let text='';
  if(!status.enabled){label.textContent=t('Paused');label.dataset.state='pending';note.textContent=t('Automatic Excel writing is paused.');text=status.pending?t('Placement is saved in SQL. Column M will not update while Excel writing is paused.'):'';}
  else{
   note.textContent=t('Assigned space is written to column M before the worker parks.');
   if(status.review){label.textContent=t`Needs review (${status.review})`;label.dataset.state='unavailable';text=t('Excel row needs review. No conflicting cell was overwritten. Check the workbook with the supervisor.');}
   else if(status.access==='blocked'){label.textContent=t('Waiting for workbook access');label.dataset.state='unavailable';text=t('The source workbook can be read, but writing is blocked. Save and close Excel. If access is still denied, ask the workbook owner for edit permission. Confirmed placements stay queued in SQL.');}
   else if(status.pending){label.textContent=t`Waiting to write (${status.pending})`;label.dataset.state='pending';text=t('Placement is saved in SQL. Waiting to write column M; save and close the Excel workbook so the update can retry.');}
   else{label.textContent=status.saved?t`Saved (${status.saved})`:t('Enabled · awaiting automatic assignment');label.dataset.state='available';}
  }
  message.textContent=text;message.hidden=!text;
 }catch{label.textContent=t('Unavailable');label.dataset.state='unavailable';note.textContent=t('Excel write status could not be checked.');message.textContent=t('Excel write status could not be checked.');message.hidden=false;}
}
async function refreshStatus(){
 statusRequest?.abort();const request=new AbortController();statusRequest=request;
 $('refresh-parking-status').disabled=true;$('parking-database').textContent=t('Checking…');$('parking-database').dataset.state='pending';
 const health=async()=>{
  try{
   const response=await fetch(`http://${location.hostname}:4182/api/health`,{cache:'no-store',signal:AbortSignal.any([request.signal,AbortSignal.timeout(5000)])});
   if(!response.ok)throw Error(t('Unavailable'));const status=await response.json();
   if(statusRequest!==request||request.signal.aborted)return;
   const available=status.database==='available';$('parking-database').textContent=serviceStatus(available);$('parking-database').dataset.state=available?'available':'unavailable';
  }catch{if(statusRequest===request&&!request.signal.aborted){$('parking-database').textContent=t('Unavailable');$('parking-database').dataset.state='unavailable';}}
 };
 try{await Promise.all([health(),refreshParking(),refreshExcelWriteback()]);}
 finally{if(statusRequest===request)$('refresh-parking-status').disabled=false;}
}
$('refresh-parking-status').addEventListener('click',refreshStatus);
$('parking-help').addEventListener('click',()=>$('parking-help-dialog').showModal());
$('close-parking-help').addEventListener('click',()=>$('parking-help-dialog').close());
paintInventory();document.documentElement.dataset.parkingReady='true';document.dispatchEvent(new Event('trolley:ready'));
refreshStatus();
refreshSchedulingPriorities();
const schedulingPoll=setInterval(()=>{if(!document.hidden)refreshSchedulingPriorities();},15000);
window.addEventListener('pagehide',()=>{clearInterval(schedulingPoll);clearTimeout(schedulingExpiryTimer);schedulingRequest?.abort();});
document.addEventListener('visibilitychange',()=>{
 if(document.hidden||stopped)return;
 paintSchedulingPriorities();refreshSchedulingPriorities();
});
const statusWatcher=new MutationObserver(()=>{
 const label=$('excel-writeback-status'),summary=$('dashboard-write-status');
 summary.textContent=label.textContent;summary.dataset.state=label.dataset.state;
 const incoming=$('incoming-state').dataset.state,outgoing=$('outgoing-state').dataset.state;
 const warning=$('dashboard-workflow-warning');warning.hidden=![incoming,outgoing].some(state=>state&&state!=='available');
 warning.textContent=t('Incoming / outgoing work needs checking');
});
statusWatcher.observe($('excel-writeback-status'),{subtree:true,childList:true,attributes:true,characterData:true});
for(const id of ['incoming-state','outgoing-state'])statusWatcher.observe($(id),{subtree:true,childList:true,attributes:true,characterData:true});
$('system-status-open').addEventListener('click',()=>$('system-status-dialog').showModal());
$('system-status-close').addEventListener('click',()=>$('system-status-dialog').close());
$('system-status-dialog').addEventListener('click',event=>{
 if(event.target.closest('#incoming-open,#outgoing-open,#excel-open,#placement-confirm,#release-confirm'))$('system-status-dialog').close();
});
function paintSchedulingPriorities(){
 if(schedulingExpires&&Date.now()>=schedulingExpires){
  schedulingPriorities=[];schedulingExpires=0;clearTimeout(schedulingExpiryTimer);
  if(schedulingData)schedulingData={...schedulingData,status:'stale'};
  $('finishing-feed-status').textContent=t('Finishing priorities unavailable');$('finishing-feed-status').dataset.state='unavailable';
 }
 const collection=collectionView(parkingConnected?positions:[],schedulingData);
 if(collection!==null){if(!parkingConnected)collection.status='unavailable';paintCollectionQueues(collection);return;}
 $('collection-message').hidden=true;$('collection-routing-status').textContent='';$('collection-unassigned').hidden=true;$('collection-unassigned-jobs').replaceChildren();
 paintCollectionPanels({status:'unavailable',lines:{OE:[],IAM:[]},unassigned:[],blocked:[]});
 for(const p of positions){
  const button=buttons.get(p.id),priority=parkingConnected?priorityForPosition(p,schedulingPriorities):null;
  const marker=button.querySelector('.slot-priority');marker.hidden=!priority;
  if(priority){button.dataset.priority=String(priority.rank);marker.textContent='#'+priority.rank;
   const base=button.title.replace(/ · (Priority|ลำดับงาน) [123]$/,'');button.title=base+' · '+t`Priority ${priority.rank}`;button.setAttribute('aria-label',button.title);
  }else{delete button.dataset.priority;button.title=button.title.replace(/ · (Priority|ลำดับงาน) [123]$/,'');button.setAttribute('aria-label',button.title);}
 }
 const strip=$('priority-jobs');strip.hidden=false;strip.replaceChildren();
 for(const priority of schedulingPriorities){
  const slot=parkingConnected?locatePriority(positions,priority):null;
  const card=document.createElement('button');card.type='button';card.className='priority-job';card.dataset.rank=String(priority.rank);
  card.disabled=!slot;
  const rank=document.createElement('b');rank.className='priority-job-rank';rank.textContent='#'+priority.rank;
  const content=document.createElement('span'),wo=document.createElement('strong'),model=document.createElement('small');
  wo.textContent=priority.workOrder;model.textContent=priority.description;content.append(wo,model);
  const destination=document.createElement('span');destination.className='priority-job-position';destination.textContent=slot??t('Not in parking');
  card.append(rank,content,destination);card.title=priority.description+' · '+t`Priority ${priority.rank}`;
  if(slot)card.addEventListener('click',()=>{selected=slot;paintSelection();buttons.get(slot).focus();});
  strip.append(card);
 }
 if(!schedulingPriorities.length){const empty=document.createElement('p');empty.className='priority-empty';empty.textContent=t('Priority colours appear when Finishing Scheduling has current ranked work.');strip.append(empty);}
}
async function refreshSchedulingPriorities(){
 schedulingRequest?.abort();const request=new AbortController();schedulingRequest=request;
 try{
  const response=await fetch(`http://${location.hostname}:4182/api/finishing`,{cache:'no-store',signal:AbortSignal.any([request.signal,AbortSignal.timeout(5000)])});
  if(!response.ok)throw Error();const data=await response.json();
  if(schedulingRequest!==request||request.signal.aborted)return;
  schedulingData=data;
  schedulingPriorities=normalizePriorities(data);schedulingExpires=Date.parse(data.expiresAt)||0;
  clearTimeout(schedulingExpiryTimer);
  if(schedulingExpires>Date.now())schedulingExpiryTimer=setTimeout(paintSchedulingPriorities,schedulingExpires-Date.now()+1);
  const ready=data.status==='available'&&schedulingExpires>Date.now();
  $('finishing-feed-status').textContent=t(ready?'Finishing priorities connected':data.status==='loading'?'Loading Finishing priorities…':'Finishing priorities unavailable');
  $('finishing-feed-status').dataset.state=ready?'available':'unavailable';
 }catch{if(schedulingRequest!==request||request.signal.aborted)return;schedulingData={status:'unavailable',collection:{status:'unavailable',schema:1,items:[],blocked:[]}};schedulingPriorities=[];schedulingExpires=0;clearTimeout(schedulingExpiryTimer);$('finishing-feed-status').textContent=t('Finishing priorities unavailable');$('finishing-feed-status').dataset.state='unavailable';}
 paintSchedulingPriorities();
}
function locateCollectionCart(item){
 if(!parkingConnected||Date.now()>=schedulingExpires)return paintSchedulingPriorities();
 const current=collectionView(positions,schedulingData)?.items.find(candidate=>candidate.positionId===item.positionId&&candidate.assignmentId===item.assignmentId);
 if(!current)return paintSchedulingPriorities();
 selected=item.positionId;paintSelection();buttons.get(selected).focus();
 try{localStorage.setItem(storageKey,selected);}catch{}
}
function collectionButton(item,compact=false){
 const button=document.createElement('button');button.type='button';button.className=compact?'collection-following-cart':'collection-next-cart';button.dataset.position=item.positionId;
 button.setAttribute('aria-label',t`Show ${item.positionId} on map`);button.title=[item.workOrder,item.description,`${item.quantity} ${unit(item.unit)}`,t`Scheduling rank ${item.planRank}`].join(' · ');
 const position=document.createElement('strong');position.className='collection-location';position.textContent=item.positionId;
 const details=document.createElement('span');details.className='collection-cart-details';
 const model=document.createElement('b');model.textContent=identifyModel({description:item.description})?.label||item.description||item.materialCode;
 const order=document.createElement('small');order.textContent=item.workOrder;
 const qty=document.createElement('span');qty.className='collection-quantity';qty.textContent=`${item.quantity} ${unit(item.unit)}`;
 details.append(model,order);
 if(item.locationBasis==='assigned'){const basis=document.createElement('small');basis.className='collection-assigned-label';basis.textContent=t('Assigned space in Excel; check the cart is there.');details.append(basis);}
 button.append(position,details,qty);button.addEventListener('click',()=>locateCollectionCart(item));return button;
}
function paintCollectionPanels(view){
 for(const line of ['OE','IAM']){
  const slug=line.toLowerCase(),queue=view.lines[line],next=$('collection-'+slug+'-next'),following=$('collection-'+slug+'-following'),recorded=$('collection-'+slug+'-recorded');
  const ready=parkingConnected&&view.status==='available';
  next.replaceChildren();following.replaceChildren();recorded.replaceChildren();$('collection-'+slug+'-count').textContent=!ready?t('Checking collection data'):!queue.length&&view.unassigned.length?t('Line not confirmed'):t`${queue.length} waiting carts`;
  const purpose=document.createElement('p');purpose.className='collection-purpose';purpose.textContent=t('Carts to collect for this line');next.append(purpose);
  if(queue.length){
   const caption=document.createElement('span');caption.className='collection-next-label';caption.textContent=t('Collect this cart first');next.append(caption,collectionButton(queue[0]));
   const basis=document.createElement('small');basis.className='collection-location-note';basis.textContent=t(queue[0].locationBasis==='assigned'?'Assigned space in Excel; check the cart is there.':'Recorded parked cart.');next.append(basis);
   for(const item of queue.slice(1,3)){const row=document.createElement('li');row.append(collectionButton(item,true));following.append(row);}
  }else{
   const text=document.createElement('p');text.className='collection-empty';text.textContent=t(!parkingConnected?'Parking data could not be checked. No collection instruction is available.':!ready?'The collection queue is not confirmed yet. Wait for current Excel data before collecting a cart.':view.unassigned.length?'Waiting carts have no confirmed OE/IAM destination. Check the unassigned-cart list.':'The current records show no cart waiting to enter this line.');next.append(text);
  }
  const seen=view.blocked.filter(item=>item.reason==='drawn'&&item.recordedLines.includes(line));
  for(const item of seen.slice(0,2)){const text=document.createElement('p');text.textContent=t`Already recorded in Grinding: ${item.positionId} · ${item.workOrder}`;recorded.append(text);}
 }
}
function paintCollectionQueues(view){
 for(const position of positions){
  const button=buttons.get(position.id),item=view.items.find(item=>item.positionId===position.id),rank=item?.collectionRank;
  const marker=button.querySelector('.slot-priority');marker.hidden=!rank||rank>3;
  button.title=button.title.replace(/ · (Priority|ลำดับงาน) [123]$/,'');
  if(rank&&rank<=3){button.dataset.priority=String(rank);marker.textContent='#'+rank;button.title+=' · '+t`Priority ${rank}`;}else delete button.dataset.priority;
  button.setAttribute('aria-label',button.title);
 }
 paintCollectionPanels(view);
 const strip=$('priority-jobs');strip.replaceChildren();strip.hidden=true;
 const shared=$('collection-unassigned-jobs');shared.replaceChildren();$('collection-unassigned').hidden=!view.unassigned.length;$('collection-unassigned-title').textContent=t('Carts without an OE/IAM destination');
 for(const item of view.unassigned)shared.append(collectionButton(item,true));
 const message=$('collection-message');message.hidden=false;
 message.textContent=t(view.status!=='available'?'Collection recommendations await current Excel and parking records.':view.unassigned.length?'Some waiting carts have no OE/IAM route in the routing Excel. They remain in the shared list.':view.items.length?'Collection order follows the saved Finishing schedule for carts with recorded spaces.':'No parked load is currently waiting in the Finishing schedule.');
 $('collection-routing-status').textContent=t(schedulingData?.collection?.routingStatus==='available'?'Line routing is read from the configured WIP Finishing workbook.':'Routing workbook unavailable. Waiting carts remain unassigned.');
}
const poll=setInterval(()=>{if(!document.hidden){refreshParking();refreshExcelWriteback();}},5000);
window.addEventListener('pagehide',()=>{stopped=true;clearInterval(poll);statusRequest?.abort();parkingRequest?.abort();});

let checkPosition=null,savingCheck=false,pendingCheck=null,historyRequest=null,historyPosition=null,historyCursor=null;
function updateCheckLoad(){const occupied=$('check-status').value==='occupied';$('check-load').hidden=!occupied;$('check-load').disabled=!occupied;}
$('check-status').addEventListener('change',updateCheckLoad);
$('initial-check-open').addEventListener('click',()=>{
 const position=positions.find(p=>p.id===selected);
 if(!parkingConnected||!initialCheckEnabled||!canCheck(position))return;
 checkPosition={id:position.id,version:position.version};pendingCheck=null;
 $('initial-check-form').reset();updateCheckLoad();$('check-fields').disabled=false;$('check-save').disabled=false;
 $('initial-check-title').textContent=t`Initial check · ${position.id}`;$('check-message').textContent=t('Only save after checking the actual space.');
 $('initial-check-dialog').showModal();
});
$('check-close').addEventListener('click',()=>{if(!savingCheck)$('initial-check-dialog').close();});
$('initial-check-dialog').addEventListener('cancel',event=>{if(savingCheck)event.preventDefault();});
$('initial-check-form').addEventListener('submit',async event=>{
 event.preventDefault();if(savingCheck||!checkPosition)return;
 const value={expectedVersion:checkPosition.version,status:$('check-status').value,reportedBy:$('check-staff').value.trim(),reason:$('check-reason').value.trim(),load:null};
 if(value.status==='occupied')value.load={workOrder:$('check-work-order').value.trim(),materialCode:$('check-material').value.trim()||null,description:$('check-description').value.trim()||null,quantity:$('check-quantity').value,unit:$('check-unit').value};
 const fingerprint=JSON.stringify(value);
 if(!pendingCheck||pendingCheck.fingerprint!==fingerprint)pendingCheck={fingerprint,requestId:crypto.randomUUID()};
 savingCheck=true;$('check-fields').disabled=true;$('check-close').disabled=true;$('check-save').disabled=true;$('check-message').textContent=t('Saving check…');
 let conflict=false;
 try{
  const response=await fetch(`http://${location.hostname}:4182/api/parking/${checkPosition.id}/initial-check`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...value,requestId:pendingCheck.requestId}),signal:AbortSignal.timeout(15000)});
  const result=await response.json();
  if(!response.ok){conflict=response.status===409;throw Error(typeof result.error==='string'?result.error:t('Could not save. Keep your details and retry.'));}
  if(result.storage!=='sqlserver'||result.positionId!==checkPosition.id||result.version!==checkPosition.version+1)throw Error(t('Save result could not be verified. Retry the same check or refresh to verify.'));
  $('initial-check-dialog').close();pendingCheck=null;await refreshParking();
 }catch(error){$('check-message').textContent=error.name==='TimeoutError'||error.name==='TypeError'?t('Connection lost. The check may have saved. Retry the same details safely, or close and refresh to verify.'):t(error.message);if(conflict)await refreshParking();}
 finally{savingCheck=false;$('check-fields').disabled=false;updateCheckLoad();$('check-close').disabled=false;$('check-save').disabled=conflict;}
});
function closeHistory(){historyRequest?.abort();$('parking-history-dialog').close();}
$('parking-history-close').addEventListener('click',closeHistory);
$('parking-history-dialog').addEventListener('close',()=>historyRequest?.abort());
$('parking-history-open').addEventListener('click',()=>{
 if(!parkingConnected)return;
 historyPosition=selected;historyCursor=null;$('parking-history-items').replaceChildren();$('parking-history-title').textContent=t`Check history · ${historyPosition}`;
 $('parking-history-dialog').showModal();loadParkingHistory();
});
$('parking-history-more').addEventListener('click',loadParkingHistory);
async function loadParkingHistory(){
 historyRequest?.abort();const request=new AbortController();historyRequest=request;
 $('parking-history-more').disabled=true;$('parking-history-message').textContent=t('Reading saved history…');
 try{
  const response=await fetch(`http://${location.hostname}:4182/api/parking/${historyPosition}/history${historyCursor?`?before=${historyCursor}`:''}`,{cache:'no-store',signal:AbortSignal.any([request.signal,AbortSignal.timeout(5000)])});
  if(!response.ok)throw Error(t('Unavailable'));const data=await response.json();
  if(!Array.isArray(data.items)||data.items.length>20)throw Error(t('Invalid history'));
  if(historyRequest!==request||request.signal.aborted)return;
  for(const item of data.items){const row=document.createElement('li');const heading=document.createElement('strong');heading.textContent=`${labels[item.after?.status]??t('Checked')} · ${item.reportedBy}`;
   const note=document.createElement('p');note.textContent=t(item.reason);
   const time=document.createElement('small');time.textContent=new Date(item.recordedAt).toLocaleString(dateLocale,{timeZone:'Asia/Bangkok',hour12:false})+t(' Bangkok');
   row.append(heading,note,time);$('parking-history-items').append(row);
  }
  historyCursor=Number.isSafeInteger(data.nextBefore)&&data.nextBefore>0?data.nextBefore:null;
  $('parking-history-more').hidden=!historyCursor;$('parking-history-message').textContent=$('parking-history-items').children.length?t('Saved checks are listed newest first.'):t('No checks have been saved for this space.');
 }catch{if(!request.signal.aborted){$('parking-history-message').textContent=t('History could not be read. Close and reopen to retry.');$('parking-history-more').hidden=true;}}
 finally{if(historyRequest===request)$('parking-history-more').disabled=false;}
}

let excelRequest=null,excelData=null;
const bangkokTime=value=>new Date(value).toLocaleString(dateLocale,{timeZone:'Asia/Bangkok',hour12:false})+t(' Bangkok');
$('excel-close').addEventListener('click',()=>$('excel-records-dialog').close());
$('excel-open').addEventListener('click',()=>{$('excel-records-dialog').showModal();paintExcelRows();if(!$('excel-source').options.length)loadExcelSources();});
$('excel-source').addEventListener('change',loadExcelRecords);
$('excel-search').addEventListener('input',paintExcelRows);
$('excel-reload').addEventListener('click',()=>{$('excel-source').options.length?loadExcelRecords():loadExcelSources();});
function paintExcelRows(){
 $('excel-record-list').replaceChildren();if(!excelData)return;
 const query=$('excel-search').value.trim().toLowerCase();
 const matches=excelData.records.filter(r=>[r.workOrder,r.materialCode,r.description].filter(Boolean).join(' ').toLowerCase().includes(query));
 for(const record of matches){
  const row=document.createElement('article');row.className='excel-record';
  const details=document.createElement('div'),heading=document.createElement('strong'),description=document.createElement('p'),reference=document.createElement('small');
  heading.textContent=`${record.workOrder} · ${record.quantity} ${unit(record.unit)}`;
  description.textContent=[record.materialCode,record.description].filter(Boolean).join(' / ')||t('No material / description recorded');
  reference.textContent=t`${excelData.sheet} · Row ${record.row}${record.occurrences>1?t` · Same order appears in ${record.occurrences} saved rows`:''}`;
  details.append(heading,description,reference);
  const use=document.createElement('button');use.type='button';use.textContent=t`Use details for ${selected}`;
  const place=positions.find(p=>p.id===selected);use.disabled=!parkingConnected||!initialCheckEnabled||place.status!=='needs-check';
  use.addEventListener('click',()=>{
   const current=positions.find(p=>p.id===selected);
   if(!parkingConnected||!initialCheckEnabled||current.status!=='needs-check'){$('excel-message').textContent=t('This space is no longer eligible for an initial check. Close and review its current parking status.');paintExcelRows();return;}
   $('excel-records-dialog').close();$('initial-check-open').click();
   $('check-status').value='occupied';updateCheckLoad();$('check-work-order').value=record.workOrder;
   $('check-material').value=(record.materialCode??'').slice(0,40);$('check-description').value=(record.description??'').slice(0,200);
   $('check-quantity').value=record.quantity;$('check-unit').value=record.unit;
   $('check-reason').value=t`Initial inventory; details from ${excelData.filename} / ${excelData.sheet}, row ${record.row}.`;
   $('check-message').textContent=t('Check that this is the actual load in the selected space. Adjust the quantity to this cart, enter your name and confirm the physical check before saving.');
  });
  row.append(details,use);$('excel-record-list').append(row);
 }
 if(!matches.length){const message=document.createElement('p');message.textContent=query?t('No matching work in the latest 100 valid rows.'):t('No saved rows with a valid work order and positive quantity.');$('excel-record-list').append(message);}
}
async function loadExcelSources(){
 try{
  const response=await fetch(`http://${location.hostname}:4182/api/excel/sources`,{cache:'no-store',signal:AbortSignal.timeout(5000)});if(!response.ok)throw Error(t('Unavailable'));const data=await response.json();
  if(!Array.isArray(data.sources))throw Error(t('Invalid source list'));$('excel-source').replaceChildren();
  for(const source of data.sources){if(typeof source.id!=='string'||!Array.isArray(source.sheets))throw Error(t('Invalid source'));for(const sheet of source.sheets){const option=document.createElement('option');option.value=JSON.stringify([source.id,sheet]);option.textContent=`${t(source.label)} / ${sheet}`;$('excel-source').append(option);}}
  if(!$('excel-source').options.length){$('excel-message').textContent=t('No local Excel sources are configured on this PC.');return;}
  await loadExcelRecords();
 }catch{$('source-read').textContent=t('Unavailable');$('excel-message').textContent=t('Excel sources could not be read. Reload saved rows to retry.');}
}
async function loadExcelRecords(){
 if(!$('excel-source').value)return;
 excelRequest?.abort();const request=new AbortController();excelRequest=request;excelData=null;$('excel-record-list').replaceChildren();$('excel-read-info').textContent='';$('excel-reload').disabled=true;
 $('excel-message').textContent=t('Reading saved rows. No parking positions are being changed…');$('source-read').textContent=t('Reading…');
 const [source,sheet]=JSON.parse($('excel-source').value);
 try{
  const query=new URLSearchParams({source,sheet});
  const response=await fetch(`http://${location.hostname}:4182/api/excel/records?${query}`,{cache:'no-store',signal:AbortSignal.any([request.signal,AbortSignal.timeout(45000)])});
  if(!response.ok)throw Error(t('Unavailable'));const data=await response.json();
  if(data.readOnly!==true||data.historicalOnly!==true||data.sourceId!==source||data.sheet!==sheet||!Array.isArray(data.records)||data.records.length>100||!Number.isFinite(Date.parse(data.readAt))||!Number.isFinite(Date.parse(data.fileModifiedAt)))throw Error(t('Invalid saved records'));
  for(const r of data.records)if(typeof r.workOrder!=='string'||!/^60[0-9]{7}$/.test(r.workOrder)||typeof r.quantity!=='string'||!Number.isFinite(Number(r.quantity))||Number(r.quantity)<=0||r.unit!=='sets'||!Number.isInteger(r.row)||r.row<2)throw Error(t('Invalid saved row'));
  if(excelRequest!==request||request.signal.aborted)return;
  excelData=data;$('source-read').textContent=new Date(data.readAt).toLocaleTimeString(dateLocale,{timeZone:'Asia/Bangkok',hour12:false})+t(' Bangkok');$('source-read').title=`${data.filename} / ${data.sheet}. ${bangkokTime(data.readAt)}`;
  $('excel-message').textContent=t`Showing latest ${data.records.length} of ${data.totalValidRows} valid saved rows.${data.invalidRows?t` ${data.invalidRows} rows with missing or invalid quantities were excluded.`:''}`;
  $('excel-read-info').textContent=t`${data.filename} / ${data.sheet} · Read ${bangkokTime(data.readAt)} · Local file saved ${bangkokTime(data.fileModifiedAt)}. SharePoint sync freshness is not independently verified.`;
  paintExcelRows();
 }catch{if(excelRequest===request&&!request.signal.aborted){excelData=null;$('excel-record-list').replaceChildren();$('source-read').textContent=t('Unavailable');$('source-read').removeAttribute('title');$('excel-message').textContent=t('Saved Excel rows could not be read. No parking records changed. Retry after the file is saved and available locally.');}}
 finally{if(excelRequest===request)$('excel-reload').disabled=false;}
}
loadExcelSources();

let incomingData=null,incomingRequest=null,incomingCursor=null;
function paintIncomingSummary(){
 $('incoming-state').dataset.state=!incomingData?'unavailable':incomingData.status==='monitoring'?(incomingData.allocationMode==='automatic'&&!incomingData.liveStartedAt?'pending':'available'):incomingData.status;
 const statuses={'not-started':t('Waiting for the first saved Station 1 read'),monitoring:t('Watching saved Station 1 rows'),review:t('Station 1 source needs review'),unavailable:t('Station 1 source unavailable')};
 $('incoming-state').textContent=incomingData?statuses[incomingData.status]:t('Incoming records unavailable');
 if(incomingData?.allocationMode==='automatic'&&incomingData.status==='monitoring'&&!incomingData.liveStartedAt)$('incoming-state').textContent=t('Automatic assignment awaits supervised live start and checked spaces.');
 $('incoming-counts').textContent=incomingData?t`${incomingData.counts.pending} new · ${incomingData.counts.review} need review`:t('Counts unavailable');
}
function renderIncomingItems(items,append=false){
 if(!append)$('incoming-list').replaceChildren();
 if(!items.length&&!append){const empty=document.createElement('p');empty.textContent=incomingData?.baselineAt?t('No new saved rows since the baseline. Historical rows remain in Excel records.'):t('Waiting for the first saved read to establish a historical baseline.');$('incoming-list').append(empty);}
 for(const item of items){
  const row=document.createElement('article');row.className='incoming-record';const title=document.createElement('strong'),detail=document.createElement('p'),reason=document.createElement('p'),meta=document.createElement('small');
  title.textContent=`${item.kind==='review'?t('Needs review'):t('New saved row')} · ${item.record.workOrder||t('Order not recorded')}`;
  detail.textContent=[item.record.materialCode,item.record.description,item.record.quantity?`${item.record.quantity} ${unit(item.record.unit??'sets')}`:null].filter(Boolean).join(' / ')||t('Current load details are incomplete.');
  reason.textContent=t(item.reason);meta.textContent=t`Scan Mould · Row ${item.record.row} · Observed ${bangkokTime(item.observedAt)}`;
  row.append(title,detail,reason,meta);
  if(item.kind==='pending'&&incomingData?.allocationMode!=='automatic'){
   const review=document.createElement('button');review.type='button';review.className='incoming-review';review.textContent=t('Review & reserve');review.disabled=incomingData?.status!=='monitoring'||incomingData?.placementEnabled!==true;
   review.addEventListener('click',()=>openPlacement('reserve',item));row.append(review);
  }
  $('incoming-list').append(row);
 }
}
async function refreshIncoming(older=false){
 incomingRequest?.abort();const request=new AbortController();incomingRequest=request;$('incoming-reload').disabled=true;$('incoming-more').disabled=true;
 try{
  const response=await fetch(`http://${location.hostname}:4182/api/incoming${older&&incomingCursor?`?before=${incomingCursor}`:''}`,{cache:'no-store',signal:AbortSignal.any([request.signal,AbortSignal.timeout(5000)])});
  if(!response.ok)throw Error(t('Unavailable'));const data=await response.json();
  if(data.storage!=='sqlserver'||data.source!=='station1'||data.sheet!=='Scan Mould'||!['not-started','monitoring','review','unavailable'].includes(data.status)||!data.counts||!['pending','review'].every(k=>Number.isInteger(data.counts[k])&&data.counts[k]>=0)||!Array.isArray(data.items)||data.items.length>50)throw Error(t('Invalid incoming records'));
  for(const item of data.items)if(!item||!Number.isSafeInteger(item.id)||item.id<1||!['pending','review'].includes(item.kind)||typeof item.reason!=='string'||!item.record||typeof item.record.workOrder!=='string'||!Number.isInteger(item.record.row)||!Number.isFinite(Date.parse(item.observedAt)))throw Error(t('Invalid incoming row'));
  if(request.signal.aborted||incomingRequest!==request)return;
  incomingData=data;incomingCursor=Number.isSafeInteger(data.nextBefore)&&data.nextBefore>0?data.nextBefore:null;
  paintIncomingSummary();renderIncomingItems(data.items,older);
  $('incoming-message').textContent=t(data.error)|| (data.status==='review'?t('Saved source edits or missing rows require review. The historical baseline has been retained.'):data.allocationMode==='automatic'?t('New completed rows are assigned automatically after live start. Waiting rows need a confirmed free space and enabled Excel writing.'):t('Only later completed rows enter this queue. Review a pending row to reserve a confirmed free position.'));
  $('incoming-read-info').textContent=[data.baselineAt?t`Baseline ${bangkokTime(data.baselineAt)}`:t('Baseline not established'),data.lastReadAt?t`Last successful read ${bangkokTime(data.lastReadAt)}`:null,data.sourceSavedAt?t`Local file saved ${bangkokTime(data.sourceSavedAt)}`:null].filter(Boolean).join(' · ')+t('. SharePoint sync freshness is not independently verified.');
  $('incoming-more').hidden=!incomingCursor;
 }catch{
  if(request.signal.aborted||incomingRequest!==request)return;
  incomingData=null;incomingCursor=null;paintIncomingSummary();$('incoming-list').replaceChildren();$('incoming-more').hidden=true;$('incoming-read-info').textContent='';$('incoming-message').textContent=t('Incoming records could not be read. Existing SQL observations are retained. Refresh to retry.');
 }finally{if(incomingRequest===request){$('incoming-reload').disabled=false;$('incoming-more').disabled=false;}}
}
$('incoming-open').addEventListener('click',()=>{$('incoming-dialog').showModal();refreshIncoming();});
$('incoming-close').addEventListener('click',()=>$('incoming-dialog').close());
$('incoming-reload').addEventListener('click',()=>refreshIncoming());
$('incoming-more').addEventListener('click',()=>refreshIncoming(true));
refreshIncoming();
let incomingPoll=setInterval(()=>{if(!document.hidden&&!stopped&&!$('incoming-dialog').open)refreshIncoming();},10000);
window.addEventListener('pagehide',()=>{clearInterval(incomingPoll);incomingRequest?.abort();});

let placementData=null,placementContext=null,placementPending=null,placementSaving=false,placementSerial=0,lastPlacementStaff='';
const uuidPattern=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
async function getPlacements(){
 const response=await fetch(`http://${location.hostname}:4182/api/placements`,{cache:'no-store',signal:AbortSignal.timeout(5000)});
 if(!response.ok)throw Error(t('Reservation details could not be read. Refresh to retry.'));const data=await response.json();
 if(data.storage!=='sqlserver'||typeof data.sourceReady!=='boolean'||!Array.isArray(data.availablePositions)||data.availablePositions.length>50||!Array.isArray(data.reservations)||data.reservations.length>50)throw Error(t('Invalid reservation details'));
 const ids=new Set();for(const p of data.availablePositions){if(!isPositionId(p.id)||ids.has(p.id)||!Number.isInteger(p.version)||p.version<0)throw Error(t('Invalid available space'));ids.add(p.id);}
 for(const r of data.reservations)if(!uuidPattern.test(r.assignmentId)||!isPositionId(r.positionId)||!Number.isInteger(r.version)||r.version<0||typeof r.workOrder!=='string'||typeof r.quantity!=='string'||!Number.isFinite(Number(r.quantity))||Number(r.quantity)<=0||!['sets','pcs'].includes(r.unit)||typeof r.canConfirm!=='boolean')throw Error(t('Invalid reservation'));
 return data;
}
function renderReservations(){
 $('reservations-list').replaceChildren();$('placement-confirm').disabled=!placementData?.reservations.length;
 $('placement-confirm').textContent=t`Reservations (${placementData?.reservations.length??0})`;
 if(!placementData)return;
 if(!placementData.reservations.length){const empty=document.createElement('p');empty.textContent=t('No spaces are currently reserved. Confirmed placements appear as Occupied on the map.');$('reservations-list').append(empty);}
 for(const reservation of placementData.reservations){
  const row=document.createElement('article');row.className='reservation-record';const title=document.createElement('strong'),details=document.createElement('p'),actions=document.createElement('div');actions.className='inventory-actions';
  title.textContent=`${reservation.positionId} · ${reservation.workOrder}`;details.textContent=t`${reservation.quantity} ${unit(reservation.unit)} · Reserved ${bangkokTime(reservation.startedAt)}`;
  if(reservation.automatic){const note=document.createElement('p');note.textContent=instructionSummary(reservation);row.append(title,details,note);$('reservations-list').append(row);continue;}
  const confirm=document.createElement('button');confirm.type='button';confirm.textContent=t`Confirm parked at ${reservation.positionId}`;confirm.disabled=!reservation.canConfirm;confirm.addEventListener('click',()=>openPlacement('confirm',reservation));
  const cancel=document.createElement('button');cancel.type='button';cancel.textContent=t`Cancel ${reservation.positionId} reservation`;cancel.addEventListener('click',()=>openPlacement('cancel',reservation));
  actions.append(confirm,cancel);row.append(title,details);
  if(!reservation.canConfirm){const warning=document.createElement('p');warning.textContent=t('The source needs a fresh check or review. Keep the reservation if the cart is parked; cancel only when the space is empty.');row.append(warning);}
  row.append(actions);$('reservations-list').append(row);
 }
}
async function refreshPlacements(){
 try{placementData=await getPlacements();$('reservations-message').textContent=placementData.allocationMode==='automatic'?t('Automatic assignments stay held. Workers follow the saved position in Excel; no website placement click is needed.'):t('Reservations remain held until a worker confirms placement or cancels an empty reservation.');if(placementData.allocationMode==='automatic')$('placement-requirement').textContent=t('The program assigns a free space and writes column M. Workers follow Excel; the website displays assignments.');}
 catch(error){placementData=null;$('reservations-message').textContent=t(error.message);}
 renderReservations();
}
async function showReservations(message=''){
 $('reservations-dialog').showModal();await refreshPlacements();if(message)$('reservations-message').textContent=message;
}
async function loadPlacementContext(){
 const context=placementContext,serial=++placementSerial;if(!context)return;
 $('placement-save').disabled=true;$('placement-refresh').disabled=true;$('placement-message').textContent=t('Checking saved reservation and available spaces…');
 try{
  const data=await getPlacements();if(context.action==='reserve')await refreshParking();if(placementContext!==context||placementSerial!==serial||!$('placement-dialog').open)return;
  if(context.action==='reserve'){
   const previous=$('placement-position').value;$('placement-position').replaceChildren();context.available=rankParkingSuggestions(data.availablePositions,parkingConnected?positions:[],context.item.record);
   for(const [index,p] of context.available.entries()){const option=document.createElement('option');option.value=p.id;option.textContent=`${p.id}${index===0?t(' · Suggested'):''}`;$('placement-position').append(option);}
   if(context.available.some(p=>p.id===previous))$('placement-position').value=previous;
   paintPlacementAdvice();
   $('placement-save').disabled=!data.sourceReady||!context.available.length;
   $('placement-message').textContent=!context.available.length?t('No confirmed free spaces. Check the initial inventory before reserving.'):!data.sourceReady?t('Station 1 needs a fresh saved read or source review before reserving.'):t('One Excel row is one whole cart load. Check the full quantity on this cart. If it is split across carts, stop and ask the supervisor.');
  }else{
   const reservation=data.reservations.find(r=>r.assignmentId===context.reservation.assignmentId);
   if(!reservation)throw Error(t('This reservation is no longer active. Close and refresh the map.'));
   context.reservation=reservation;$('placement-save').disabled=context.action==='confirm'&&!reservation.canConfirm;
   $('placement-message').textContent=context.action==='cancel'?t('Check that the space is physically empty. This cannot cancel an occupied placement.'):reservation.canConfirm?t('Confirm only after parking the correct cart in this space.'):t('The source changed or needs review. Keep the space reserved while the cart is parked.');
  }
 }catch(error){if(placementContext===context&&placementSerial===serial)$('placement-message').textContent=t(error.message);}
 finally{if(placementContext===context&&placementSerial===serial)$('placement-refresh').disabled=false;}
}
function openPlacement(action,item){
 if(placementSaving)return;
 $('placement-advice').textContent='';
 if(action==='reserve'&&(incomingData?.status!=='monitoring'||item.kind!=='pending'))return;
 $('incoming-dialog').close();$('reservations-dialog').close();$('placement-form').reset();$('placement-fields').disabled=false;$('placement-close').disabled=false;
 placementContext=action==='reserve'?{action,item,available:[]}:{action,reservation:item};placementPending=null;
 $('placement-staff').value=lastPlacementStaff;$('placement-position-label').hidden=action!=='reserve';$('placement-quantity-label').hidden=action!=='reserve';
 $('placement-position').disabled=action!=='reserve';$('placement-quantity').disabled=action!=='reserve';
 if(action==='reserve'){
  $('placement-title').textContent=t('Review incoming load');$('placement-record').textContent=t`${item.record.workOrder} · ${[item.record.materialCode,item.record.description].filter(Boolean).join(' / ')} · Excel quantity ${item.record.quantity} ${unit(item.record.unit)} · Row ${item.record.row}`;
  $('placement-quantity').value=item.record.quantity;$('placement-quantity').max=item.record.quantity;$('placement-quantity').readOnly=true;
  $('placement-reason').value=t('Reviewed the incoming load and actual cart quantity');$('placement-check-label').textContent=t('I verified the work order and actual quantity on this cart.');$('placement-save').textContent=t('Reserve selected space');
 }else{
  $('placement-title').textContent=action==='confirm'?t`Confirm parked at ${item.positionId}`:t`Cancel ${item.positionId} reservation`;
  $('placement-record').textContent=`${item.positionId} · ${item.workOrder} · ${item.quantity} ${unit(item.unit)}`;
  $('placement-reason').value=action==='confirm'?t('Cart parked and physically checked'):t('Space physically empty; reservation cancelled');
  $('placement-check-label').textContent=action==='confirm'?t`I parked the correct cart at ${item.positionId} and checked its load.`:t`${item.positionId} is physically empty; this cart is not parked there.`;
  $('placement-save').textContent=action==='confirm'?t('Confirm cart is parked'):t('Cancel empty reservation');
 }
 $('placement-refresh').textContent=action==='reserve'?t('Refresh availability'):t('Refresh reservation');$('placement-dialog').showModal();loadPlacementContext();
}
$('placement-close').addEventListener('click',()=>{if(!placementSaving){placementSerial++;$('placement-dialog').close();}});
$('placement-dialog').addEventListener('cancel',e=>{if(placementSaving)e.preventDefault();else placementSerial++;});
$('placement-refresh').addEventListener('click',()=>{$('placement-checked').checked=false;loadPlacementContext();});
$('placement-form').addEventListener('submit',async event=>{
 event.preventDefault();if(placementSaving||!placementContext)return;const context=placementContext;
 const value={reportedBy:$('placement-staff').value.trim(),reason:$('placement-reason').value.trim(),physicalChecked:$('placement-checked').checked};
 let path;
 if(context.action==='reserve'){
  const position=context.available.find(p=>p.id===$('placement-position').value);if(!position)return;
  Object.assign(value,{eventId:context.item.id,positionId:position.id,expectedVersion:position.version,quantity:$('placement-quantity').value});path='reserve';
 }else{value.expectedVersion=context.reservation.version;path=`${context.reservation.assignmentId}/${context.action}`;}
 const fingerprint=JSON.stringify({path,value});if(!placementPending||placementPending.fingerprint!==fingerprint)placementPending={fingerprint,requestId:crypto.randomUUID()};
 placementSaving=true;$('placement-fields').disabled=true;$('placement-close').disabled=true;$('placement-save').disabled=true;$('placement-refresh').disabled=true;$('placement-message').textContent=t('Saving…');let conflict=false;
 try{
  const response=await fetch(`http://${location.hostname}:4182/api/placements/${path}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...value,requestId:placementPending.requestId}),signal:AbortSignal.timeout(15000)});const result=await response.json();
  if(!response.ok){conflict=response.status===409;throw Error(typeof result.error==='string'?result.error:t('The request could not be saved. Keep details and retry.'));}
  const expected=context.action==='reserve'?'reserved':context.action==='confirm'?'occupied':'available';
  if(result.storage!=='sqlserver'||result.status!==expected||result.version!==value.expectedVersion+1||!uuidPattern.test(result.assignmentId)||!isPositionId(result.positionId)||(context.action!=='reserve'&&result.assignmentId!==context.reservation.assignmentId)||(context.action==='reserve'&&result.positionId!==value.positionId))throw Error(t('Save result could not be verified. Retry the same request or refresh to check.'));
  lastPlacementStaff=value.reportedBy;placementPending=null;$('placement-dialog').close();await Promise.all([refreshParking(),refreshIncoming(),refreshPlacements(),refreshExcelWriteback()]);
  await showReservations(context.action==='reserve'?t`${result.positionId} is reserved. Park the correct cart, then confirm placement.`:context.action==='confirm'?t`${result.positionId} is now occupied. Placement time and worker check were saved. Check Excel column M status for the queued update.`:t`${result.positionId} is available again. The incoming row returns to the review queue if it is still current.`);
 }catch(error){$('placement-message').textContent=error.name==='TypeError'||error.name==='TimeoutError'?t('Connection lost. The request may have saved. Retry the same details safely or close and refresh to verify.'):t(error.message);}
 finally{placementSaving=false;$('placement-fields').disabled=false;$('placement-position').disabled=context.action!=='reserve';$('placement-quantity').disabled=context.action!=='reserve';$('placement-close').disabled=false;$('placement-save').disabled=conflict;$('placement-refresh').disabled=false;}
});
$('placement-confirm').addEventListener('click',()=>showReservations());
$('reservations-close').addEventListener('click',()=>$('reservations-dialog').close());
$('reservations-refresh').addEventListener('click',refreshPlacements);
refreshPlacements();
const placementPoll=setInterval(()=>{if(!document.hidden&&!stopped&&!$('placement-dialog').open&&!$('reservations-dialog').open)refreshPlacements();},10000);
window.addEventListener('pagehide',()=>clearInterval(placementPoll));

document.addEventListener('parking:released',()=>Promise.all([refreshParking(),refreshIncoming(),refreshPlacements()]));

function paintPlacementAdvice(){
 const context=placementContext;if(context?.action!=='reserve')return;
 const chosen=context.available.find(p=>p.id===$('placement-position').value);
 $('placement-advice').textContent=chosen?.match==='product'?t`Near ${chosen.nearPosition}: same material code. Keep each load in its own space.`:chosen?.match==='model'?t`Near ${chosen.nearPosition}: same model. Check the full product variant before finishing.`:t('First confirmed free space. No verified nearby product or model match.');
}
$('placement-position').addEventListener('change',paintPlacementAdvice);
function paintModelHighlights(){
 const matches=new Set(parkingConnected&&finishingFilter?finishingLoads(positions,finishingFilter).map(p=>p.id):[]);
 for(const [id,button] of buttons){if(matches.has(id))button.dataset.modelMatch='true';else delete button.dataset.modelMatch;}
}
function paintFinishing(){
 const picker=$('finishing-model'),all=parkingConnected?finishingLoads(positions):[];
 const groups=new Map();let unknown=0;
 for(const p of all){const m=identifyModel(p.assignment);if(m){const group=groups.get(m.key)??{...m,count:0};group.count++;groups.set(m.key,group);}else unknown++;}
 picker.replaceChildren();
 function option(value,label){const node=document.createElement('option');node.value=value;node.textContent=label;picker.append(node);}
 option('',t('All parked models'));
 for(const group of [...groups.values()].sort((a,b)=>a.label.localeCompare(b.label,undefined,{numeric:true})))option(group.key,`${group.label}${group.source==='sap-name'?' · SAP NAME':''} (${group.count})`);
 if(unknown)option('unidentified',t('Model not identified')+` (${unknown})`);
 // Keep a selected model even after its last load leaves: never silently show other models.
 if(finishingFilter&&![...picker.options].some(o=>o.value===finishingFilter))option(finishingFilter,finishingFilter.replace(':',' ')+' (0)');
 picker.value=finishingFilter;
 const rows=parkingConnected?finishingLoads(positions,finishingFilter):[];$('finishing-loads').replaceChildren();
 $('finishing-status').textContent=!parkingConnected?t('Parking records unavailable. Refresh before locating work.'):!rows.length?t('No parked loads match this model.'):t`${rows.length} parked loads · oldest placement first · check every product variant`;
 for(const p of rows){
  const a=p.assignment,article=document.createElement('article');article.className='finishing-load';
  const title=document.createElement('h3');title.textContent=`${p.id} · ${identifyModel(a)?.label??t('Model not identified')}`;
  const details=document.createElement('p');details.textContent=[a.workOrder,a.materialCode,a.description,`${a.quantity} ${unit(a.unit)}`].filter(Boolean).join(' / ');
  const placed=document.createElement('p');placed.className='action-requirement';placed.textContent=a.placedAt?new Date(a.placedAt).toLocaleString(dateLocale,{timeZone:'Asia/Bangkok',hour12:false})+t(' Bangkok'):t('Placement time not recorded; verify before choosing oldest work.');
  const locate=document.createElement('button');locate.type='button';locate.className='finishing-locate';locate.textContent=t`Show ${p.id} on map`;
  locate.addEventListener('click',()=>{if(!parkingConnected)return;selected=p.id;paintSelection();try{localStorage.setItem(storageKey,selected);}catch{}$('finishing-dialog').close();buttons.get(p.id).focus();buttons.get(p.id).scrollIntoView({block:'nearest',inline:'nearest'});});
  article.append(title,details,placed,locate);$('finishing-loads').append(article);
 }
 paintModelHighlights();
}
$('finishing-open').addEventListener('click',async()=>{$('finishing-dialog').showModal();paintFinishing();await refreshParking();});
$('finishing-close').addEventListener('click',()=>$('finishing-dialog').close());
$('finishing-model').addEventListener('change',()=>{finishingFilter=$('finishing-model').value;paintFinishing();});
$('finishing-refresh').addEventListener('click',async()=>{$('finishing-refresh').disabled=true;try{await refreshParking();}finally{$('finishing-refresh').disabled=false;}});

function paintSlotOverview(){
 const query=$('slot-overview-search').value.trim().toUpperCase();
 const rows=[...positions].sort((a,b)=>a.lane.localeCompare(b.lane)||a.number-b.number).filter(p=>{
  if(!query)return true;if(isPositionId(query))return p.id===query;
  return [p.id,labels[p.status],p.assignment?.description,p.assignment?.workOrder,p.assignment?.materialCode,identifyModel(p.assignment)?.label].filter(Boolean).join(' ').toUpperCase().includes(query);
 });
 $('slot-overview-rows').replaceChildren();
 $('slot-overview-status').textContent=parkingConnected?t`Showing ${rows.length} of 50 spaces · click a space to see it on the map`:t('Parking records unavailable. Previous load details have been cleared; all spaces need checking.');
 for(const p of rows){
  const row=document.createElement('article');row.className='slot-overview-row';row.dataset.state=p.status;
  const title=document.createElement('h3');title.textContent=`${p.id} · ${positionLabel(p)}`;
  const a=p.assignment,description=document.createElement('p');
  description.textContent=a?[identifyModel(a)?.label??t('Model not identified'),a.workOrder,a.materialCode,a.description,`${a.quantity} ${unit(a.unit)}`].filter(Boolean).join(' / '):p.availabilityBasis==='paint-scan'?t('Available based on a PAINT IAM scan; the empty space was not physically checked.'):p.status==='available'?t('No load assigned. This space is recorded as available.'):t('Check this space before using it. No confirmed load information.');
  row.append(title,description);
  if(a){const time=document.createElement('p');time.className='action-requirement';time.textContent=instructionSummary(a)||(p.status==='reserved'?t('Awaiting physical placement confirmation'):a.placedAt?new Date(a.placedAt).toLocaleString(dateLocale,{timeZone:'Asia/Bangkok',hour12:false})+t(' Bangkok'):t('Placement time not recorded; verify before choosing oldest work.'));row.append(time);}
  const locate=document.createElement('button');locate.type='button';locate.textContent=t`Show ${p.id} on map`;
  locate.addEventListener('click',()=>{selected=p.id;paintSelection();try{localStorage.setItem(storageKey,selected);}catch{}$('slot-overview-dialog').close();buttons.get(p.id).focus();buttons.get(p.id).scrollIntoView({block:'nearest',inline:'nearest'});});
  row.append(locate);$('slot-overview-rows').append(row);
 }
}
$('slot-overview-open').addEventListener('click',async()=>{$('slot-overview-dialog').showModal();paintSlotOverview();await refreshParking();});
$('slot-overview-close').addEventListener('click',()=>$('slot-overview-dialog').close());
$('slot-overview-search').addEventListener('input',paintSlotOverview);
$('slot-overview-refresh').addEventListener('click',async()=>{$('slot-overview-refresh').disabled=true;try{await refreshParking();}finally{$('slot-overview-refresh').disabled=false;}});

// Use the authoritative Scheduling form and its existing save/version validation.
$('priority-settings-open').addEventListener('click',()=>{
 const url=new URL('http://127.0.0.1:8000/modules/planning/live.php');
 url.searchParams.set('lang',document.documentElement.lang==='en'?'en':'th');url.hash='priorityStrategy';
 $('priority-settings-external').href=url.href;$('priority-settings-frame').src=url.href;
 $('priority-settings-dialog').showModal();
});
$('priority-settings-close').addEventListener('click',()=>$('priority-settings-dialog').close());
$('priority-settings-dialog').addEventListener('close',()=>{
 $('priority-settings-frame').removeAttribute('src');refreshSchedulingPriorities();
});
