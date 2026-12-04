import test from 'node:test';
import assert from 'node:assert/strict';
import {collectionView} from '../src/finishing-priority.js';
const assignment={id:'11111111-1111-4111-8111-111111111111',workOrder:'601200001',materialCode:'220123456',description:'DB1234',quantity:'60',unit:'sets',status:'occupied'};
const position={id:'A1',status:'occupied',assignment};
const item={assignmentId:assignment.id,positionId:'A1',workOrder:assignment.workOrder,materialCode:assignment.materialCode,description:'DB1234',quantity:'60',unit:'sets',line:'OE',planRank:45,collectionRank:1,locationBasis:'confirmed'};
const feed=(items=[item],blocked=[])=>({status:'available',expiresAt:new Date(Date.now()+60000).toISOString(),collection:{status:'available',schema:1,routingStatus:'available',items,blocked}});
test('Excel collection queue sends one exactly matched cart to one line and exposes its location',()=>{
 const view=collectionView([position],feed());assert.equal(view.lines.OE[0].positionId,'A1');assert.equal(view.lines.IAM.length,0);assert.equal(view.unassigned.length,0);
});
test('release, moved assignment, changed quantity and unsaved instruction cannot leave a pickup action',()=>{
 for(const current of [{...position,status:'available',assignment:null},{...position,assignment:{...assignment,id:'22222222-2222-4222-8222-222222222222'}},
  {...position,assignment:{...assignment,quantity:'12'}},{...position,status:'reserved',assignment:{...assignment,status:'reserved',automatic:true,instruction:{status:'pending'}}}])assert.equal(collectionView([current],feed()).items.length,0);
});
test('unknown routes appear once in shared list, not on both machine queues',()=>{
 const view=collectionView([position],feed([{...item,line:null}]));assert.equal(view.unassigned.length,1);assert.equal(view.lines.OE.length+view.lines.IAM.length,0);
});
test('already collected work is informational only and never re-enters a next-cart queue',()=>{
 const blocked={...item,reason:'drawn',recordedLines:['OE']};const view=collectionView([position],feed([],[blocked]));
 assert.equal(view.items.length,0);assert.equal(view.blocked[0].positionId,'A1');assert.equal(view.lines.OE.length,0);
});
test('stale, invalid or expired collection feeds remove pickup information',()=>{
 for(const data of [Object.assign(feed(),{status:'stale'}),Object.assign(feed(),{expiresAt:'2020-01-01T00:00:00Z'}),feed([item,item]),feed([{...item,line:'unknown'}])])assert.equal(collectionView([position],data).items.length,0);
});
