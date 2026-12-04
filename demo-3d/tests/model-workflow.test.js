import test from 'node:test';
import assert from 'node:assert/strict';
import * as model from '../src/parking-model.js';

const load=(description,materialCode='MAT-1',extra={})=>({description,materialCode,workOrder:'TEST-WO',quantity:'60',unit:'sets',...extra});
const position=(id,status,assignment=null)=>({id,lane:id[0],number:Number(id.slice(1)),status,version:1,lastConfirmedAt:'2026-10-20T01:00:00Z',assignment});
test('model recognition preserves product families and does not invent DB prefixes',()=>{
 assert.equal(typeof model.identifyModel,'function','model recognition is missing');
 assert.deepEqual(model.identifyModel(load('1728')),{key:'SAP:1728',label:'1728',source:'sap-name'});
 assert.equal(model.identifyModel(load('SET DB1728 GCT-AD-MS')).key,'DB:1728');
 assert.equal(model.identifyModel(load('SET TDB1728 DLX')).key,'TDB:1728');
 assert.equal(model.identifyModel(load('SET DB1728 GCT')).key,model.identifyModel(load('SET DB1728 ULT')).key);
 for(const text of ['', 'TRW', '1380-O', 'SET DB1728 / DB2398', '1728 other', 'SET XDB1728'])assert.equal(model.identifyModel(load(text)),null,text);
});
test('parking advice selects a free neighbor of an exact product before another variant',()=>{
 assert.equal(typeof model.rankParkingSuggestions,'function','nearby parking advice is missing');
 const target=load('1728');
 const positions=[position('A5','occupied',target),position('B1','occupied',load('1728','MAT-2')),position('A6','available'),position('B2','available'),position('A1','available'),position('A7','reserved',load('2398'))];
 const free=positions.filter(p=>p.status==='available').map(p=>({id:p.id,version:p.version}));
 const result=model.rankParkingSuggestions(free,positions,target);
 assert.equal(result[0].id,'A6');assert.equal(result[0].nearPosition,'A5');assert.equal(result[0].match,'product');
 assert.deepEqual(free.map(p=>p.id),['A6','B2','A1']);
});
test('matching models with different materials may park nearby but remain separate loads',()=>{
 assert.equal(typeof model.rankParkingSuggestions,'function');
 const positions=[position('B10','occupied',load('SET DB1728 ULT','OTHER')),position('B11','available'),position('A1','available')];
 assert.equal(model.rankParkingSuggestions([{id:'A1',version:1},{id:'B11',version:1}],positions,load('SET DB1728 GCT'))[0].match,'model');
});
test('unknown models use only exact material matches, otherwise retain existing availability order',()=>{
 assert.equal(typeof model.rankParkingSuggestions,'function');
 const positions=[position('A5','occupied',load('TRW','OTHER')),position('A6','available'),position('A1','available')];
 const free=[{id:'A1',version:1},{id:'A6',version:1}];
 assert.deepEqual(model.rankParkingSuggestions(free,positions,load('Unknown','NEW')).map(p=>p.id),['A1','A6']);
 assert.equal(model.rankParkingSuggestions(free,positions,load('TRW','OTHER'))[0].id,'A6');
});
test('advice never creates availability or uses stale versions as nearby evidence',()=>{
 assert.equal(typeof model.rankParkingSuggestions,'function');
 const positions=[position('A5','occupied',load('1728')),position('A6','available')];
 assert.deepEqual(model.rankParkingSuggestions([{id:'A1',version:1}],positions,load('1728')).map(p=>p.id),['A1']);
 assert.equal(model.rankParkingSuggestions([{id:'A6',version:2}],positions,load('1728'))[0].match,'first-free');
});
test('finishing picks contain parked loads only, oldest first, with missing timestamps last',()=>{
 assert.equal(typeof model.finishingLoads,'function','finishing pick list is missing');
 const positions=[position('A1','occupied',load('1728','M1',{placedAt:'2026-10-20T02:00:00Z'})),position('A2','reserved',load('1728')),position('B1','occupied',load('1728','M2',{placedAt:'2026-10-20T01:00:00Z'})),position('B2','occupied',load('1728','M3'))];
 const rows=model.finishingLoads(positions,'SAP:1728');
 assert.deepEqual(rows.map(p=>p.id),['B1','A1','B2']);assert.equal(rows[0].assignment.materialCode,'M2');
 assert.equal(model.finishingLoads(positions,'DB:1728').length,0);
});
test('finishing model filters do not mix SAP shorthand and unverified explicit DB aliases',()=>{
 assert.equal(typeof model.finishingLoads,'function');
 const positions=[position('A1','occupied',load('1728')),position('B1','occupied',load('SET DB1728 GCT')),position('B2','occupied',load('SET TDB1728 GCT')),position('A2','occupied',load('TRW'))];
 assert.deepEqual(model.finishingLoads(positions,'DB:1728').map(p=>p.id),['B1']);
 assert.equal(model.finishingLoads(positions).length,4);
 assert.deepEqual(model.finishingLoads(positions,'unidentified').map(p=>p.id),['A2']);
});
