import {test,expect} from '@playwright/test';
import path from 'node:path';
import {createParkingPositions} from '../src/parking-model.js';
const testOrigin=new URL(process.env.TROLLEY_TEST_BASE_URL||'http://127.0.0.1:4180').origin;

async function openSystemControl(page,id){
 if(!await page.locator('#system-status-dialog').isVisible())await page.locator('#system-status-open').click();
 await page.locator('#'+id).click();
 if(await page.locator('#system-status-dialog').isVisible())await page.locator('#system-status-close').click();
}
test.beforeEach(async({page})=>{await page.route('**/api/finishing',route=>route.fulfill({json:{status:'not-connected',priorities:[]},headers:{'Access-Control-Allow-Origin':testOrigin}}));});

const emptyParkingSnapshot=()=>({storage:'sqlserver',positions:createParkingPositions().map(p=>({...p,version:0,lastConfirmedAt:null})),warning:null});

test('a supervisor can open a fresh physical check for scan-derived availability',async({page})=>{
 const data=emptyParkingSnapshot();data.capabilities={initialCheck:true};
 Object.assign(data.positions.find(p=>p.id==='A1'),{status:'available',version:3,lastConfirmedAt:'2026-11-19T07:00:00Z',availabilityBasis:'paint-scan'});
 await page.route('**/api/parking',r=>r.fulfill({json:data,headers:{'Access-Control-Allow-Origin':testOrigin}}));
 await page.goto('/?lang=en');await page.locator('[data-position="A1"]').click();
 await expect(page.locator('#initial-check-open')).toBeEnabled();await page.locator('#initial-check-open').click();
 await expect(page.locator('#initial-check-dialog')).toBeVisible();await expect(page.locator('#check-physical')).not.toBeChecked();
});

for(const [width,lang] of [[1584,'en'],[390,'th']])test(`automatic Paint release displays scan evidence without confirmation at ${width}px`,async({page})=>{
 await page.setViewportSize({width,height:990});const parking=emptyParkingSnapshot(),writes=[],errors=[];
 const slot=parking.positions.find(p=>p.id==='A1');Object.assign(slot,{status:'available',version:3,lastConfirmedAt:'2026-11-19T07:00:00Z',availabilityBasis:'paint-scan'});
 page.on('request',r=>{if(!['GET','HEAD'].includes(r.method()))writes.push(r.url());});page.on('pageerror',e=>errors.push(e.message));
 await page.route('**/api/parking',r=>r.fulfill({json:parking,headers:{'Access-Control-Allow-Origin':testOrigin}}));
 await page.route('**/api/releases',r=>r.fulfill({json:{storage:'sqlserver',source:'paint',sheet:'PAINT IAM',status:'monitoring',releaseEnabled:true,releaseMode:'automatic',automaticReady:true,counts:{pending:1,review:0},items:[{id:1,kind:'pending',record:{row:5,workOrder:'601200005',materialCode:'220123456',quantity:'60',unit:'sets'},observedAt:'2026-11-19T07:00:00Z',match:{status:'matched',reason:'Automatic release is awaiting processing.',assignmentId:'11111111-1111-4111-8111-111111111111',positionId:'B1',version:2}}]},headers:{'Access-Control-Allow-Origin':testOrigin}}));
 await page.goto('/?lang='+lang);await expect(page.locator('#page-loader')).toBeHidden();await page.locator('[data-position="A1"]').click();
 await expect(page.locator('#position-summary')).toContainText(lang==='th'?'สแกน PAINT IAM':'PAINT IAM scan');
 await expect(page.locator('#position-summary')).toContainText(lang==='th'?'ไม่ได้ตรวจ':'not physically checked');
 await expect(page.locator('#release-confirm')).toBeHidden();await openSystemControl(page,'outgoing-open');
 await expect(page.locator('#outgoing-list article')).toHaveCount(1);await expect(page.locator('#outgoing-list button')).toHaveCount(0);
 await page.locator('#outgoing-close').click();expect(writes).toEqual([]);expect(errors).toEqual([]);expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 await page.screenshot({path:path.join(process.env.TEMP,`trolley-release-${width}.png`),fullPage:false});
});

for(const width of [1584,390])test(`automatic Excel instructions are display-only and honest at ${width}px`,async({page})=>{
 await page.setViewportSize({width,height:990});const data=emptyParkingSnapshot(),writes=[],errors=[];
 const instruction={status:'pending',row:5,savedAt:null,reason:null};
 Object.assign(data.positions.find(p=>p.id==='A1'),{status:'reserved',version:2,assignment:{id:'11111111-1111-4111-8111-111111111111',loadId:'22222222-2222-4222-8222-222222222222',status:'reserved',workOrder:'601200005',materialCode:'220123456',description:'DB1728',quantity:'60',unit:'sets',placedAt:null,automatic:true,instruction}});
 page.on('request',r=>{if(!['GET','HEAD'].includes(r.method()))writes.push(r.url());});page.on('pageerror',e=>errors.push(e.message));
 await page.route('**/api/parking',r=>r.fulfill({json:data,headers:{'Access-Control-Allow-Origin':testOrigin}}));
 await page.route('**/api/incoming',r=>r.fulfill({json:{storage:'sqlserver',source:'station1',sheet:'Scan Mould',status:'monitoring',allocationMode:'automatic',baselineAt:'2026-11-19T01:00:00Z',counts:{pending:1,review:0},items:[{id:1,kind:'pending',reason:'New saved row',observedAt:'2026-11-19T01:00:00Z',record:{row:6,workOrder:'601200006',quantity:'60'}}]},headers:{'Access-Control-Allow-Origin':testOrigin}}));
 await page.goto('/?lang=en');await expect(page.locator('#page-loader')).toBeHidden();await page.locator('[data-position="A1"]').click();
 await expect(page.locator('#position-summary')).toContainText('Waiting to write column M');await expect(page.locator('#parking-placement-time')).toHaveText('Not recorded');
 for(const [status,text] of [['saved','Follow column M'],['review','do not use this instruction']]){
  instruction.status=status;instruction.savedAt=status==='saved'?'2026-11-19T03:00:00Z':null;
  await openSystemControl(page,'refresh-parking-status');await expect(page.locator('#position-summary')).toContainText(text);
 }
 await openSystemControl(page,'incoming-open');await expect(page.locator('.incoming-record')).toHaveCount(1);await expect(page.locator('.incoming-review')).toHaveCount(0);
 expect(writes).toEqual([]);expect(errors).toEqual([]);expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 await page.screenshot({path:path.join(process.env.TEMP,`trolley-auto-${width}.png`),fullPage:false});
});

for(const width of [1584,390])test(`every slot exposes load details, searchable overview and safe offline clearing at ${width}px`,async({page})=>{
 await page.setViewportSize({width,height:990});const data=emptyParkingSnapshot();let offline=false;const writes=[];
 Object.assign(data.positions.find(p=>p.id==='A1'),{status:'occupied',version:2,assignment:{id:'11111111-1111-4111-8111-111111111111',loadId:'22222222-2222-4222-8222-222222222222',status:'occupied',workOrder:'TEST-ORDER-01',materialCode:'MAT-01',description:'SET DB1728 GCT <img src=x>',quantity:'60',unit:'sets',placedAt:'2026-10-20T01:00:00Z'}});
 Object.assign(data.positions.find(p=>p.id==='B1'),{status:'available',version:1,lastConfirmedAt:'2026-10-20T01:00:00Z'});
 page.on('request',r=>{if(!['GET','HEAD'].includes(r.method()))writes.push(r.url());});
 await page.route('http://127.0.0.1:4182/api/parking',r=>offline?r.abort():r.fulfill({json:data,headers:{'Access-Control-Allow-Origin':testOrigin}}));
 await page.goto('/');await expect(page.locator('#page-loader')).toBeHidden();
 await expect(page.locator('[data-position="A1"] .slot-model')).toHaveText('DB1728');await expect(page.locator('[data-position="A1"]')).toHaveAttribute('title',/TEST-ORDER-01/);
 await page.locator('[data-position="A1"]').click();await expect(page.locator('#parking-work-order')).toHaveText('TEST-ORDER-01');
 await page.locator('#slot-overview-open').click();await expect(page.locator('.slot-overview-row')).toHaveCount(50);
 await page.locator('#slot-overview-search').fill('TEST-ORDER-01');await expect(page.locator('.slot-overview-row')).toHaveCount(1);
 await expect(page.locator('.slot-overview-row')).toContainText('A1');await expect(page.locator('.slot-overview-row')).toContainText('60 sets');await expect(page.locator('.slot-overview-row')).toContainText('MAT-01');await expect(page.locator('.slot-overview-row img')).toHaveCount(0);
 await page.locator('#slot-overview-search').fill('B1');await expect(page.locator('.slot-overview-row')).toHaveCount(1);await expect(page.locator('.slot-overview-row')).toContainText('Available');await expect(page.locator('.slot-overview-row')).not.toContainText('TEST-ORDER-01');
 await page.locator('#slot-overview-search').fill('');offline=true;await page.locator('#slot-overview-refresh').click();await expect(page.locator('.slot-overview-row')).toHaveCount(50);await expect(page.locator('#slot-overview-status')).toContainText('unavailable');await expect(page.locator('#slot-overview-rows')).not.toContainText('TEST-ORDER-01');await expect(page.locator('[data-position="A1"] .slot-model')).toBeHidden();
 expect(writes).toEqual([]);expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
});

for(const width of [1584,390])test(`model finishing picks are read-only, filtered and cleared on disconnect at ${width}px`,async({page})=>{
 await page.setViewportSize({width,height:990});const data=emptyParkingSnapshot();let offline=false;const writes=[];
 const assign=(id,description,materialCode,time,status='occupied')=>{
  const p=data.positions.find(p=>p.id===id);p.status=status;p.version=2;
  p.assignment={id:`00000000-0000-4000-8000-${String(p.number+(p.lane==='A'?0:25)).padStart(12,'0')}`,loadId:'11111111-1111-4111-8111-111111111111',status,workOrder:'TEST-'+id,materialCode,description,quantity:'60',unit:'sets',placedAt:time};
 };
 assign('A5','1728','MAT-A','2026-10-20T02:00:00Z');assign('B8','1728','MAT-B','2026-10-20T01:00:00Z');assign('A7','1728','MAT-A',null,'reserved');assign('B9','SET DB2398 GCT','MAT-C','2026-10-20T01:30:00Z');
 page.on('request',r=>{if(!['GET','HEAD'].includes(r.method()))writes.push(r.url());});
 await page.route('http://127.0.0.1:4182/api/parking',r=>offline?r.abort():r.fulfill({json:data,headers:{'Access-Control-Allow-Origin':testOrigin}}));
 await page.goto('/');await expect(page.locator('#page-loader')).toBeHidden();await page.locator('#finishing-open').click();
 await expect(page.locator('#finishing-dialog')).toBeVisible();await expect(page.locator('.finishing-load')).toHaveCount(3);
 await page.locator('#finishing-model').selectOption('SAP:1728');await expect(page.locator('.finishing-load')).toHaveCount(2);
 await expect(page.locator('.finishing-load').first()).toContainText('B8');await expect(page.locator('.finishing-load').first()).toContainText('MAT-B');
 await expect(page.locator('[data-position="A5"]')).toHaveAttribute('data-model-match','true');
 await expect(page.locator('[data-position="A7"]')).not.toHaveAttribute('data-model-match','true');
 await page.locator('.finishing-locate').first().click();await expect(page.locator('#finishing-dialog')).not.toBeVisible();await expect(page.locator('#position-id')).toHaveText('B8');await expect(page.locator('#parking-model')).toHaveText('1728');
 await page.locator('#finishing-open').click();offline=true;await page.locator('#finishing-refresh').click();
 await expect(page.locator('.finishing-load')).toHaveCount(0);await expect(page.locator('#finishing-status')).toContainText('unavailable');
 await expect(page.locator('[data-model-match="true"]')).toHaveCount(0);
 expect(writes).toEqual([]);expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
});

test('incoming reservation suggests a nearby free position for the same material without changing server checks',async({page})=>{
 const data=emptyParkingSnapshot(),anchor=data.positions.find(p=>p.id==='A5');anchor.status='occupied';anchor.version=2;
 anchor.assignment={id:'11111111-1111-4111-8111-111111111111',loadId:'22222222-2222-4222-8222-222222222222',status:'occupied',workOrder:'TEST-OLD',materialCode:'MAT-A',description:'1728',quantity:'60',unit:'sets',placedAt:'2026-10-20T01:00:00Z'};
 for(const id of ['A1','A6'])Object.assign(data.positions.find(p=>p.id===id),{status:'available',version:1,lastConfirmedAt:'2026-10-20T01:00:00Z'});
 await page.route('http://127.0.0.1:4182/api/parking',r=>r.fulfill({json:data,headers:{'Access-Control-Allow-Origin':testOrigin}}));
 await page.route('**/api/incoming',r=>r.fulfill({json:{storage:'sqlserver',source:'station1',sheet:'Scan Mould',status:'monitoring',baselineAt:'2026-10-20T00:00:00Z',lastReadAt:'2026-10-20T01:00:00Z',counts:{pending:1,review:0},placementEnabled:true,nextBefore:null,items:[{id:1,kind:'pending',reason:'New saved row',observedAt:'2026-10-20T01:00:00Z',record:{row:2,workOrder:'TEST-NEW',materialCode:'MAT-A',description:'1728',quantity:'60',unit:'sets'}}]},headers:{'Access-Control-Allow-Origin':testOrigin}}));
 await page.route('**/api/placements',r=>r.fulfill({json:{storage:'sqlserver',sourceReady:true,availablePositions:[{id:'A1',version:1},{id:'A6',version:1}],reservations:[]},headers:{'Access-Control-Allow-Origin':testOrigin}}));
 await page.goto('/');await expect(page.locator('#page-loader')).toBeHidden();await openSystemControl(page,'incoming-open');await page.locator('.incoming-review').click();
 await expect(page.locator('#placement-position')).toHaveValue('A6');await expect(page.locator('#placement-advice')).toContainText('A5');
 await expect(page.locator('#placement-advice')).toContainText('material');await expect(page.locator('#placement-quantity')).toHaveValue('60');await expect(page.locator('#placement-quantity')).toHaveAttribute('readonly','');
});
test.beforeEach(async({page},testInfo)=>{await page.route('**/api/excel-writeback',r=>r.fulfill({json:{enabled:false,column:'M',pending:0,review:0,saved:0},headers:{'Access-Control-Allow-Origin':testOrigin}}));if(!testInfo.title.startsWith('Thai '))await page.addInitScript(()=>localStorage.setItem('trolley-parking-language-v1','en'));await page.route('**/api/releases',r=>r.fulfill({json:{storage:'sqlserver',source:'paint',sheet:'PAINT IAM',status:'not-started',releaseEnabled:true,items:[],nextBefore:null},headers:{'Access-Control-Allow-Origin':testOrigin}}));await page.route('**/api/placements',r=>r.fulfill({json:{storage:'sqlserver',sourceReady:false,availablePositions:[],reservations:[]},headers:{'Access-Control-Allow-Origin':testOrigin}}));await page.route('**/api/incoming',r=>r.fulfill({json:{storage:'sqlserver',source:'station1',sheet:'Scan Mould',status:'not-started',baselineAt:null,lastReadAt:null,sourceSavedAt:null,counts:{pending:0,review:0},items:[],nextBefore:null,placementEnabled:false},headers:{'Access-Control-Allow-Origin':testOrigin}}));await page.route('**/api/excel/sources',r=>r.fulfill({json:{sources:[]},headers:{'Access-Control-Allow-Origin':testOrigin}}));await page.route('http://127.0.0.1:4182/api/parking',route=>route.fulfill({json:emptyParkingSnapshot(),headers:{'Access-Control-Allow-Origin':testOrigin}}));});

for(const width of [1584,390])test(`shared parking loads without camera dependencies at ${width}px`,async({page})=>{
 await page.setViewportSize({width,height:990});
 const errors=[],cameraRequests=[],writes=[];
 page.on('pageerror',e=>errors.push(e.message));
 page.on('request',r=>{if(r.url().includes(':4181'))cameraRequests.push(r.url());if(!['GET','HEAD'].includes(r.method()))writes.push(r.url());});
 await page.route('http://127.0.0.1:4182/api/health',r=>r.fulfill({json:{database:'available'},headers:{'Access-Control-Allow-Origin':testOrigin}}));
 await page.goto('/');
 await expect(page.getByRole('heading',{name:'Parking area',exact:true})).toBeVisible({timeout:4000});
 await expect(page.locator('html')).toHaveAttribute('data-parking-ready','true');
 await expect(page.locator('#page-loader')).toBeHidden();
 await expect(page.locator('.parking-position')).toHaveCount(50);
 const ids=await page.locator('.parking-position').evaluateAll(nodes=>nodes.map(n=>n.dataset.position));
 expect(ids).toEqual(Array.from({length:25},(_,i)=>['A'+(25-i),'B'+(25-i)]).flat());
 const a=await page.locator('[data-position="A25"]').boundingBox(),b=await page.locator('[data-position="B25"]').boundingBox();if(width>=1000){expect(a.y).toBeLessThan(b.y);expect(Math.abs(a.x-b.x)).toBeLessThan(2);}else{expect(a.y).toBeLessThan(b.y);expect(Math.abs(a.x-b.x)).toBeLessThan(2);}
 await page.locator('[data-position="B7"]').click();
 await expect(page.locator('#position-id')).toHaveText('B7');
 await expect(page.locator('#position-status')).toHaveText('Needs check');
 await expect(page.locator('#parking-available')).toHaveText('0');
 await expect(page.locator('#parking-needs-check')).toHaveText('50');
 await expect(page.locator('#placement-confirm')).toBeDisabled();
 await expect(page.locator('#release-confirm')).toBeDisabled();
 await expect(page.locator('#parking-database')).toHaveText('Available');
 await expect(page.locator('#source-read')).toHaveText('Not connected');
 await page.locator('#parking-help').click();await expect(page.locator('#parking-help-dialog')).toBeVisible();await page.keyboard.press('Escape');await expect(page.locator('#parking-help-dialog')).toBeHidden();
 await page.reload();await expect(page.locator('#position-id')).toHaveText('B7');await expect(page.locator('#page-loader')).toBeHidden();await page.evaluate(()=>scrollTo(0,0));
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 expect(errors).toEqual([]);expect(cameraRequests).toEqual([]);expect(writes).toEqual([]);
 await page.screenshot({path:path.join(process.env.TEMP,`trolley-parking-main-${width}.png`),fullPage:true});
});

test('database failure clears previous status and saved invalid selection cannot invent a free slot',async({page})=>{
 let available=true;
 await page.addInitScript(()=>localStorage.setItem('trolley-parking-selection-v1','A0'));
 await page.route('http://127.0.0.1:4182/api/health',r=>available?r.fulfill({json:{database:'available'},headers:{'Access-Control-Allow-Origin':testOrigin}}):r.abort());
 await page.goto('/?demo=1&seed=42');
 await expect(page.locator('#position-id')).toHaveText('A25');
 await expect(page.locator('#parking-database')).toHaveText('Available');
 await expect(page.locator('#parking-available')).toHaveText('0');
 await expect(page.locator('#parking-phase')).toContainText('Parking setup');
 available=false;await openSystemControl(page,'refresh-parking-status');
 await expect(page.locator('#parking-database')).toHaveText('Unavailable');
 await expect(page.locator('#parking-needs-check')).toHaveText('50');
 await expect(page.locator('#placement-confirm')).toBeDisabled();
 available=true;await openSystemControl(page,'refresh-parking-status');await expect(page.locator('#parking-database')).toHaveText('Available');
});

test('parking loading failure offers retry and reduced motion still completes startup',async({page})=>{
 await page.emulateMedia({reducedMotion:'reduce'});await page.clock.install();
 await page.route('**/src/parking.js*',r=>r.abort());
 await page.goto('/');await page.clock.fastForward(13000);
 await expect(page.locator('#loading-retry')).toBeVisible();
 await page.unroute('**/src/parking.js*');await page.locator('#loading-retry').click();
 await expect(page.locator('html')).toHaveAttribute('data-parking-ready','true');
 await expect(page.locator('#page-loader')).toBeHidden();
});

for(const viewport of [{width:1918,height:944},{width:1584,height:990},{width:1366,height:768},{width:1280,height:720}])test(`horizontal parking fits one screen at ${viewport.width}x${viewport.height}`,async({page})=>{
 await page.setViewportSize(viewport);await page.goto('/');
 await expect(page.locator('#page-loader')).toBeHidden();
 const a25=await page.locator('[data-position="A25"]').boundingBox(),a1=await page.locator('[data-position="A1"]').boundingBox();
 const b25=await page.locator('[data-position="B25"]').boundingBox(),b1=await page.locator('[data-position="B1"]').boundingBox();
 expect(Math.abs(a25.y-a1.y)).toBeLessThan(2);expect(Math.abs(b25.y-b1.y)).toBeLessThan(2);
 expect(a25.y).toBeLessThan(b25.y);expect(a1.x).toBeLessThan(a25.x);expect(b1.x).toBeLessThan(b25.x);
 const dimensions=await page.evaluate(()=>({width:document.documentElement.scrollWidth,height:document.documentElement.scrollHeight,innerWidth,innerHeight}));
 expect(dimensions.width).toBeLessThanOrEqual(dimensions.innerWidth);expect(dimensions.height).toBeLessThanOrEqual(dimensions.innerHeight+1);
 const boxes=await page.locator('.parking-position, .parking-inspector, .parking-footer').evaluateAll(nodes=>nodes.map(n=>{const r=n.getBoundingClientRect();return {top:r.top,bottom:r.bottom,left:r.left,right:r.right};}));
 for(const box of boxes){expect(box.top).toBeGreaterThanOrEqual(0);expect(box.bottom).toBeLessThanOrEqual(viewport.height+1);expect(box.right).toBeLessThanOrEqual(viewport.width);}
 await page.locator('[data-position="A1"]').click();await expect(page.locator('#position-id')).toHaveText('A1');
 await page.screenshot({path:path.join(process.env.TEMP,`trolley-parking-horizontal-${viewport.width}.png`),fullPage:true});
});

test('SQL parking records update counts and safely show load details; failures clear availability',async({page})=>{
 const data=emptyParkingSnapshot();
 data.positions.find(p=>p.id==='A1').status='available';data.positions.find(p=>p.id==='A1').lastConfirmedAt='2026-10-19T02:00:00+00:00';
 const occupied=data.positions.find(p=>p.id==='B7');occupied.status='occupied';occupied.version=2;
 occupied.assignment={id:'11111111-1111-4111-8111-111111111111',loadId:'22222222-2222-4222-8222-222222222222',status:'occupied',workOrder:'601TEST001',materialCode:'TEST-MAT',description:'<img src=x onerror=alert(1)>',quantity:'60',unit:'sets',placedAt:null};
 let response='valid';
 await page.route('http://127.0.0.1:4182/api/parking',route=>response==='offline'?route.abort():route.fulfill({json:response==='invalid'?{storage:'sqlserver',positions:[]}:data,headers:{'Access-Control-Allow-Origin':testOrigin}}));
 await page.goto('/');await expect(page.locator('#parking-records-status')).toHaveText('Connected');
 await expect(page.locator('#parking-available')).toHaveText('1');await expect(page.locator('#parking-occupied')).toHaveText('1');
 await page.locator('[data-position="B7"]').click();await expect(page.locator('#position-status')).toHaveText('Occupied');
 await expect(page.locator('#parking-work-order')).toHaveText('601TEST001');await expect(page.locator('#parking-quantity')).toHaveText('60 sets');
 await expect(page.locator('#parking-material')).toContainText('<img');await expect(page.locator('.position-details img')).toHaveCount(0);
 await expect(page.locator('#placement-confirm')).toBeDisabled();await expect(page.locator('#release-confirm')).toBeDisabled();
 await page.reload();await expect(page.locator('#parking-occupied')).toHaveText('1');
 for(const failure of ['offline','invalid']){
  response=failure;await openSystemControl(page,'refresh-parking-status');
  await expect(page.locator('#parking-records-status')).toHaveText('Unavailable');
  await expect(page.locator('#parking-available')).toHaveText('0');await expect(page.locator('#parking-needs-check')).toHaveText('50');
  await expect(page.locator('#position-status')).toHaveText('Needs check');
 }
 response='valid';await openSystemControl(page,'refresh-parking-status');await expect(page.locator('#parking-occupied')).toHaveText('1');
 await expect(page.locator('#source-read')).toHaveText('Not connected');
});

test('initial check form saves the selected space and keeps unknown spaces unconfirmed',async({page})=>{
 const data=emptyParkingSnapshot();data.capabilities={initialCheck:true};let saved;
 await page.route('http://127.0.0.1:4182/api/parking',r=>r.fulfill({json:data,headers:{'Access-Control-Allow-Origin':testOrigin}}));
 await page.route('**/api/parking/A1/initial-check',async r=>{
  if(r.request().method()==='OPTIONS')return r.fulfill({status:204,headers:{'Access-Control-Allow-Origin':testOrigin,'Access-Control-Allow-Methods':'POST','Access-Control-Allow-Headers':'content-type'}});
  saved=r.request().postDataJSON();const p=data.positions.find(p=>p.id==='A1');p.status='available';p.version=1;p.lastConfirmedAt='2026-10-19T04:00:00Z';
  await r.fulfill({json:{positionId:'A1',version:1,auditId:1,storage:'sqlserver'},headers:{'Access-Control-Allow-Origin':testOrigin}});
 });
 await page.goto('/');await expect(page.locator('#page-loader')).toBeHidden();
 await page.locator('[data-position="A1"]').click();await page.locator('#initial-check-open').click();
 await expect(page.locator('#initial-check-dialog')).toBeVisible();await expect(page.locator('#initial-check-title')).toContainText('A1');
 await page.locator('#check-staff').fill('Test worker');await page.locator('#check-reason').fill('Physically checked empty');await page.locator('#check-physical').check();
 await page.locator('#check-save').click();await expect(page.locator('#initial-check-dialog')).toBeHidden();
 await expect(page.locator('#parking-available')).toHaveText('1');await expect(page.locator('#parking-needs-check')).toHaveText('49');
 await expect(page.locator('#initial-check-open')).toBeDisabled();
 expect(saved.status).toBe('available');expect(saved.load).toBeNull();expect(saved.expectedVersion).toBe(0);expect(saved.requestId).toMatch(/^[0-9a-f-]{36}$/);
 await page.reload();await expect(page.locator('#parking-available')).toHaveText('1');
});

test('occupied check preserves details and request ID after uncertain save; history is readable',async({page})=>{
 await page.setViewportSize({width:390,height:844});const data=emptyParkingSnapshot();data.capabilities={initialCheck:true};const writes=[];
 await page.route('http://127.0.0.1:4182/api/parking',r=>r.fulfill({json:data,headers:{'Access-Control-Allow-Origin':testOrigin}}));
 await page.route('**/api/parking/B7/initial-check',async r=>{
  if(r.request().method()==='OPTIONS')return r.fulfill({status:204,headers:{'Access-Control-Allow-Origin':testOrigin,'Access-Control-Allow-Methods':'POST','Access-Control-Allow-Headers':'content-type'}});
  writes.push(r.request().postDataJSON());return r.fulfill({status:writes.length===1?503:409,json:{error:writes.length===1?'Keep details and retry':'Space changed. Refresh and check.'},headers:{'Access-Control-Allow-Origin':testOrigin}});
 });
 await page.route('**/api/parking/B7/history',r=>r.fulfill({json:{items:[{auditId:1,recordedAt:'2026-10-19T04:00:00Z',reportedBy:'Test worker',reason:'<img src=x> checked empty',after:{status:'available'}}],nextBefore:null},headers:{'Access-Control-Allow-Origin':testOrigin}}));
 await page.goto('/');await expect(page.locator('#page-loader')).toBeHidden();await page.locator('[data-position="B7"]').click();await page.locator('#initial-check-open').click();
 await page.locator('#check-status').selectOption('occupied');await page.locator('#check-work-order').fill('601TEST001');await page.locator('#check-quantity').fill('60');
 await page.locator('#check-staff').fill('Test worker');await page.locator('#check-reason').fill('Existing cart physically checked');await page.locator('#check-physical').check();
 await page.locator('#check-save').click();await expect(page.locator('#check-message')).toContainText('Keep details');await expect(page.locator('#check-work-order')).toHaveValue('601TEST001');
 await page.locator('#check-save').click();await expect(page.locator('#check-message')).toContainText('Space changed');expect(writes[0].requestId).toBe(writes[1].requestId);expect(writes[0].load.quantity).toBe('60');
 await expect(page.locator('#check-save')).toBeDisabled();await page.locator('#check-close').click();await page.locator('#parking-history-open').click();
 await expect(page.locator('#parking-history-items')).toContainText('Test worker');await expect(page.locator('#parking-history-items')).toContainText('<img src=x>');await expect(page.locator('#parking-history-items img')).toHaveCount(0);
 await page.screenshot({path:path.join(process.env.TEMP,'trolley-initial-history-phone.png'),fullPage:false});
 await page.keyboard.press('Escape');await expect(page.locator('#parking-history-dialog')).toBeHidden();
});

test('saved Excel records fill an occupied-space check without assigning a place or changing Excel',async({page})=>{
 const data=emptyParkingSnapshot();data.capabilities={initialCheck:true};const writes=[];
 page.on('request',r=>{if(r.method()==='POST')writes.push(r.url());});
 await page.route('http://127.0.0.1:4182/api/parking',r=>r.fulfill({json:data,headers:{'Access-Control-Allow-Origin':testOrigin}}));
 await page.route('**/api/excel/sources',r=>r.fulfill({json:{sources:[{id:'station1',label:'Station 1',filename:'test.xlsx',sheets:['Scan Mould'],available:true}]},headers:{'Access-Control-Allow-Origin':testOrigin}}));
 let offline=false;
 await page.route('**/api/excel/records?*',r=>offline?r.abort():r.fulfill({json:{readOnly:true,historicalOnly:true,filename:'test.xlsx',sheet:'Scan Mould',sourceId:'station1',readAt:'2026-10-19T03:00:00Z',fileModifiedAt:'2026-10-16T03:00:00Z',totalValidRows:2,invalidRows:0,records:[{row:3,workOrder:'601234567',quantity:'60',unit:'sets',materialCode:'220TEST',description:'<img src=x> model',occurrences:2}]},headers:{'Access-Control-Allow-Origin':testOrigin}}));
 await page.goto('/');await expect(page.locator('#page-loader')).toBeHidden();await page.locator('[data-position="A1"]').click();await openSystemControl(page,'excel-open');
 await expect(page.locator('#excel-records-dialog')).toBeVisible();await expect(page.locator('#excel-record-list')).toContainText('601234567');
 await expect(page.locator('#excel-record-list')).toContainText('2 saved rows');await expect(page.locator('#excel-record-list img')).toHaveCount(0);
 await expect(page.locator('#parking-occupied')).toHaveText('0');await page.getByRole('button',{name:'Use details for A1'}).click();
 await expect(page.locator('#initial-check-dialog')).toBeVisible();await expect(page.locator('#check-work-order')).toHaveValue('601234567');await expect(page.locator('#check-quantity')).toHaveValue('60');await expect(page.locator('#check-physical')).not.toBeChecked();
 await page.locator('#check-close').click();await openSystemControl(page,'excel-open');offline=true;await page.locator('#excel-reload').click();
 await expect(page.locator('#excel-message')).toContainText('could not be read');await expect(page.locator('#excel-record-list')).toBeEmpty();await expect(page.locator('#parking-needs-check')).toHaveText('50');expect(writes).toEqual([]);
});

test('incoming work distinguishes the historical baseline, new rows and source failures',async({page})=>{
 const data={storage:'sqlserver',source:'station1',sheet:'Scan Mould',status:'monitoring',baselineAt:'2026-10-19T03:00:00Z',lastReadAt:'2026-10-19T03:01:00Z',sourceSavedAt:'2026-10-19T03:00:30Z',counts:{pending:0,review:0},items:[],nextBefore:null,placementEnabled:false};let offline=false;
 await page.route('**/api/incoming',r=>offline?r.abort():r.fulfill({json:data,headers:{'Access-Control-Allow-Origin':testOrigin}}));
 await page.goto('/');await expect(page.locator('#page-loader')).toBeHidden();await expect(page.locator('#incoming-state')).toContainText('Watching saved Station 1 rows');await expect(page.locator('#incoming-counts')).toContainText('0 new');
 await openSystemControl(page,'incoming-open');await expect(page.locator('#incoming-list')).toContainText('No new saved rows since the baseline');
 data.counts={pending:1,review:1};data.items=[{id:2,kind:'review',reason:'Repeated work order',record:{row:9,workOrder:'601234567',quantity:'12',unit:'sets',description:'<img src=x>'},observedAt:'2026-10-19T03:02:00Z'},{id:1,kind:'pending',reason:'New completed row',record:{row:8,workOrder:'601111111',quantity:'60',unit:'sets'},observedAt:'2026-10-19T03:01:00Z'}];
 await page.locator('#incoming-reload').click();await expect(page.locator('#incoming-counts')).toContainText('1 new');await expect(page.locator('#incoming-list')).toContainText('Needs review');await expect(page.locator('#incoming-list')).toContainText('601111111');await expect(page.locator('#incoming-list img')).toHaveCount(0);
 await expect(page.locator('#placement-confirm')).toBeDisabled();await expect(page.locator('#parking-occupied')).toHaveText('0');
 offline=true;await page.locator('#incoming-reload').click();await expect(page.locator('#incoming-state')).toHaveText('Incoming records unavailable');await expect(page.locator('#incoming-list')).toBeEmpty();await expect(page.locator('#incoming-counts')).toContainText('Counts unavailable');
 await page.keyboard.press('Escape');await expect(page.locator('#incoming-dialog')).toBeHidden();
});

for(const width of [1584,390])test(`worker reviews an incoming load, reserves a free position and confirms it is parked at ${width}px`,async({page})=>{
 await page.setViewportSize({width,height:990});
 const headers={'Access-Control-Allow-Origin':testOrigin,'Access-Control-Allow-Methods':'GET,POST,OPTIONS','Access-Control-Allow-Headers':'content-type'};
 const data=emptyParkingSnapshot();const place=data.positions.find(p=>p.id==='A1');Object.assign(place,{status:'available',version:1,lastConfirmedAt:'2026-10-19T03:00:00Z'});
 const assignmentId='11111111-1111-4111-8111-111111111111';const loadId='22222222-2222-4222-8222-222222222222';
 const incoming={storage:'sqlserver',source:'station1',sheet:'Scan Mould',status:'monitoring',baselineAt:'2026-10-19T03:00:00Z',lastReadAt:'2026-10-19T03:01:00Z',sourceSavedAt:'2026-10-19T03:00:30Z',counts:{pending:1,review:0},items:[{id:1,kind:'pending',reason:'New completed row',record:{row:9,workOrder:'601234567',materialCode:'220123456',description:'Test model',quantity:'60',unit:'sets'},observedAt:'2026-10-19T03:01:00Z'}],nextBefore:null,placementEnabled:true};
 const placements={storage:'sqlserver',sourceReady:true,availablePositions:[{id:'A1',version:1}],reservations:[]};const writes=[];
 await page.route('**/api/parking',r=>r.fulfill({json:data,headers}));await page.route('**/api/incoming',r=>r.fulfill({json:incoming,headers}));
 await page.route('**/api/placements',r=>r.fulfill({json:placements,headers}));
 await page.route('**/api/placements/**',async r=>{
  if(r.request().method()==='OPTIONS')return r.fulfill({status:204,headers});const body=r.request().postDataJSON();writes.push(body);
  if(r.request().url().endsWith('/reserve')){
   Object.assign(place,{status:'reserved',version:2,assignment:{id:assignmentId,loadId,status:'reserved',workOrder:'601234567',materialCode:'220123456',description:'Test model',quantity:body.quantity,unit:'sets',placedAt:null}});
   placements.availablePositions=[];placements.reservations=[{assignmentId,positionId:'A1',version:2,eventId:1,workOrder:'601234567',quantity:body.quantity,unit:'sets',startedAt:'2026-10-19T03:02:00Z',canConfirm:true}];incoming.counts.pending=0;incoming.items=[];
   return r.fulfill({json:{storage:'sqlserver',assignmentId,positionId:'A1',version:2,status:'reserved'},headers});
  }
  Object.assign(place,{status:'occupied',version:3});place.assignment.status='occupied';place.assignment.placedAt='2026-10-19T03:03:00Z';placements.reservations=[];
  return r.fulfill({json:{storage:'sqlserver',assignmentId,positionId:'A1',version:3,status:'occupied'},headers});
 });
 await page.goto('/');await expect(page.locator('#page-loader')).toBeHidden();await openSystemControl(page,'incoming-open');await page.getByRole('button',{name:'Review & reserve'}).click();
 await expect(page.locator('#placement-dialog')).toBeVisible();await expect(page.locator('#placement-position')).toHaveValue('A1');await expect(page.locator('#placement-record')).toContainText('601234567');
 await page.screenshot({path:path.join(process.env.TEMP,`trolley-placement-review-${width}.png`),fullPage:false});await expect(page.locator('#placement-quantity')).toHaveValue('60');expect(await page.locator('#placement-quantity').evaluate(el=>el.readOnly)).toBe(true);await expect(page.locator('#placement-message')).toContainText('One Excel row is one whole cart load');await page.locator('#placement-staff').fill('Test worker');await page.locator('#placement-checked').check();await page.locator('#placement-save').click();
 await expect(page.locator('#reservations-dialog')).toBeVisible();await expect(page.locator('#parking-reserved')).toHaveText('1');await expect(page.locator('#parking-occupied')).toHaveText('0');
 await page.screenshot({path:path.join(process.env.TEMP,`trolley-placement-reserved-${width}.png`),fullPage:false});await page.getByRole('button',{name:'Confirm parked at A1'}).click();await page.locator('#placement-checked').check();await page.locator('#placement-save').click();
 await expect(page.locator('#parking-occupied')).toHaveText('1');await expect(page.locator('#parking-reserved')).toHaveText('0');expect(writes).toHaveLength(2);expect(writes[0].quantity).toBe('60');expect(writes[1].expectedVersion).toBe(2);
});

test('empty reservation cancellation requires acknowledgment and retries the same request after an uncertain save',async({page})=>{
 const headers={'Access-Control-Allow-Origin':testOrigin,'Access-Control-Allow-Methods':'GET,POST,OPTIONS','Access-Control-Allow-Headers':'content-type'};
 const assignmentId='11111111-1111-4111-8111-111111111111',loadId='22222222-2222-4222-8222-222222222222';const data=emptyParkingSnapshot();const place=data.positions.find(p=>p.id==='A1');
 Object.assign(place,{status:'reserved',version:2,assignment:{id:assignmentId,loadId,status:'reserved',workOrder:'601234567',quantity:'30',unit:'sets',placedAt:null}});
 const placements={storage:'sqlserver',sourceReady:false,availablePositions:[],reservations:[{assignmentId,positionId:'A1',version:2,eventId:1,workOrder:'601234567',quantity:'30',unit:'sets',startedAt:'2026-10-19T03:02:00Z',canConfirm:false}]};const writes=[];
 await page.route('**/api/parking',r=>r.fulfill({json:data,headers}));await page.route('**/api/placements',r=>r.fulfill({json:placements,headers}));
 await page.route('**/api/placements/**',r=>{
  if(r.request().method()==='OPTIONS')return r.fulfill({status:204,headers});writes.push(r.request().postDataJSON());if(writes.length===1)return r.fulfill({status:503,json:{error:'Retry the same request to verify the save.'},headers});
  Object.assign(place,{status:'available',version:3,lastConfirmedAt:'2026-10-19T03:03:00Z',assignment:null});placements.reservations=[];
  return r.fulfill({json:{storage:'sqlserver',assignmentId,positionId:'A1',version:3,status:'available'},headers});
 });
 await page.goto('/');await expect(page.locator('#page-loader')).toBeHidden();await openSystemControl(page,'placement-confirm');await expect(page.getByRole('button',{name:'Confirm parked at A1'})).toBeDisabled();
 await page.getByRole('button',{name:'Cancel A1 reservation'}).click();await page.locator('#placement-staff').fill('Test worker');await page.locator('#placement-save').click();expect(writes).toHaveLength(0);
 await page.locator('#placement-checked').check();await page.locator('#placement-save').click();await expect(page.locator('#placement-message')).toContainText('Retry the same');await expect(page.locator('#placement-staff')).toHaveValue('Test worker');
 await page.locator('#placement-save').click();await expect(page.locator('#parking-available')).toHaveText('1');expect(writes[0].requestId).toBe(writes[1].requestId);await expect(page.locator('#parking-reserved')).toHaveText('0');
});


for(const width of [1584,390])test(`Paint release shows exact match and safely retries worker confirmation at ${width}px`,async({page})=>{
 await page.setViewportSize({width,height:990});
 const headers={'Access-Control-Allow-Origin':testOrigin};
 const assignmentId='11111111-1111-4111-8111-111111111111';
 const item={id:11,kind:'pending',reason:'New saved row',observedAt:'2026-10-19T03:00:00Z',record:{row:3,workOrder:'601123456',materialCode:'220123456',quantity:'60',unit:'sets',complete:true},match:{status:'matched',reason:'Exact whole-load match',assignmentId,positionId:'A1',version:3}};
 let released=false;const writes=[];
 const parking=emptyParkingSnapshot();
 await page.route('**/api/parking',r=>r.fulfill({headers,json:parking}));
 await page.route('**/api/releases',r=>r.fulfill({headers,json:{storage:'sqlserver',source:'paint',sheet:'PAINT IAM',status:'monitoring',baselineAt:'2026-10-19T01:00:00Z',items:released?[]:[item,{...item,id:12,match:{status:'review',reason:'Partial quantity. Review required.'}}],releaseEnabled:true,nextBefore:null}}));
 await page.route('**/api/releases/11/confirm',async r=>{
  if(r.request().method()==='OPTIONS')return r.fulfill({status:204,headers:{...headers,'Access-Control-Allow-Methods':'POST, OPTIONS','Access-Control-Allow-Headers':'Content-Type'}});
  writes.push(r.request().postDataJSON());
  if(writes.length===1){
   // The response was lost after an earlier release; another cart can now occupy A1.
   const p=parking.positions.find(p=>p.id==='A1');p.status='occupied';p.version=6;p.lastConfirmedAt='2026-10-19T04:00:00Z';
   p.assignment={id:'22222222-2222-4222-8222-222222222222',loadId:'33333333-3333-4333-8333-333333333333',status:'occupied',workOrder:'601999999',materialCode:'220999999',description:null,quantity:'12',unit:'sets',placedAt:'2026-10-19T04:00:00Z'};
   return r.fulfill({status:503,headers,json:{error:'Temporary failure. Keep details and retry.'}});
  }
  released=true;return r.fulfill({headers,json:{storage:'sqlserver',assignmentId,positionId:'A1',version:4,status:'available'}});
 });
 const errors=[];page.on('pageerror',e=>errors.push(e.message));await page.goto('/');
 await openSystemControl(page,'outgoing-open');await expect(page.locator('#outgoing-list')).toContainText('Partial quantity');
 await expect(page.locator('#outgoing-list button')).toHaveCount(1);
 await page.getByRole('button',{name:'Review release of A1'}).click();
 await page.locator('#release-staff').fill('Test Worker');await page.locator('#release-save').click();expect(writes).toHaveLength(0);
 await page.locator('#release-checked').check();await page.locator('#release-save').click();
 await expect(page.locator('#release-message')).toContainText('Temporary failure');await expect(page.locator('#release-staff')).toHaveValue('Test Worker');await expect(page.locator('#release-checked')).toBeChecked();
 await page.locator('#release-save').click();await expect(page.locator('#outgoing-message')).toContainText('Departure from A1 was saved');
 await expect(page.locator('#parking-occupied')).toHaveText('1');expect(writes).toHaveLength(2);expect(writes[0].requestId).toBe(writes[1].requestId);expect(writes[0].expectedVersion).toBe(3);expect(writes[0].physicalChecked).toBe(true);expect(errors).toEqual([]);
});


for(const width of [1584,390])test(`review screen inspects history and safely retries notes without parking writes at ${width}px`,async({page})=>{
 await page.setViewportSize({width,height:990});const headers={'Access-Control-Allow-Origin':testOrigin};
 const record={row:3,workOrder:'601123456',materialCode:'220123456',description:'<img src=x onerror=alert(1)>',quantity:'30',unit:'sets'};
 const event={id:12,kind:'review',reason:'Quantity changed; source requires review',record,observedAt:'2026-10-19T03:00:00Z'};
 const detail={storage:'sqlserver',eventId:12,source:'station1',sheet:'Scan Mould',row:3,currentEventId:12,present:true,origin:'new',sourceReviewRequired:true,sourceError:null,kind:'review',reason:event.reason,record,reviewVersion:0,canSaveNote:true,history:[event,{...event,id:11,record:{...record,quantity:'60'}}],nextBefore:null,historyBoundary:'Historical baseline stores fingerprints only.',notesBoundary:'Latest 20 decisions; earlier notes remain in SQL.',notes:[],assignments:[{assignmentId:'11111111-1111-4111-8111-111111111111',positionId:'A1',status:'occupied',workOrder:record.workOrder,materialCode:record.materialCode,quantity:'60',unit:'sets',relationship:'same-order-only'}]};
 const writes=[];let fail=true;
 await page.route('**/api/reviews?source=station1&scope=live',r=>r.fulfill({headers,json:{storage:'sqlserver',source:'station1',scope:'live',status:'review',items:[event],nextBefore:null}}));
 await page.route('**/api/reviews/12',r=>r.fulfill({headers,json:detail}));
 await page.route('**/api/reviews/12/notes',async r=>{
  if(r.request().method()==='OPTIONS')return r.fulfill({status:204,headers:{...headers,'Access-Control-Allow-Methods':'POST, OPTIONS','Access-Control-Allow-Headers':'Content-Type'}});
  writes.push(r.request().postDataJSON());if(fail){fail=false;return r.fulfill({status:503,headers,json:{error:'Temporary failure. Keep details and retry.'}});}
  return r.fulfill({headers,json:{storage:'sqlserver',eventId:12,reviewVersion:1,parkingChanged:false}});
 });
 const errors=[],otherWrites=[];page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(r.method()==='POST'&&!r.url().endsWith('/api/reviews/12/notes'))otherWrites.push(r.url());});
 await page.goto('/');await page.locator('#reviews-open').click();await page.getByRole('button',{name:'Inspect row 3'}).click();
 await expect(page.locator('#review-history')).toContainText('60 sets');await expect(page.locator('#review-history')).toContainText('30 sets');
 await expect(page.locator('#review-assignments')).toContainText('cart identity is not confirmed');await expect(page.locator('#review-record-warning')).toContainText('source requires review');
 await expect(page.locator('#review-detail-dialog img')).toHaveCount(0);
 await page.locator('#review-staff').fill('Test Reviewer');await page.locator('#review-reason').fill('Confirm actual quantity with supervisor');await page.locator('#review-decision').selectOption('escalate');await page.locator('#review-save').click();
 await expect(page.locator('#review-save-message')).toContainText('Temporary failure');await expect(page.locator('#review-reason')).toHaveValue('Confirm actual quantity with supervisor');await page.locator('#review-save').click();
 await expect(page.locator('#review-save-message')).toContainText('Parking states and source restrictions are unchanged');await expect(page.locator('#review-save')).toBeDisabled();
 expect(writes).toHaveLength(2);expect(writes[0]).toEqual(writes[1]);expect(writes[0].decision).toBe('escalate');expect(otherWrites).toEqual([]);expect(errors).toEqual([]);
});

test('review conflict retains findings and blocks a stale resubmission',async({page})=>{
 const headers={'Access-Control-Allow-Origin':testOrigin},record={row:3,workOrder:'601123456',quantity:'30',unit:'sets'};
 await page.route('**/api/reviews?source=station1&scope=live',r=>r.fulfill({headers,json:{storage:'sqlserver',source:'station1',scope:'live',status:'review',items:[{id:12,record,reason:'Needs review'}],nextBefore:null}}));
 await page.route('**/api/reviews/12',r=>r.fulfill({headers,json:{storage:'sqlserver',eventId:12,currentEventId:12,sheet:'Scan Mould',row:3,present:true,record,reason:'Needs review',reviewVersion:0,canSaveNote:true,history:[],notes:[],assignments:[],nextBefore:null}}));
 await page.route('**/api/reviews/12/notes',r=>r.request().method()==='OPTIONS'?r.fulfill({status:204,headers:{...headers,'Access-Control-Allow-Methods':'POST, OPTIONS','Access-Control-Allow-Headers':'Content-Type'}}):r.fulfill({status:409,headers,json:{error:'Another reviewer added a decision. Close and reopen.'}}));
 await page.goto('/');await page.locator('#reviews-open').click();await page.getByRole('button',{name:'Inspect row 3'}).click();await page.locator('#review-staff').fill('Test Reviewer');await page.locator('#review-reason').fill('Need supervisor decision');await page.locator('#review-save').click();
 await expect(page.locator('#review-save-message')).toContainText('Another reviewer');await expect(page.locator('#review-reason')).toHaveValue('Need supervisor decision');await expect(page.locator('#review-save')).toBeDisabled();
});


for(const width of [1584,390])test(`worker explicitly chooses one matching source position at ${width}px`,async({page})=>{
 await page.setViewportSize({width,height:990});const headers={'Access-Control-Allow-Origin':testOrigin};
 const first={assignmentId:'11111111-1111-4111-8111-111111111111',positionId:'A3',version:3,workOrder:'601123456',materialCode:'220123456',quantity:'60',unit:'sets',confirmedAt:'2026-10-19T01:00:00Z'};
 const second={...first,assignmentId:'22222222-2222-4222-8222-222222222222',positionId:'B7',version:5};
 const item={id:41,kind:'pending',reason:'New saved row',observedAt:'2026-10-19T03:00:00Z',record:{row:8,workOrder:first.workOrder,materialCode:first.materialCode,quantity:'60',unit:'sets',complete:true},match:{status:'selection-required',reason:'Choose the source position',candidates:[first,second],excludedLoads:0}};
 const parking=emptyParkingSnapshot();
 for(const c of [first,second]){const p=parking.positions.find(p=>p.id===c.positionId);p.status='occupied';p.version=c.version;p.lastConfirmedAt=c.confirmedAt;p.assignment={id:c.assignmentId,loadId:c.assignmentId,status:'occupied',workOrder:c.workOrder,materialCode:c.materialCode,description:null,quantity:c.quantity,unit:c.unit,placedAt:c.confirmedAt};}
 await page.route('**/api/parking',r=>r.fulfill({headers,json:parking}));
 let released=false;const posts=[];
 await page.route('**/api/releases',r=>r.fulfill({headers,json:{storage:'sqlserver',source:'paint',sheet:'PAINT IAM',status:'monitoring',releaseEnabled:true,items:released?[]:[item],nextBefore:null}}));
 await page.route('**/api/releases/41/confirm',r=>{
  if(r.request().method()==='OPTIONS')return r.fulfill({status:204,headers:{...headers,'Access-Control-Allow-Methods':'POST, OPTIONS','Access-Control-Allow-Headers':'Content-Type'}});
  posts.push(r.request().postDataJSON());
  if(posts.length===1)return r.fulfill({status:503,headers,json:{error:'Temporary failure. Retry the same selection.'}});
  if(posts[1].assignmentId!==second.assignmentId)return r.fulfill({status:409,headers,json:{error:'Wrong source position'}});
  released=true;Object.assign(parking.positions.find(p=>p.id==='B7'),{status:'available',assignment:null,version:6,lastConfirmedAt:'2026-10-19T04:00:00Z'});
  return r.fulfill({headers,json:{storage:'sqlserver',assignmentId:second.assignmentId,positionId:'B7',version:6,status:'available'}});
 });
 const errors=[];page.on('pageerror',e=>errors.push(e.message));await page.goto('/');await openSystemControl(page,'outgoing-open');await page.getByRole('button',{name:'Choose source position',exact:true}).click();
 await expect(page.locator('#release-position-options input:checked')).toHaveCount(0);await expect(page.locator('#release-save')).toBeDisabled();await expect(page.locator('#release-checked')).toBeDisabled();expect(posts).toHaveLength(0);
 const radioBox=await page.getByRole('radio',{name:'Source position A3',exact:true}).boundingBox();expect(radioBox.width).toBeLessThanOrEqual(24);expect(radioBox.height).toBeLessThanOrEqual(24);
 const cards=await page.locator('.release-choice').evaluateAll(nodes=>nodes.map(n=>n.getBoundingClientRect().height));for(const height of cards)expect(height).toBeLessThan(180);
 await page.getByRole('radio',{name:'Source position A3',exact:true}).check();await page.locator('#release-checked').check();
 await page.getByRole('radio',{name:'Source position B7',exact:true}).check();await expect(page.locator('#release-checked')).not.toBeChecked();
 await expect(page.locator('#release-title')).toHaveText('Confirm departure from B7');await expect(page.locator('#release-check-label')).toContainText('B7');
 await page.locator('#release-staff').fill('Test worker');await page.locator('#release-checked').check();
 await page.screenshot({path:path.join(process.env.TEMP,`trolley-position-choice-${width}.png`),fullPage:false});
 await page.locator('#release-save').click();await expect(page.locator('#release-message')).toContainText('Temporary failure');await expect(page.getByRole('radio',{name:'Source position B7',exact:true})).toBeChecked();
 await page.locator('#release-save').click();await expect(page.locator('#outgoing-message')).toContainText('Departure from B7 was saved');
 expect(posts).toHaveLength(2);expect(posts[0]).toEqual(posts[1]);expect(posts[0].positionSelected).toBe(true);expect(posts[0].expectedVersion).toBe(5);
 await page.locator('#outgoing-close').click();await page.locator('[data-position="A3"]').click();await expect(page.locator('#position-status')).toHaveText('Occupied');await expect(page.locator('[data-position="B7"]')).toHaveAttribute('data-state','available');expect(errors).toEqual([]);
});

test('malformed position choices fail closed without a release action',async({page})=>{
 const headers={'Access-Control-Allow-Origin':testOrigin};
 await page.route('**/api/releases',r=>r.fulfill({headers,json:{storage:'sqlserver',source:'paint',sheet:'PAINT IAM',status:'monitoring',releaseEnabled:true,items:[{id:3,record:{row:2,workOrder:'601123456'},observedAt:'2026-10-19T03:00:00Z',match:{status:'selection-required',reason:'Choose a position',candidates:[]}}],nextBefore:null}}));
 await page.goto('/');await openSystemControl(page,'outgoing-open');await expect(page.locator('#outgoing-message')).toContainText('could not be read');await expect(page.locator('#outgoing-list button')).toHaveCount(0);await expect(page.locator('#release-confirm')).toBeDisabled();
});

for(const width of [1280,390])test(`Thai switch persists and initial-check payload keeps canonical values at ${width}px`,async({page})=>{
 await page.setViewportSize({width,height:width===1280?720:844});
 const data=emptyParkingSnapshot();data.capabilities={initialCheck:true};const headers={'Access-Control-Allow-Origin':testOrigin};let posted;
 await page.route('**/api/parking',r=>r.fulfill({headers,json:data}));
 await page.route('**/api/parking/A1/initial-check',r=>{
  if(r.request().method()==='OPTIONS')return r.fulfill({status:204,headers:{...headers,'Access-Control-Allow-Methods':'POST, OPTIONS','Access-Control-Allow-Headers':'Content-Type'}});
  posted=r.request().postDataJSON();return r.fulfill({headers,json:{storage:'sqlserver',positionId:'A1',version:1,status:'occupied'}});
 });
 const errors=[];page.on('pageerror',e=>errors.push(e.message));await page.goto('/');
 await page.locator('#parking-language').selectOption('th');
 await expect(page.locator('html')).toHaveAttribute('lang','th');await expect(page.locator('h1')).toHaveText('พื้นที่จอดรถเข็น');
 await page.reload();await expect(page.locator('#parking-language')).toHaveValue('th');await expect(page.locator('#position-status')).toHaveText('รอตรวจสอบ');
 const size=await page.evaluate(()=>({width:document.documentElement.scrollWidth,height:document.documentElement.scrollHeight,innerWidth,innerHeight}));expect(size.width).toBeLessThanOrEqual(size.innerWidth);if(width===1280)expect(size.height).toBeLessThanOrEqual(size.innerHeight);
 await page.locator('[data-position="A1"]').click();await page.locator('#initial-check-open').click();
 await page.locator('#check-status').selectOption('occupied');await page.locator('#check-work-order').fill('601123456');await page.locator('#check-material').fill('220123456');await page.locator('#check-quantity').fill('60');await page.locator('#check-unit').selectOption('sets');await page.locator('#check-staff').fill('พนักงานตัวอย่าง');await page.locator('#check-reason').fill('ตรวจสอบงานและตำแหน่งจริงแล้ว');await page.locator('#check-physical').check();
 await page.screenshot({path:path.join(process.env.TEMP,`trolley-thai-check-${width}.png`)});
 await page.locator('#check-save').click();await expect(page.locator('#initial-check-dialog')).toBeHidden();
 expect(posted.status).toBe('occupied');expect(posted.load).toMatchObject({workOrder:'601123456',materialCode:'220123456',quantity:'60',unit:'sets'});expect(posted.reportedBy).toBe('พนักงานตัวอย่าง');
 await page.locator('#parking-language').selectOption('en');await expect(page.locator('html')).toHaveAttribute('lang','en');await expect(page.locator('h1')).toHaveText('Parking area');expect(errors).toEqual([]);
});

for(const width of [1584,390])test(`Thai departure choice retains assignment and requires explicit empty-space check at ${width}px`,async({page})=>{
 await page.setViewportSize({width,height:990});const headers={'Access-Control-Allow-Origin':testOrigin};
 const a={assignmentId:'11111111-1111-4111-8111-111111111111',positionId:'A3',version:3,workOrder:'601123456',materialCode:'220123456',quantity:'60',unit:'sets',confirmedAt:'2026-10-19T01:00:00Z'},b={...a,assignmentId:'22222222-2222-4222-8222-222222222222',positionId:'B7',version:5};let posted;
 await page.route('**/api/releases',r=>r.fulfill({headers,json:{storage:'sqlserver',source:'paint',sheet:'PAINT IAM',status:'monitoring',releaseEnabled:true,items:[{id:41,observedAt:'2026-10-19T03:00:00Z',record:{row:8,workOrder:a.workOrder,materialCode:a.materialCode,quantity:'60',unit:'sets'},match:{status:'selection-required',reason:'Several active loads share this work order. Select the position the work came from; only exact eligible whole loads are listed.',candidates:[a,b]}}],nextBefore:null}}));
 await page.route('**/api/releases/41/confirm',r=>{
  if(r.request().method()==='OPTIONS')return r.fulfill({status:204,headers:{...headers,'Access-Control-Allow-Methods':'POST, OPTIONS','Access-Control-Allow-Headers':'Content-Type'}});
  posted=r.request().postDataJSON();return r.fulfill({status:409,headers,json:{error:'The selected load or position changed or is no longer an eligible whole-load match. Refresh outgoing records.'}});
 });
 await page.goto('/?lang=th');await expect(page.locator('html')).toHaveAttribute('lang','th');await openSystemControl(page,'outgoing-open');await page.getByRole('button',{name:'เลือกตำแหน่งต้นทาง',exact:true}).click();
 await expect(page.locator('#release-position-options input:checked')).toHaveCount(0);await expect(page.locator('#release-save')).toBeDisabled();
 await page.getByRole('radio',{name:'ตำแหน่งต้นทาง B7',exact:true}).check();await expect(page.locator('#release-title')).toHaveText('ยืนยันนำงานออกจาก B7');await expect(page.locator('#release-record')).toContainText('601123456');await expect(page.locator('#release-record')).toContainText('60 ชุด');
 await page.locator('#release-staff').fill('พนักงานตัวอย่าง');await page.locator('#release-checked').check();await page.screenshot({path:path.join(process.env.TEMP,`trolley-thai-release-${width}.png`)});await page.locator('#release-save').click();
 await expect(page.locator('#release-message')).toContainText('งานหรือตำแหน่งที่เลือกเปลี่ยนไป');await expect(page.locator('#release-save')).toBeDisabled();
 expect(posted).toMatchObject({assignmentId:b.assignmentId,expectedVersion:5,positionSelected:true,physicalChecked:true});expect(posted.requestId).toMatch(/^[0-9a-f-]{36}$/);
});

test('Thai by default with English as an explicit retained option',async({page})=>{
 await page.goto('/');await expect(page.locator('html')).toHaveAttribute('lang','th');await expect(page.locator('h1')).toHaveText('พื้นที่จอดรถเข็น');await expect(page.locator('#parking-language')).toHaveValue('th');
 await page.locator('#parking-language').selectOption('en');await expect(page.locator('html')).toHaveAttribute('lang','en');await expect(page.locator('h1')).toHaveText('Parking area');
 await page.goto('/');await expect(page.locator('html')).toHaveAttribute('lang','en');
 await page.evaluate(()=>localStorage.removeItem('trolley-parking-language-v1'));await page.goto('/');await expect(page.locator('h1')).toHaveText('พื้นที่จอดรถเข็น');
});

test('Excel column M reports pending, saved and review without claiming a pending write succeeded',async({page})=>{
 let state={enabled:true,column:'M',pending:1,review:0,saved:0,lastWrittenAt:null};
 await page.route('**/api/excel-writeback',r=>r.fulfill({json:state,headers:{'Access-Control-Allow-Origin':testOrigin}}));
 await page.route('**/api/health',r=>r.fulfill({json:{database:'available'},headers:{'Access-Control-Allow-Origin':testOrigin}}));
 await page.goto('/');await expect(page.locator('#excel-writeback-status')).toHaveText('Waiting to write (1)');
 await expect(page.locator('#excel-writeback-message')).toContainText('saved in SQL');
 state={...state,pending:0,saved:1};await openSystemControl(page,'refresh-parking-status');await expect(page.locator('#excel-writeback-status')).toHaveText('Saved (1)');await expect(page.locator('#excel-writeback-message')).toBeHidden();
 state={...state,review:1};await openSystemControl(page,'refresh-parking-status');await expect(page.locator('#excel-writeback-status')).toHaveText('Needs review (1)');await expect(page.locator('#excel-writeback-message')).toContainText('No conflicting cell was overwritten');
});
test('Thai Excel column M uses factory wording and keeps disabled status honest',async({page})=>{
 await page.route('**/api/excel-writeback',r=>r.fulfill({json:{enabled:true,column:'M',pending:1,review:0,saved:0},headers:{'Access-Control-Allow-Origin':testOrigin}}));
 await page.goto('/');await expect(page.locator('#excel-writeback-status')).toHaveText('รอเขียนลง Excel (1)');
 await page.route('**/api/excel-writeback',r=>r.fulfill({json:{enabled:false,column:'M',pending:1,review:0,saved:0},headers:{'Access-Control-Allow-Origin':testOrigin}}));
 await openSystemControl(page,'refresh-parking-status');await expect(page.locator('#excel-writeback-status')).toHaveText('พักการเขียน');
});

test('Thai blocked workbook access remains visible even before the first confirmation',async({page})=>{
 await page.route('**/api/excel-writeback',r=>r.fulfill({json:{enabled:true,access:'blocked',column:'M',pending:0,review:0,saved:0},headers:{'Access-Control-Allow-Origin':testOrigin}}));
 await page.goto('/');await expect(page.locator('#excel-writeback-status')).toHaveText('รอสิทธิ์เขียนไฟล์ Excel');
 await expect(page.locator('#excel-writeback-message')).toContainText('เจ้าของไฟล์ตรวจสิทธิ์แก้ไข');
});

for(const language of ['th','en'])for(const [width,height] of [[1280,720],[1366,768]])for(const state of ['blocked','pending'])test(`Excel ${state} warning fits ${width}x${height} in ${language}`,async({page})=>{
 await page.addInitScript(lang=>localStorage.setItem('trolley-parking-language-v1',lang),language);
 await page.route('**/api/excel-writeback',r=>r.fulfill({json:{enabled:true,access:state==='blocked'?'blocked':'available',column:'M',pending:state==='pending'?1:0,review:0,saved:0},headers:{'Access-Control-Allow-Origin':testOrigin}}));
 await page.setViewportSize({width,height});await page.goto('/');
 await expect(page.locator('#page-loader')).toBeHidden();await expect(page.locator('#dashboard-write-status')).toBeVisible();
 const metrics=await page.evaluate(()=>({width:document.documentElement.scrollWidth,height:document.documentElement.scrollHeight}));
 expect(metrics.width).toBeLessThanOrEqual(width);expect(metrics.height).toBeLessThanOrEqual(height+1);
 const boxes=await page.locator('.parking-position,.parking-footer,#excel-writeback-message').evaluateAll(nodes=>nodes.map(n=>{const r=n.getBoundingClientRect();return {top:r.top,bottom:r.bottom,right:r.right}}));
 for(const box of boxes){expect(box.top).toBeGreaterThanOrEqual(0);expect(box.bottom).toBeLessThanOrEqual(height+1);expect(box.right).toBeLessThanOrEqual(width);}
 await page.locator('[data-position="B25"]').click();await expect(page.locator('#position-id')).toHaveText('B25');
});
