import test from 'node:test';
import assert from 'node:assert/strict';
import {validPreview,validReceipt,startRequest} from '../src/live-start-model.js';

const preview=()=>({storage:'sqlserver',enabled:true,token:'signed-preview',expiresAt:2000,eventBoundary:100,inventory:{checked:1,needsCheck:49,total:50},blockers:[],sources:[{source:'station1',sheet:'Scan Mould',historicalRows:20,completeRows:19,highRow:24,sha256:'a'.repeat(64),fileModifiedAt:'2026-11-17T01:00:00Z',reviewRequired:true},{source:'paint',sheet:'PAINT IAM',historicalRows:30,completeRows:30,highRow:33,sha256:'b'.repeat(64),fileModifiedAt:'2026-11-17T01:00:00Z',reviewRequired:true}]});
const id='11111111-1111-4111-8111-111111111111';
const fields={reportedBy:'Test supervisor',reason:'Agreed synthetic start',historicalOnly:true,wholeLoad:true,authoritativeSources:true,inventoryAcknowledged:true};
const receipt=()=>({storage:'sqlserver',startId:id,startedAt:'2026-11-17T02:00:00Z',reportedBy:fields.reportedBy,reason:fields.reason,parkingChanged:false,workbookChanged:false,sources:preview().sources.map(s=>({...s,eventBoundary:100}))});

test('a complete two-source preview is required and blocked states remain valid readable previews',()=>{
 assert.equal(validPreview(preview()),true);
 assert.equal(validPreview({...preview(),enabled:false,blockers:['Excel saving is blocked']}),true);
 for(const changed of [{sources:preview().sources.slice(0,1)},{sources:[preview().sources[0],preview().sources[0]]},{token:''},{inventory:{checked:50,needsCheck:50,total:50}},{blockers:'wrong'},{eventBoundary:-1}])assert.equal(validPreview({...preview(),...changed}),false);
});
test('confirmation request includes the exact reviewed token and strict acknowledgments',()=>{
 assert.deepEqual(startRequest(preview(),fields,id),{...fields,token:'signed-preview',requestId:id});
 for(const changed of [{wholeLoad:false},{historicalOnly:1},{reportedBy:'x'},{reason:'x'}])assert.throws(()=>startRequest(preview(),{...fields,...changed},id));
 assert.throws(()=>startRequest({...preview(),blockers:['Writer blocked']},fields,id));
});
test('an unavailable source remains a readable blocked preview with both source identities',()=>{
 const source={source:'paint',sheet:'PAINT IAM',available:false,historicalRows:null,completeRows:null,highRow:33,sha256:null,fileModifiedAt:null,reviewRequired:true};
 const p={...preview(),sources:[preview().sources[0],source],blockers:['Paint is unavailable']};
 assert.equal(validPreview(p),true);assert.equal(validPreview({...p,blockers:[]}),false);
 assert.throws(()=>startRequest(p,fields,id));
});
test('only the exact two-source start receipt can be accepted as successful',()=>{
 const p=preview();assert.equal(validReceipt(receipt(),{requestId:id,...fields},p),true);
 for(const changed of [{startId:'22222222-2222-4222-8222-222222222222'},{parkingChanged:true},{workbookChanged:true},{startedAt:'invalid'},{sources:receipt().sources.slice(0,1)},{sources:receipt().sources.map((s,i)=>i?{...s,sha256:'c'.repeat(64)}:s)},{sources:receipt().sources.map(s=>({...s,eventBoundary:99}))}])assert.equal(validReceipt({...receipt(),...changed},{requestId:id},p),false);
});
test('verified audit identity must match the exact normalized pending request',()=>{
 for(const changed of [{reportedBy:undefined},{reportedBy:'Another supervisor'},{reason:undefined},{reason:'Another reason'}])assert.equal(validReceipt({...receipt(),...changed},{requestId:id,...fields},preview()),false);
});
