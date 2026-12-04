import test from 'node:test';
import assert from 'node:assert/strict';
import {createParkingPositions,parkingSummary,isPositionId,restoreSelection,normalizeParkingSnapshot} from '../src/parking-model.js';

test('positions represent two adjacent descending lanes, not cart identities',()=>{
 const positions=createParkingPositions();
 assert.equal(positions.length,50);
 assert.equal(new Set(positions.map(p=>p.id)).size,50);
 assert.deepEqual(positions.slice(0,4).map(p=>p.id),['A25','B25','A24','B24']);
 assert.deepEqual(positions.slice(-4).map(p=>p.id),['A2','B2','A1','B1']);
 assert.equal(positions.filter(p=>p.lane==='A').length,25);
 assert.ok(positions.every(p=>p.status==='needs-check'&&p.assignment===null));
});
test('unchecked starting inventory is never counted as free',()=>{
 assert.deepEqual(parkingSummary(createParkingPositions()),{total:50,available:0,reserved:0,occupied:0,needsCheck:50});
});
test('position validation rejects old cart IDs, malformed labels and out of range values',()=>{
 for(const id of ['A1','A25','B1','B25'])assert.equal(isPositionId(id),true);
 for(const id of ['T-001','A0','B26','A01','a7',' A7','A7 ','A 7','A7\n','__proto__',null,{},7])assert.equal(isPositionId(id),false);
});
test('only a valid saved selection is restored and occupancy is not persisted',()=>{
 assert.equal(restoreSelection('B7'),'B7');
 for(const value of [null,undefined,'A0','{"status":"available"}','T-001'])assert.equal(restoreSelection(value),'A25');
 const a=createParkingPositions();a[0].status='available';
 assert.equal(createParkingPositions()[0].status,'needs-check');
});
test('unrecognised states are conservatively counted as needing a check',()=>{
 const positions=createParkingPositions();positions[0].status='available';positions[1].status='occupied';positions[2].status='reserved';positions[3].status='bad';
 assert.deepEqual(parkingSummary(positions),{total:50,available:1,reserved:1,occupied:1,needsCheck:47});
});

const snapshot=()=>({storage:'sqlserver',positions:createParkingPositions().map(p=>({...p,version:0,lastConfirmedAt:null})),warning:null});
test('scan-derived availability keeps its evidence and cannot be attached to an unknown position',()=>{
 const data=snapshot();Object.assign(data.positions[0],{status:'available',version:3,lastConfirmedAt:'2026-11-19T07:00:00Z',availabilityBasis:'paint-scan'});
 assert.equal(normalizeParkingSnapshot(data)[0].availabilityBasis,'paint-scan');
 data.positions[0].status='needs-check';assert.throws(()=>normalizeParkingSnapshot(data));
});
test('SQL snapshot validates all fifty positions and keeps saved state separate from browser selection',()=>{
 const data=snapshot();data.positions[0]={...data.positions[0],status:'available',version:1,lastConfirmedAt:'2026-10-19T02:00:00+00:00'};
 const positions=normalizeParkingSnapshot(data);
 assert.equal(positions.find(p=>p.id==='A25').status,'available');assert.equal(parkingSummary(positions).available,1);
 assert.equal(parkingSummary(createParkingPositions()).available,0);
});
test('malformed SQL inventory cannot turn unknown positions into free spaces',()=>{
 for(const alter of [data=>data.positions.pop(),data=>data.positions[0].id='A0',data=>data.positions[0]=data.positions[1],data=>data.positions[0].status='broken',data=>data.positions[0].status='available',data=>data.positions[0].status='occupied',data=>data.positions[0].version=-1,data=>data.storage='browser']){
  const data=snapshot();alter(data);assert.throws(()=>normalizeParkingSnapshot(data));
 }
});
test('saved load identity and explicit units survive normalization without trusting supplied totals',()=>{
 const data=snapshot();data.counts={available:50};
 data.positions[0]={...data.positions[0],status:'occupied',version:2,assignment:{id:'11111111-1111-4111-8111-111111111111',loadId:'22222222-2222-4222-8222-222222222222',status:'occupied',workOrder:'601DEMO001',materialCode:'TEST',description:'Test load',quantity:'60',unit:'sets',placedAt:null}};
 const positions=normalizeParkingSnapshot(data);
 assert.equal(parkingSummary(positions).available,0);assert.equal(parkingSummary(positions).occupied,1);
 assert.equal(positions[0].assignment.unit,'sets');
 data.positions[0].assignment.unit='unknown';assert.throws(()=>normalizeParkingSnapshot(data));
});

test('automatic instructions retain pending saved and review states without inventing physical arrival',()=>{
 for(const status of ['pending','saved','review']){
  const data=snapshot();data.positions[0]={...data.positions[0],status:'reserved',version:2,assignment:{id:'11111111-1111-4111-8111-111111111111',loadId:'22222222-2222-4222-8222-222222222222',status:'reserved',workOrder:'601200005',materialCode:'220123456',description:'1728',quantity:'60',unit:'sets',placedAt:null,automatic:true,instruction:{status,row:5,savedAt:status==='saved'?'2026-11-19T03:00:00Z':null,reason:status==='review'?'row-changed':null}}};
  const a=normalizeParkingSnapshot(data)[0].assignment;
  assert.equal(a.instruction.status,status);assert.equal(a.automatic,true);assert.equal(a.placedAt,null);
  data.positions[0].assignment.instruction.status='invented';assert.throws(()=>normalizeParkingSnapshot(data));
 }
});
