// Validate the exact reviewed sources and receipt before presenting a successful start.
const integer=value=>Number.isSafeInteger(value)&&value>=0;
const date=value=>typeof value==='string'&&Number.isFinite(Date.parse(value));
const sheets={station1:'Scan Mould',paint:'PAINT IAM'};
const sourceSet=sources=>Array.isArray(sources)&&sources.length===2&&new Set(sources.map(s=>s?.source)).size===2&&sources.every(s=>s&&sheets[s.source]===s.sheet);
const sha=value=>typeof value==='string'&&/^[a-f0-9]{64}$/.test(value);
const sourceMetadata=s=>typeof s.reviewRequired==='boolean'&&integer(s.highRow)&&(s.available===false?
 s.historicalRows===null&&s.completeRows===null&&s.sha256===null&&s.fileModifiedAt===null:
 integer(s.historicalRows)&&integer(s.completeRows)&&s.completeRows<=s.historicalRows&&s.highRow>=s.historicalRows&&sha(s.sha256)&&date(s.fileModifiedAt));

export function validPreview(value){
 return Boolean(value&&value.storage==='sqlserver'&&typeof value.enabled==='boolean'&&typeof value.token==='string'&&value.token.length>0&&Number.isFinite(value.expiresAt)&&integer(value.eventBoundary)&&sourceSet(value.sources)&&value.sources.every(sourceMetadata)&&Array.isArray(value.blockers)&&value.blockers.every(s=>typeof s==='string')&&(!value.sources.some(s=>s.available===false)||value.blockers.length>0)&&value.inventory?.total===50&&integer(value.inventory.checked)&&integer(value.inventory.needsCheck)&&value.inventory.checked+value.inventory.needsCheck<=50);
}

export function startRequest(preview,fields,requestId){
 if(!validPreview(preview)||!preview.enabled||preview.blockers.length)throw Error('Read a ready preview before confirming.');
 if(typeof requestId!=='string'||!/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i.test(requestId))throw Error('Invalid start request.');
 const text=(value,min,max)=>typeof value==='string'&&[...value.trim()].length>=min&&value.trim().length<=max&&!/[\u0000-\u001f]/.test(value);
 if(!text(fields.reportedBy,2,80)||!text(fields.reason,5,1000)||['historicalOnly','wholeLoad','authoritativeSources','inventoryAcknowledged'].some(key=>fields[key]!==true))throw Error('Enter the supervisor name, reason and all acknowledgments.');
 return {token:preview.token,requestId:requestId.toLowerCase(),reportedBy:fields.reportedBy.trim(),reason:fields.reason.trim(),historicalOnly:true,wholeLoad:true,authoritativeSources:true,inventoryAcknowledged:true};
}

export function validReceipt(value,request,preview){
 return Boolean(validPreview(preview)&&value?.storage==='sqlserver'&&value.startId===request?.requestId&&typeof value.reportedBy==='string'&&value.reportedBy===request.reportedBy&&typeof value.reason==='string'&&value.reason===request.reason&&date(value.startedAt)&&value.parkingChanged===false&&value.workbookChanged===false&&sourceSet(value.sources)&&value.sources.every(s=>{
  const expected=preview.sources.find(source=>source.source===s.source);
  return s.eventBoundary===preview.eventBoundary&&s.sha256===expected.sha256&&s.historicalRows===expected.historicalRows&&s.highRow===expected.highRow;
 }));
}
