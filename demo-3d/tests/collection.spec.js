import {test,expect} from '@playwright/test';
import {createParkingPositions} from '../src/parking-model.js';
for(const [width,height,lang] of [[1920,1080,'en'],[1366,768,'th'],[390,844,'th']])test(`Excel-driven OE/IAM pickup queues at ${width}px`,async({page},testInfo)=>{
 const origin=new URL(process.env.TROLLEY_TEST_BASE_URL||'http://127.0.0.1:4180').origin;
 const positions=createParkingPositions().map(p=>({...p,version:0,lastConfirmedAt:null}));
 const items=[];
 for(const [index,id,line] of [[1,'A1','OE'],[2,'B2','IAM'],[3,'A3','OE'],[4,'B3',null],[5,'A4','OE']]){
  const assignment={id:`11111111-1111-4111-8111-11111111111${index}`,loadId:`22222222-2222-4222-8222-22222222222${index}`,status:'occupied',workOrder:'60120000'+index,materialCode:'22012345'+index,description:'SYNTHETIC DB123'+index,quantity:'60',unit:'sets',placedAt:null};
  Object.assign(positions.find(p=>p.id===id),{status:'occupied',version:1,assignment});
  if(['A3','B3'].includes(id)){assignment.status='reserved';assignment.automatic=true;assignment.instruction={status:'saved',row:100+index,savedAt:'2026-11-20T00:00:00Z'};positions.find(p=>p.id===id).status='reserved';}
  items.push({assignmentId:assignment.id,positionId:id,workOrder:assignment.workOrder,materialCode:assignment.materialCode,description:assignment.description,quantity:'60',unit:'sets',line,planRank:40+index,collectionRank:index,locationBasis:'confirmed'});
 }
 const blocked={...items.pop(),reason:'drawn',recordedLines:['OE']};let stale=false,drawn=false;
 const errors=[],writes=[];page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(!['GET','HEAD'].includes(r.method()))writes.push(r.url());});
 await page.route('**/api/**',route=>{
  const pathname=new URL(route.request().url()).pathname;
  const active=drawn?items.slice(1).map((i,index)=>({...i,collectionRank:index+1})):items;
  const data={
   '/api/parking':{storage:'sqlserver',positions,warning:null,capabilities:{initialCheck:true}},'/api/health':{database:'available'},
   '/api/excel-writeback':{enabled:true,access:'available',pending:0,review:0,saved:0},
   '/api/finishing':{status:stale?'stale':'available',priorities:[],expiresAt:new Date(Date.now()+90000).toISOString(),collection:{status:'available',schema:1,routingStatus:'available',items:active,blocked:drawn?[blocked,{...items[0],reason:'drawn',recordedLines:['OE']}]:[blocked]}},
   '/api/incoming':{status:'monitoring',counts:{pending:0,review:0},items:[],allocationMode:'automatic',liveStartedAt:'2026-11-20T00:00:00Z'},
   '/api/releases':{status:'monitoring',counts:{pending:0,review:0},items:[],releaseMode:'automatic',automaticReady:true},
   '/api/placements':{sourceReady:true,reservations:[],availablePositions:[]}
  }[pathname]??{};return route.fulfill({json:data,headers:{'Access-Control-Allow-Origin':origin}});
 });
 await page.setViewportSize({width,height});await page.clock.install();await page.goto('/?lang='+lang);await expect(page.locator('#page-loader')).toBeHidden();
 await expect(page.locator('#collection-oe-next')).toContainText('A1');await expect(page.locator('#collection-oe-next')).toContainText('601200001');
 await expect(page.locator('#collection-iam-next')).toContainText('B2');await expect(page.locator('#collection-iam-next')).toContainText('601200002');
 await expect(page.locator('#collection-oe-recorded')).toContainText('A4');await expect(page.locator('#collection-oe-next')).not.toContainText('A4');
 await expect(page.locator('#collection-oe-next')).not.toContainText('B3');await expect(page.locator('#collection-iam-next')).not.toContainText('B3');
 await expect(page.locator('#collection-unassigned-jobs button')).toHaveCount(1);await expect(page.locator('#collection-unassigned-jobs')).toContainText('B3');await expect(page.locator('#priority-jobs')).not.toContainText('B3');await expect(page.locator('#collection-message')).toBeVisible();
 await expect(page.locator('#collection-oe-following .collection-assigned-label')).toBeVisible();await expect(page.locator('#collection-unassigned-jobs .collection-assigned-label')).toBeVisible();
 await page.locator('#collection-iam-next button').click();await expect(page.locator('#position-id')).toHaveText('B2');await expect(page.locator('#parking-work-order')).toHaveText('601200002');
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 if(width>=1000)expect(await page.evaluate(()=>document.documentElement.scrollHeight<=innerHeight+1)).toBe(true);
 if(width>=1000)expect(await page.evaluate(()=>document.querySelector('#collection-unassigned').getBoundingClientRect().bottom<document.querySelector('.position-details').getBoundingClientRect().bottom)).toBe(true);
 await page.screenshot({path:testInfo.outputPath(`collection-${width}.png`),fullPage:width<1000});
 Object.assign(positions.find(p=>p.id==='B2'),{status:'available',version:2,assignment:null,lastConfirmedAt:'2026-11-20T00:01:00Z'});
 await page.clock.runFor(6000);await expect(page.locator('#collection-iam-next button')).toHaveCount(0);
 await expect(page.locator('#collection-iam-count')).toHaveText(lang==='th'?'รอระบุไลน์':'Line not confirmed');
 await expect(page.locator('#collection-iam-next')).toContainText('OE');await expect(page.locator('#collection-iam-next')).toContainText('IAM');
 drawn=true;await page.clock.runFor(16000);await expect(page.locator('#collection-oe-next')).not.toContainText('A1');await expect(page.locator('#collection-oe-recorded')).toContainText('A1');
 stale=true;await page.clock.runFor(16000);await expect(page.locator('#priority-jobs button')).toHaveCount(0);await expect(page.locator('#collection-oe-recorded')).toBeEmpty();await expect(page.locator('#collection-unassigned')).toBeHidden();
 await expect(page.locator('#collection-oe-count')).toHaveText(lang==='th'?'กำลังตรวจข้อมูล':'Checking collection data');
 await expect(page.locator('#collection-oe-next')).toContainText('Excel');
 expect(errors).toEqual([]);expect(writes).toEqual([]);
});
