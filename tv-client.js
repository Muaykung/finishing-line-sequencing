// Loaded only by the read-only TV gateway, before the unchanged worker UI modules.
(()=>{
 const original=window.fetch.bind(window);
 window.fetch=(input,options)=>{
  const url=new URL(typeof input==='string'?input:input.url,location.href);
  if(url.pathname.startsWith('/api/')){
   if(url.pathname==='/api/live-start'||url.pathname.startsWith('/api/live-start/'))return Promise.reject(new Error('Supervisor controls are unavailable on TV'));
   const method=(options?.method||(typeof input==='string'?'GET':input.method)||'GET').toUpperCase();
   if(method!=='GET')return Promise.reject(new Error('TV display is read-only'));
   return original(location.origin+url.pathname+url.search,{...options,method:'GET'});
  }
  return original(input,options);
 };
 document.addEventListener('DOMContentLoaded',()=>{
  const style=document.createElement('style');
  style.textContent='#priority-settings-open,#priority-settings-dialog,#initial-check-open,#placement-confirm,.incoming-review,#outgoing-list button,#excel-record-list button,#release-confirm,#review-form,#review-note-form,#review-save,#placement-save,#release-save,#check-save,#live-start-open,#live-start-dialog,.reservation-record button{display:none!important}';document.head.append(style);
  const phase=document.getElementById('parking-phase');if(phase)phase.textContent=document.documentElement.lang==='th'?'จอ TV · ดูข้อมูลเท่านั้น':'TV · read-only';
  document.documentElement.dataset.tvDisplay='true';
 });
})();
