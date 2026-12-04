import {test,expect} from '@playwright/test';
import {createParkingPositions} from '../src/parking-model.js';
for(const width of [1920,1366,390])test(`Priority parameters opens the existing live editor at ${width}px`,async({page})=>{
 await page.setViewportSize({width,height:width<500?844:1080});
 await page.route('http://127.0.0.1:8000/**',route=>route.fulfill({contentType:'text/html',body:'<form><label>Age weight<input name="age_weight" value="50"></label><label>Finish weight<input name="finish_weight" value="50"></label><input name="finish_window_days" value="7"></form>'}));
 await page.goto('/?lang=en');await expect(page.locator('#page-loader')).toBeHidden();
 await expect(page).toHaveTitle('Finishing line Sequencing · Parking area');
 await expect(page.locator('.brand')).toContainText('Finishing line Sequencing');
 await page.locator('#priority-settings-open').click();await expect(page.locator('#priority-settings-dialog')).toBeVisible();
 await expect(page.frameLocator('#priority-settings-frame').locator('[name="age_weight"]')).toHaveValue('50');
 await expect(page.locator('#priority-settings-external')).toHaveAttribute('href',/127\.0\.0\.1:8000\/modules\/planning\/live\.php/);
 await page.locator('#priority-settings-close').click();await expect(page.locator('#priority-settings-dialog')).toBeHidden();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
});
for(const [width,height] of [[1920,1080],[1366,768],[390,844]])test(`Finishing priorities, larger board and COMEC areas at ${width}px`,async({page},testInfo)=>{
 const origin=new URL(process.env.TROLLEY_TEST_BASE_URL||'http://127.0.0.1:4180').origin;
 const positions=createParkingPositions().map(p=>({...p,version:0,lastConfirmedAt:null}));
 const priorities=[1,2,3].map(rank=>({rank,workOrder:'60120000'+rank,materialCode:'220123456',description:'SYNTHETIC DB1234',urgent:false}));
 for(const [id,index,material] of [['A1',0,'220123456'],['B2',1,'220999999'],['A10',2,'220123456']]){
  Object.assign(positions.find(p=>p.id===id),{status:'occupied',version:1,assignment:{id:`11111111-1111-4111-8111-11111111111${index}`,loadId:`22222222-2222-4222-8222-22222222222${index}`,status:'occupied',workOrder:priorities[index].workOrder,materialCode:material,description:'SYNTHETIC DB1234',quantity:'60',unit:'sets',placedAt:null}});
 }
 let stale=false,sourceReview=false,holdFinishing=false;const held=[],errors=[],writes=[];
 page.on('pageerror',error=>errors.push(error.message));page.on('request',r=>{if(!['GET','HEAD'].includes(r.method()))writes.push(r.url());});
 await page.route('**/api/**',route=>{
  const path=new URL(route.request().url()).pathname;
  if(path==='/api/finishing'&&holdFinishing){held.push(route);return;}
  const data={
   '/api/parking':{storage:'sqlserver',positions,warning:null,capabilities:{initialCheck:true}},
   '/api/health':{database:'available'},
   '/api/excel-writeback':{enabled:true,access:'available',column:'M',pending:0,review:0,saved:0},
   '/api/finishing':{status:stale?'stale':'available',source:'finishing-scheduling',readOnly:true,priorities,expiresAt:new Date(Date.now()+90000).toISOString()},
   '/api/incoming':{status:sourceReview?'review':'monitoring',counts:{pending:0,review:0},items:[],allocationMode:'automatic',liveStartedAt:'2026-11-20T01:00:00Z'},
   '/api/releases':{status:'monitoring',counts:{pending:0,review:0},items:[],releaseMode:'automatic',automaticReady:true},
   '/api/placements':{sourceReady:true,reservations:[],availablePositions:[]}
  }[path]??{};
  return route.fulfill({json:data,headers:{'Access-Control-Allow-Origin':origin}});
 });
 await page.setViewportSize({width,height});await page.clock.install();
 await page.goto('/?lang=th');await expect(page.locator('#page-loader')).toBeHidden();
 await expect(page.locator('[data-position="A1"]')).toHaveAttribute('data-priority','1');
 await expect(page.locator('[data-position="A10"]')).toHaveAttribute('data-priority','3');
 await expect(page.locator('[data-position="B2"]')).not.toHaveAttribute('data-priority',/.+/);
 await expect(page.locator('.parking-position')).toHaveCount(50);await expect(page.locator('.priority-job')).toHaveCount(3);
 await expect(page.locator('.priority-job[data-rank="2"]')).toBeDisabled();
 await page.locator('.priority-job[data-rank="3"]').click();await expect(page.locator('#position-id')).toHaveText('A10');
 await expect(page.locator('#parking-work-order')).toHaveText('601200003');
 const board=await page.locator('.parking-board').boundingBox(),oe=await page.locator('.comec-oe').boundingBox(),iam=await page.locator('.comec-iam').boundingBox();
 expect(oe.x).toBeLessThan(iam.x);expect(Math.abs(oe.y-iam.y)).toBeLessThan(2);
 if(width>=1000){expect(board.height).toBeGreaterThan(height*.4);expect(oe.y-board.y-board.height).toBeLessThan(18);expect(oe.y).toBeGreaterThan(board.y+board.height-2);expect(await page.evaluate(()=>document.documentElement.scrollHeight<=innerHeight+1)).toBe(true);}
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 await page.screenshot({path:testInfo.outputPath(`finishing-${width}.png`),fullPage:width<1000});
 await page.locator('#system-status-open').click();await expect(page.locator('#system-status-dialog')).toBeVisible();await expect(page.locator('#excel-writeback-status')).toBeVisible();await page.locator('#system-status-close').click();
 holdFinishing=true;await page.evaluate(()=>Object.defineProperty(document,'hidden',{configurable:true,value:true}));
 await page.clock.setSystemTime(new Date(Date.now()+91000));
 await page.evaluate(()=>{Object.defineProperty(document,'hidden',{configurable:true,value:false});document.dispatchEvent(new Event('visibilitychange'));});
 await expect(page.locator('[data-position="A1"]')).not.toHaveAttribute('data-priority',/.+/);
 await expect(page.locator('#finishing-feed-status')).toHaveAttribute('data-state','unavailable');
 holdFinishing=false;for(const route of held)await route.fulfill({json:{status:'available',priorities,expiresAt:new Date(await page.evaluate(()=>Date.now())+90000).toISOString()},headers:{'Access-Control-Allow-Origin':origin}});
 await expect(page.locator('[data-position="A1"]')).toHaveAttribute('data-priority','1');
 await page.evaluate(()=>Object.defineProperty(document,'hidden',{configurable:true,value:true}));await page.clock.runFor(91000);
 await expect(page.locator('[data-position="A1"]')).not.toHaveAttribute('data-priority',/.+/);
 await expect(page.locator('#finishing-feed-status')).toHaveAttribute('data-state','unavailable');
 await page.evaluate(()=>{Object.defineProperty(document,'hidden',{configurable:true,value:false});document.dispatchEvent(new Event('visibilitychange'));});
 sourceReview=true;await page.clock.runFor(11000);await expect(page.locator('#dashboard-workflow-warning')).toBeVisible();
 stale=true;await page.clock.runFor(16000);await expect(page.locator('[data-position="A1"]')).not.toHaveAttribute('data-priority',/.+/);await expect(page.locator('.priority-job')).toHaveCount(0);
 expect(errors).toEqual([]);expect(writes).toEqual([]);
});
