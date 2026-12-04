import {test,expect} from '@playwright/test';
import {createParkingPositions} from '../src/parking-model.js';
const origin=new URL(process.env.TROLLEY_TEST_BASE_URL||'http://127.0.0.1:4180').origin;
const headers={'Access-Control-Allow-Origin':origin,'Access-Control-Allow-Methods':'GET, POST, OPTIONS','Access-Control-Allow-Headers':'Content-Type'};
const preview=()=>({storage:'sqlserver',enabled:true,token:'synthetic-reviewed-token',expiresAt:Date.now()/1000+300,eventBoundary:100,inventory:{checked:1,needsCheck:49,total:50},blockers:[],sources:[{source:'station1',sheet:'Scan Mould',available:true,historicalRows:20,completeRows:19,highRow:24,sha256:'a'.repeat(64),fileModifiedAt:'2026-11-17T01:00:00Z',reviewRequired:true},{source:'paint',sheet:'PAINT IAM',available:true,historicalRows:30,completeRows:30,highRow:33,sha256:'b'.repeat(64),fileModifiedAt:'2026-11-17T01:00:00Z',reviewRequired:true}]});
const receipt=(body,p)=>({storage:'sqlserver',startId:body.requestId,startedAt:'2026-11-17T02:00:00Z',parkingChanged:false,workbookChanged:false,reportedBy:body.reportedBy,reason:body.reason,sources:p.sources.map(s=>({...s,eventBoundary:p.eventBoundary}))});
async function fixture(page,{blockers=[],unavailable=false,onPost}={}){
 const state={preview:{...preview(),writer:{enabled:true,access:'available',column:'M'}},previewReads:0,posts:[],reads:[],history:[]};state.preview.blockers=blockers;
 if(unavailable)state.preview.sources[1]={...state.preview.sources[1],available:false,historicalRows:null,completeRows:null,sha256:null,fileModifiedAt:null};
 const positions=createParkingPositions().map(p=>({...p,version:0,lastConfirmedAt:null}));Object.assign(positions.find(p=>p.id==='A1'),{status:'available',version:1,lastConfirmedAt:'2026-11-17T00:00:00Z'});
 await page.route('**/api/**',async route=>{
  const request=route.request(),url=new URL(request.url());if(request.method()==='OPTIONS')return route.fulfill({status:204,headers});
  if(url.pathname==='/api/live-start'&&request.method()==='POST'){
   const body=request.postDataJSON();state.posts.push(body);if(onPost)return onPost(route,body,state);
   const result=receipt(body,state.preview);state.history=[result];return route.fulfill({headers,json:result});
  }
  if(url.pathname==='/api/live-start'){state.previewReads++;return route.fulfill({headers,json:state.preview});}
  if(url.pathname==='/api/live-start/history')return route.fulfill({headers,json:{storage:'sqlserver',items:state.history}});
  if(url.pathname==='/api/parking')return route.fulfill({headers,json:{storage:'sqlserver',positions,warning:null,capabilities:{initialCheck:true}}});
  if(url.pathname==='/api/health')return route.fulfill({headers,json:{database:'available'}});
  if(url.pathname==='/api/excel-writeback')return route.fulfill({headers,json:{enabled:true,access:'available',column:'M',pending:0,review:0,saved:0}});
  if(url.pathname==='/api/excel/sources')return route.fulfill({headers,json:{sources:[]}});
  if(url.pathname==='/api/reviews'){
   state.reads.push(url.search);const scope=url.searchParams.get('scope')||'live',source=url.searchParams.get('source')||'station1';
   const item={id:42,kind:'review',reason:'Historical synthetic record',historical:true,observedAt:'2026-11-10T01:00:00Z',record:{row:42,workOrder:'601999991',materialCode:'220999991',description:'TEST DB1',quantity:'60',unit:'sets'}};
   return route.fulfill({headers,json:{storage:'sqlserver',source,scope,status:'monitoring',counts:{pending:0,review:scope==='history'?1:0},items:scope==='history'&&!url.searchParams.has('before')?[item]:[],nextBefore:scope==='history'&&!url.searchParams.has('before')?42:null,liveStartedAt:null}});
  }
  const source=url.pathname==='/api/releases'?'paint':'station1';
  return route.fulfill({headers,json:{storage:'sqlserver',source,sheet:source==='paint'?'PAINT IAM':'Scan Mould',status:'monitoring',items:[],counts:{pending:0,review:0},nextBefore:null,availablePositions:[{id:'A1',version:1}],reservations:[],sourceReady:true}});
 });
 return state;
}
async function open(page,lang='en'){
 await page.goto('/?lang='+lang);await expect(page.locator('#page-loader')).toBeHidden();await page.locator('#reviews-open').click();
 await expect(page.locator('#live-start-open')).toHaveCount(1,{timeout:1500});await page.locator('#live-start-open').click();await expect(page.locator('#live-start-dialog')).toBeVisible();
}
async function fill(page){
 await page.locator('#live-start-staff').fill('Test supervisor');await page.locator('#live-start-reason').fill('Agreed synthetic live start');
 for(const id of ['historical','whole-load','sources-ack','inventory'])await page.locator('#live-start-'+id).check();
 await page.locator('#live-start-review').click();await expect(page.locator('#live-start-confirmation')).toBeVisible();
}

test('supervisor preview requires both reviewed sources and explicit final confirmation',async({page})=>{
 const state=await fixture(page);const errors=[];page.on('pageerror',e=>errors.push(e.message));page.on('console',m=>{if(['error','warning'].includes(m.type()))errors.push(m.text())});await open(page);
 await expect(page).toHaveURL(origin+'/?lang=en');await expect(page).toHaveTitle('Finishing line Sequencing · Parking area');await expect(page.locator('vite-error-overlay')).toHaveCount(0);
 await expect(page.locator('#live-start-sources')).toContainText('Scan Mould');await expect(page.locator('#live-start-sources')).toContainText('PAINT IAM');
 await expect(page.locator('#live-start-inventory-summary')).toContainText('1 of 50');expect(state.posts).toHaveLength(0);
 await fill(page);expect(state.posts).toHaveLength(0);await page.locator('#live-start-confirm').click();
 await expect(page.locator('#live-start-message')).toContainText('Live tracking started');expect(state.posts).toHaveLength(1);
 expect(state.posts[0]).toMatchObject({token:'synthetic-reviewed-token',historicalOnly:true,wholeLoad:true,authoritativeSources:true,inventoryAcknowledged:true});expect(errors).toEqual([]);
});
test('all blockers stay visible including an unavailable second source',async({page})=>{
 const state=await fixture(page,{unavailable:true,blockers:['Excel column M saving is blocked or disabled.','Confirm at least one parking space on the floor.','The PAINT IAM source is unavailable or invalid.']});await open(page);
 await expect(page.locator('#live-start-blockers li')).toHaveCount(3);await expect(page.locator('#live-start-sources')).toContainText('PAINT IAM');
 await expect(page.locator('#live-start-sources')).toContainText('Unavailable');await expect(page.locator('#live-start-review')).toBeDisabled();expect(state.posts).toHaveLength(0);
});
test('an uncertain response preserves the exact UUID and details across close and reopen',async({page})=>{
 const state=await fixture(page,{onPost:(route,body,s)=>s.posts.length===1?route.abort():route.fulfill({headers,json:receipt(body,s.preview)})});await open(page);await fill(page);await page.locator('#live-start-confirm').click();
 await expect(page.locator('#live-start-message')).toContainText('may have applied');await expect(page.locator('#live-start-staff')).toBeDisabled();
 await page.locator('#live-start-close').click();await page.locator('#live-start-open').click();await page.locator('#live-start-confirm').click();
 await expect(page.locator('#live-start-message')).toContainText('Live tracking started');expect(state.posts).toHaveLength(2);expect(state.posts[1]).toEqual(state.posts[0]);
});
test('a changed-source conflict requires a new preview and a new UUID',async({page})=>{
 const state=await fixture(page,{onPost:(route,body,s)=>s.posts.length===1?route.fulfill({status:409,headers,json:{error:'Sources or parking changed. Read a new preview before confirming.'}}):route.fulfill({headers,json:receipt(body,s.preview)})});await open(page);await fill(page);await page.locator('#live-start-confirm').click();
 await expect(page.locator('#live-start-message')).toContainText('Read a new preview');await expect(page.locator('#live-start-review')).toBeDisabled();
 await page.locator('#live-start-refresh').click();await fill(page);await page.locator('#live-start-confirm').click();await expect(page.locator('#live-start-message')).toContainText('Live tracking started');
 expect(state.posts).toHaveLength(2);expect(state.posts[1].requestId).not.toBe(state.posts[0].requestId);
});
test('a malformed success receipt remains uncertain and can be retried safely',async({page})=>{
 const state=await fixture(page,{onPost:(route,body,s)=>route.fulfill({headers,json:s.posts.length===1?{...receipt(body,s.preview),workbookChanged:true}:receipt(body,s.preview)})});await open(page);await fill(page);await page.locator('#live-start-confirm').click();
 await expect(page.locator('#live-start-message')).toContainText('could not be verified');await page.locator('#live-start-confirm').click();await expect(page.locator('#live-start-message')).toContainText('Live tracking started');expect(state.posts[1]).toEqual(state.posts[0]);
});
test('back to edit requires a new preview fresh acknowledgments and new UUID',async({page})=>{
 await page.addInitScript(()=>{globalThis.startUUIDs=[];const original=crypto.randomUUID.bind(crypto);crypto.randomUUID=()=>{const id=original();startUUIDs.push(id);return id;};});
 const state=await fixture(page);await open(page);await fill(page);
 const firstUUID=await page.evaluate(()=>startUUIDs.at(-1));
 await page.locator('#live-start-back').click();
 await expect.poll(()=>state.previewReads).toBe(2);
 for(const id of ['historical','whole-load','sources-ack','inventory'])await expect(page.locator('#live-start-'+id)).not.toBeChecked();
 await page.locator('#live-start-reason').fill('Different agreed synthetic reason');
 for(const id of ['historical','whole-load','sources-ack','inventory'])await page.locator('#live-start-'+id).check();
 await page.locator('#live-start-review').click();await page.locator('#live-start-confirm').click();
 expect(state.posts).toHaveLength(1);expect(state.posts[0].reason).toBe('Different agreed synthetic reason');expect(state.posts[0].requestId).not.toBe(firstUUID);
});
for(const lang of ['en','th'])test(`preview gates and identifiable saved receipts are visible in ${lang}`,async({page})=>{
 const state=await fixture(page);await open(page,lang);
 await expect(page.locator('#live-start-sources')).toContainText(lang==='en'?'Restriction will be cleared':'ปลดข้อจำกัด');
 await expect(page.locator('#live-start-writer')).toContainText(lang==='en'?'Column M access check passed':'ตรวจสิทธิ์เขียนคอลัมน์ M ผ่าน');
 await fill(page);await page.locator('#live-start-confirm').click();await expect(page.locator('#live-start-receipt')).toContainText(state.posts[0].requestId);
 await expect(page.locator('#live-start-receipt')).toContainText('a'.repeat(64));await expect(page.locator('#live-start-receipt')).toContainText('b'.repeat(64));
 await expect(page.locator('#live-start-receipt')).toContainText('100');await expect(page.locator('#live-start-receipt')).toContainText('20');await expect(page.locator('#live-start-receipt')).toContainText('30');
 await page.locator('#live-start-history-load').click();await expect(page.locator('#live-start-history')).toContainText(state.posts[0].requestId);await expect(page.locator('#live-start-history')).toContainText('b'.repeat(64));
});
test('a busy workbook gives actionable guidance and allows a fresh preview',async({page})=>{
 const state=await fixture(page,{onPost:route=>route.fulfill({status:409,headers,json:{error:'Close both Excel workbooks, wait for saving and sync, then read a new preview.'}})});await open(page);await fill(page);await page.locator('#live-start-confirm').click();
 await expect(page.locator('#live-start-message')).toContainText('Close both Excel workbooks');await expect(page.locator('#live-start-refresh')).toBeEnabled();expect(state.posts).toHaveLength(1);
});
test('history scopes reset the page cursor when changing the source',async({page})=>{
 const state=await fixture(page);await page.goto('/?lang=en');await page.locator('#reviews-open').click();await page.locator('#reviews-scope').selectOption('history');
 await expect(page.locator('#reviews-list')).toContainText('601999991');await page.locator('#reviews-more').click();
 await expect.poll(()=>state.reads.some(q=>q.includes('before=42'))).toBe(true);await page.locator('#reviews-source').selectOption('paint');
 await expect.poll(()=>state.reads.at(-1)).toContain('source=paint');expect(state.reads.at(-1)).not.toContain('before=');
});
for(const width of [1366,390])test(`Thai supervisor controls remain readable and keyboard-closeable at ${width}px`,async({page},testInfo)=>{
 await page.setViewportSize({width,height:width===390?844:768});const state=await fixture(page);const errors=[];page.on('pageerror',e=>errors.push(e.message));await open(page,'th');
 await expect(page.locator('#live-start-title')).toHaveText('เริ่มติดตามงานรอบใหม่');await expect(page.locator('#live-start-sources')).toContainText('จุดที่ 1');
 await fill(page);await page.locator('#live-start-confirm').scrollIntoViewIfNeeded();await page.screenshot({path:testInfo.outputPath('supervisor-start-thai.png')});
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);expect(await page.locator('#live-start-dialog').evaluate(e=>e.scrollWidth<=e.clientWidth+1)).toBe(true);
 await page.keyboard.press('Escape');await expect(page.locator('#live-start-dialog')).toBeHidden();expect(state.posts).toHaveLength(0);expect(errors).toEqual([]);
});
