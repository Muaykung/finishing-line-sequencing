export function normalizePriorities(data){
 if(data?.status!=='available'||!Array.isArray(data.priorities)||data.priorities.length>3)return [];
 if(data.expiresAt!==undefined&&(!Number.isFinite(Date.parse(data.expiresAt))||Date.parse(data.expiresAt)<=Date.now()))return [];
 const seen=new Set();
 for(const [i,p] of data.priorities.entries()){
  if(!p||p.rank!==i+1||!/^60\d{7}$/.test(p.workOrder)||!/^220\d{6}$/.test(p.materialCode)||seen.has(p.workOrder))return [];
  seen.add(p.workOrder);
 }
 return data.priorities.map(p=>({...p}));
}
export function priorityForPosition(position,priorities){
 if(!['occupied','reserved'].includes(position?.status)||!position.assignment)return null;
 return priorities.find(p=>p.workOrder===position.assignment.workOrder&&p.materialCode===position.assignment.materialCode)??null;
}
export function locatePriority(positions,priority){
 const found=positions.filter(p=>priorityForPosition(p,[priority]));
 return found.length===1?found[0].id:null;
}

export function collectionView(positions,data){
 if(!data||!Object.hasOwn(data,'collection'))return null;
 const empty={status:'unavailable',items:[],lines:{OE:[],IAM:[]},unassigned:[],blocked:[]};
 const source=data.collection;
 if(data.status!=='available'||!Number.isFinite(Date.parse(data.expiresAt))||Date.parse(data.expiresAt)<=Date.now()||source?.status!=='available'||source.schema!==1||!Array.isArray(source.items)||source.items.length>50||!Array.isArray(source.blocked)||source.blocked.length>50)return empty;
 const seen=new Set(),location=item=>{
  const p=positions.find(p=>p.id===item.positionId),a=p?.assignment;
  if(!a||!['occupied','reserved'].includes(p.status)||a.id!==item.assignmentId||a.workOrder!==item.workOrder||a.materialCode!==item.materialCode||a.quantity!==item.quantity||a.unit!==item.unit)return null;
  if(p.status==='reserved'&&(!a.automatic||a.instruction?.status!=='saved'))return null;
  return p;
 };
 const valid=item=>item&&typeof item.assignmentId==='string'&&/^[AB](?:[1-9]|1\d|2[0-5])$/.test(item.positionId)&&/^60\d{7}$/.test(item.workOrder)&&/^220\d{6}$/.test(item.materialCode)&&typeof item.quantity==='string'&&/^\d+(?:\.\d{1,3})?$/.test(item.quantity)&&Number(item.quantity)>0&&['sets','pcs'].includes(item.unit)&&typeof item.description==='string'&&item.description.length<=200;
 const items=[];
 for(const [index,item] of source.items.entries()){
  if(!valid(item)||seen.has(item.assignmentId)||item.collectionRank!==index+1||!Number.isInteger(item.planRank)||item.planRank<1||!['OE','IAM',null].includes(item.line)||item.line!==null&&source.routingStatus!=='available')return empty;
  seen.add(item.assignmentId);const p=location(item);if(!p)continue;
  items.push({...item,locationBasis:p.status==='occupied'?'confirmed':'assigned',collectionRank:items.length+1});
 }
 const blocked=[];
 for(const item of source.blocked){
  if(!valid(item)||seen.has(item.assignmentId)||!['drawn','finished','held','review','missing','material-mismatch'].includes(item.reason)||!Array.isArray(item.recordedLines)||item.recordedLines.some(v=>!['OE','IAM'].includes(v)))return empty;
  seen.add(item.assignmentId);if(location(item))blocked.push({...item});
 }
 return {status:'available',items,lines:{OE:items.filter(i=>i.line==='OE'),IAM:items.filter(i=>i.line==='IAM')},unassigned:items.filter(i=>i.line===null),blocked};
}
