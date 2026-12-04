import test from 'node:test';
import assert from 'node:assert/strict';
import thai from '../src/parking-th.js';
import {translate,preferredLanguage} from '../src/parking-i18n.js';
test('language selection accepts supported preferences and safely falls back',()=>{
 assert.equal(preferredLanguage('?lang=th','en'),'th');assert.equal(preferredLanguage('?lang=en','th'),'en');assert.equal(preferredLanguage('?lang=xx','th'),'th');assert.equal(preferredLanguage('?lang=xx','bad'),'th');assert.equal(preferredLanguage(),'th');assert.equal(preferredLanguage('','en'),'en');
});
test('Thai interpolation preserves IDs, quantities and unknown business text exactly',()=>{
 assert.equal(translate('Confirm departure from {0}',['B7'],'th'),'ยืนยันนำงานออกจาก B7');
 assert.equal(translate('Confirm departure from {0}',['B7'],'en'),'Confirm departure from B7');
 assert.equal(translate('601123456 / 220123456 / 60',[],'th'),'601123456 / 220123456 / 60');
 assert.equal(translate('Confirm departure from {0}',['<script>{1}</script>'],'th'),'ยืนยันนำงานออกจาก <script>{1}</script>');
});
test('every Thai message preserves all source placeholders',()=>{
 const tokens=value=>(value.match(/\{\d+\}/g)||[]).sort();
 for(const [key,value]of Object.entries(thai)){assert.ok(value.trim());assert.deepEqual(tokens(value),tokens(key),key);}
});
