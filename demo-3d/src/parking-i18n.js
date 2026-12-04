import thai from './parking-th.js';

const preferenceKey='trolley-parking-language-v1';
export function preferredLanguage(search='',stored='th'){
 const requested=new URLSearchParams(search).get('lang');
 return requested==='en'||requested==='th'?requested:stored==='en'?'en':'th';
}
let stored='th';try{stored=localStorage.getItem(preferenceKey)||'th';}catch{}
export const language=preferredLanguage(globalThis.location?.search,stored);
export const dateLocale=language==='th'?'th-TH-u-ca-gregory':'en-GB';

// Templates use numbered placeholders; interpolated business values are never translated.
export function translate(key,values=[],lang=language){
 const text=lang==='th'?(thai[key]??key):key;
 return typeof text==='string'?text.replace(/\{(\d+)\}/g,(match,index)=>index<values.length?String(values[index]):match):text;
}
export function t(key,...values){
 if(Array.isArray(key)&&Object.hasOwn(key,'raw'))return translate(key.map((part,i)=>part+(i<values.length?`{${i}}`:'')).join(''),values);
 return translate(key);
}
export function unit(value){return language==='th'?({sets:'ชุด',pcs:'ชิ้น'}[value]??value):value;}
export function serviceStatus(ready){return language==='th'?(ready?'พร้อมใช้งาน':'ไม่พร้อมใช้งาน'):(ready?'Available':'Unavailable');}
export function status(value){return t(({
 available:'Available',reserved:'Reserved',occupied:'Occupied','needs-check':'Needs check',
 monitoring:'Watching saved rows',review:'Needs review',pending:'Pending',unavailable:'Unavailable',
 'not-started':'Not started',released:'Released',cancelled:'Cancelled'
})[value]??value);}

export function translateStatic(root=document.body){
 const walk=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);
 for(let node=walk.nextNode();node;node=walk.nextNode()){
  if(node.parentElement?.closest('script,style,svg,input,textarea,[data-business-value]'))continue;
  const key=node.nodeValue.trim();
  if(Object.hasOwn(thai,key))node.nodeValue=node.nodeValue.replace(key,t(key));
 }
 for(const element of root.querySelectorAll('[aria-label],[placeholder],[title]'))for(const attr of ['aria-label','placeholder','title']){
  const value=element.getAttribute(attr);if(value&&Object.hasOwn(thai,value))element.setAttribute(attr,t(value));
 }
}
if(typeof document!=='undefined'){
 document.documentElement.lang=language;
 document.title=t('Finishing line Sequencing · Parking area');
 translateStatic();
 const picker=document.getElementById('parking-language');
 if(picker){
  picker.value=language;
  picker.addEventListener('change',()=>{
   const selected=picker.value==='th'?'th':'en';
   try{localStorage.setItem(preferenceKey,selected);}catch{}
   const target=new URL(location.href);target.searchParams.set('lang',selected);location.assign(target.href);
  });
 }
}
