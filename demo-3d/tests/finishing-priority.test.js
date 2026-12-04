import test from 'node:test';
import assert from 'node:assert/strict';
import {normalizePriorities,priorityForPosition,locatePriority} from '../src/finishing-priority.js';
const first={rank:1,workOrder:'601200001',materialCode:'220123456',description:'DB1234',urgent:false};
const position={id:'A3',status:'occupied',assignment:{workOrder:first.workOrder,materialCode:first.materialCode}};
test('only exact work order AND material on active parked/assigned loads receive a priority',()=>{
 const feed=normalizePriorities({status:'available',priorities:[first]});
 assert.equal(priorityForPosition(position,feed)?.rank,1);
 for(const p of [{...position,status:'needs-check'},{...position,assignment:{...position.assignment,materialCode:'220999999'}},
  {...position,assignment:{...position.assignment,workOrder:'601299999'}}])assert.equal(priorityForPosition(p,feed),null);
});
test('global third priority stays third when first and second are not parked',()=>{
 const priorities=normalizePriorities({status:'available',priorities:[first,{...first,rank:2,workOrder:'601200002'},{...first,rank:3,workOrder:'601200003'}]});
 const parked={...position,assignment:{...position.assignment,workOrder:'601200003'}};
 assert.equal(priorityForPosition(parked,priorities).rank,3);
 assert.equal(locatePriority([parked],priorities[2]),'A3');
 assert.equal(locatePriority([parked,{...parked,id:'A4'}],priorities[2]),null);
});
test('unavailable, stale or malformed feeds clear all priority markings',()=>{
 for(const data of [{status:'stale',priorities:[first]},{status:'available',priorities:[first,first]},
  {status:'available',priorities:[{...first,rank:9}]},{status:'available',priorities:[{...first,materialCode:null}]}])assert.deepEqual(normalizePriorities(data),[]);
});
