export function isPositionId(value){
 return typeof value==='string'&&/^[AB]([1-9]|1[0-9]|2[0-5])$/.test(value)&&!value.endsWith('\n');
}
export function restoreSelection(value){return isPositionId(value)?value:'A25';}
// Numeric SAP shorthand stays separate until an authoritative alias mapping exists.
// Grouping helps find work; it never establishes process compatibility.
export function identifyModel(load){
 const text=typeof load?.description==='string'?load.description.trim().toUpperCase():'';
 if(/^\d{2,5}$/.test(text))return {key:`SAP:${text}`,label:text,source:'sap-name'};
 const matches=[...text.matchAll(/\b(TDB|DB)\s*(\d{2,5})(?=\b|[-/])/g)];
 if(matches.length!==1)return null;
 const [,family,number]=matches[0];return {key:`${family}:${number}`,label:`${family}${number}`,source:'description'};
}
export function rankParkingSuggestions(available,positions,load){
 const target=identifyModel(load),material=load?.materialCode?.trim();
 const anchors=positions.filter(p=>['occupied','reserved'].includes(p.status)&&p.assignment).map(p=>{
  const product=Boolean(material&&p.assignment.materialCode?.trim()===material);
  const sameModel=Boolean(target&&identifyModel(p.assignment)?.key===target.key);
  return {...p,priority:product?0:sameModel?1:2};
 }).filter(p=>p.priority<2);
 return available.map((p,index)=>{
  const snapshot=positions.find(q=>q.id===p.id);
  if(!snapshot||snapshot.status!=='available'||snapshot.version!==p.version)return {...p,match:'first-free',priority:2,distance:Infinity,index};
  const nearby=anchors.map(a=>({...a,distance:Math.abs(snapshot.number-a.number)+(snapshot.lane===a.lane?0:1)})).sort((a,b)=>a.priority-b.priority||a.distance-b.distance||a.id.localeCompare(b.id))[0];
  return {...p,match:nearby?(nearby.priority===0?'product':'model'):'first-free',nearPosition:nearby?.id,priority:nearby?.priority??2,distance:nearby?.distance??Infinity,index};
 }).sort((a,b)=>a.priority-b.priority||a.distance-b.distance||a.index-b.index);
}
export function finishingLoads(positions,key=''){
 const time=p=>{const value=Date.parse(p.assignment?.placedAt??'');return Number.isFinite(value)?value:Infinity;};
 return positions.filter(p=>p.status==='occupied'&&p.assignment&&(!key||(key==='unidentified'?!identifyModel(p.assignment):identifyModel(p.assignment)?.key===key)))
  .sort((a,b)=>time(a)-time(b)||a.id.localeCompare(b.id,undefined,{numeric:true}));
}
export function createParkingPositions(){
 return Array.from({length:25},(_,i)=>['A','B'].map(lane=>({id:lane+(25-i),lane,number:25-i,status:'needs-check',assignment:null}))).flat();
}
export function parkingSummary(positions){
 const summary={total:positions.length,available:0,reserved:0,occupied:0,needsCheck:0};
 for(const position of positions){
  const key=['available','reserved','occupied'].includes(position.status)?position.status:'needsCheck';
  summary[key]++;
 }
 return summary;
}

export function normalizeParkingSnapshot(data){
 if(!data||data.storage!=='sqlserver'||!Array.isArray(data.positions)||data.positions.length!==50)throw Error('Incomplete parking inventory');
 const byId=new Map();
 const uuid=value=>typeof value==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value);
 const stamp=value=>typeof value==='string'&&Number.isFinite(Date.parse(value));
 for(const raw of data.positions){
  if(!raw||!isPositionId(raw.id)||byId.has(raw.id)||raw.lane!==raw.id[0]||raw.number!==Number(raw.id.slice(1))||!['needs-check','available','reserved','occupied'].includes(raw.status)||!Number.isInteger(raw.version)||raw.version<0)throw Error('Invalid parking record');
  let assignment=null;
  if(['occupied','reserved'].includes(raw.status)){
   const a=raw.assignment;
   if(!a||!uuid(a.id)||!uuid(a.loadId)||a.status!==raw.status||typeof a.workOrder!=='string'||!a.workOrder.trim()||a.workOrder.length>40||!['sets','pcs'].includes(a.unit)||typeof a.quantity!=='string'||!Number.isFinite(Number(a.quantity))||Number(a.quantity)<=0)throw Error('Invalid load assignment');
   for(const [field,maximum] of [['materialCode',40],['description',200]])if(a[field]!=null&&(typeof a[field]!=='string'||a[field].length>maximum))throw Error('Invalid load details');
   if(a.placedAt!=null&&!stamp(a.placedAt))throw Error('Invalid placement time');
   let instruction=null;
   if(a.instruction!=null){
    const i=a.instruction;
    if(!['pending','saved','review'].includes(i.status)||!Number.isInteger(i.row)||i.row<2||i.row>1048576||(i.savedAt!=null&&!stamp(i.savedAt))||(i.reason!=null&&(typeof i.reason!=='string'||!/^[a-z-]{1,40}$/.test(i.reason)))||(i.status==='saved'&&!stamp(i.savedAt)))throw Error('Invalid Excel instruction');
    instruction={status:i.status,row:i.row,savedAt:i.savedAt??null,reason:i.reason??null};
   }
   if(a.automatic===true&&(raw.status!=='reserved'||!instruction||a.placedAt!=null))throw Error('Invalid automatic assignment');
   assignment={id:a.id,loadId:a.loadId,status:a.status,workOrder:a.workOrder,materialCode:a.materialCode??null,description:a.description??null,quantity:a.quantity,unit:a.unit,placedAt:a.placedAt??null,automatic:a.automatic===true,instruction};
  }else if(raw.assignment!=null)throw Error('Unexpected active assignment');
  if(raw.status==='available'&&!stamp(raw.lastConfirmedAt))throw Error('Unconfirmed available position');
  if(raw.availabilityBasis!=null&&(!['paint-scan','physical-check'].includes(raw.availabilityBasis)||raw.status!=='available'))throw Error('Invalid availability evidence');
  byId.set(raw.id,{id:raw.id,lane:raw.lane,number:raw.number,status:raw.status,version:raw.version,lastConfirmedAt:raw.lastConfirmedAt??null,availabilityBasis:raw.availabilityBasis??null,assignment});
 }
 return createParkingPositions().map(p=>byId.get(p.id));
}
