import {test,expect} from '@playwright/test';
import {spawn} from 'node:child_process';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import readline from 'node:readline';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
let child,url;
test.beforeAll(async()=>{
 child=spawn(process.env.TROLLEY_TEST_PYTHON||'python',[path.join(root,'tests/tv_browser_fixture.py')],{cwd:root,stdio:['ignore','pipe','pipe']});
 url=await new Promise((resolve,reject)=>{const timer=setTimeout(()=>reject(Error('TV fixture startup timed out')),10000);const lines=readline.createInterface({input:child.stdout});lines.once('line',line=>{clearTimeout(timer);try{resolve(JSON.parse(line).url)}catch(e){reject(e)}});child.once('error',reject);child.stderr.on('data',d=>process.stderr.write(d));});
});
test.afterAll(()=>{child?.kill();});
for(const width of [1920,1366,390])test(`TV dashboard reads through gateway and recovers without enabling writes at ${width}px`,async({page,request},testInfo)=>{
 await page.setViewportSize({width,height:width===390?844:width===1366?768:1080});const errors=[],directApi=[];
 page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(r.url().includes(':4182'))directApi.push(r.url());});
 await request.get(url+'/fixture/online');await page.goto(url+'/?lang=th');await expect(page.locator('#page-loader')).toBeHidden();
 await expect(page.locator('html')).toHaveAttribute('data-tv-display','true');await expect(page.locator('#parking-occupied')).toHaveText('1');await expect(page.locator('.parking-position')).toHaveCount(50);
 for(const id of ['initial-check-open','placement-confirm','release-confirm','priority-settings-open'])await expect(page.locator('#'+id)).toBeHidden();
 await page.locator('[data-position="A1"]').click();await expect(page.locator('#parking-work-order')).toHaveText('TV-TEST-001');
 await page.screenshot({path:testInfo.outputPath('tv-map.png'),fullPage:width!==390});
 await page.locator('#finishing-open').click();await expect(page.locator('.finishing-load')).toHaveCount(1);await page.locator('#finishing-dialog').screenshot({path:testInfo.outputPath('tv-finishing.png')});await page.locator('#finishing-close').click();
 for(const [open,list,close] of [['outgoing-open','outgoing-list','outgoing-close'],['incoming-open','incoming-list','incoming-close'],['excel-open','excel-record-list','excel-close']]){
  await page.locator('#system-status-open').click();await page.locator('#'+open).click();await expect(page.locator('#'+list+' article')).toHaveCount(1);await expect(page.locator('#'+list+' button')).toBeHidden();await page.locator('#'+close).click();
 }
 const denied=await request.post(url+'/api/placements/reserve',{data:{}});expect(denied.status()).toBe(405);
 await page.locator('#reviews-open').click();await expect(page.locator('#live-start-open')).toBeHidden();await page.locator('#reviews-close').click();
 expect((await request.get(url+'/api/live-start')).status()).toBe(400);
 expect((await request.post(url+'/api/live-start',{data:{}})).status()).toBe(405);
 expect(await page.evaluate(async()=>{try{await fetch('http://127.0.0.1:4182/api/live-start');return false}catch{return true}})).toBe(true);
 await request.get(url+'/fixture/offline');await page.locator('#system-status-open').click();await page.locator('#refresh-parking-status').click();await page.locator('#system-status-close').click();await expect(page.locator('#parking-occupied')).toHaveText('0');await expect(page.locator('#parking-needs-check')).toHaveText('50');await expect(page.locator('#parking-work-order')).not.toHaveText('TV-TEST-001');
 await request.get(url+'/fixture/online');await page.locator('#system-status-open').click();await page.locator('#refresh-parking-status').click();await page.locator('#system-status-close').click();await expect(page.locator('#parking-occupied')).toHaveText('1');
 expect(directApi).toEqual([]);expect(errors).toEqual([]);expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);if(width>=1000)expect(await page.evaluate(()=>document.documentElement.scrollHeight<=innerHeight+1)).toBe(true);
});
