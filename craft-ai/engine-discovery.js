// Browser-side discovery only. Never execute model-supplied arbitrary commands.
export const APPS=Object.freeze({
 photocraft:'../photocraft/',filmcraft:'../filmcraft/',vectorcraft:'../vectorcraft/',
 lightcraft:'../lightcraft/',effectcraft:'../effectcraft/',designcraft:'../designcraft/',
 figcraft:'../figcraft/',soundcraft:'../soundcraft/',deckcraft:'../deckcraft/',
 cadcraft:'../cadcraft/',pdfcraft:'../../artcraft-office/pdfcraft/',
 wordcraft:'../../artcraft-office/wordcraft/',gridcraft:'../../artcraft-office/gridcraft/'
});
export async function probeApp(id,container,timeout=45000){
 if(!Object.hasOwn(APPS,id))throw Error('Unknown app');
 const url=new URL(APPS[id],location.href);if(url.origin!==location.origin)throw Error('Origin mismatch');
 url.searchParams.set('control','');
 const frame=document.createElement('iframe');frame.title=id;frame.src=url.href;
 frame.style.cssText='width:100%;height:360px;border:1px solid #aaa;border-radius:12px';
 container.append(frame);
 const deadline=Date.now()+timeout;
 try{
  while(Date.now()<deadline){
   let api;try{api=frame.contentWindow[id]}catch{throw Error('App origin inaccessible')}
   if(api&&typeof api.commands==='function'){
    const remaining=Math.max(1,deadline-Date.now());let timer;
    try{
     const commands=await Promise.race([Promise.resolve().then(()=>api.commands()),new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error('Catalog timeout')),remaining)})]);
     if(commands==null)throw Error('Empty catalog');
     return {id,status:'catalog_available',commands};
    }finally{clearTimeout(timer)}
   }
   await new Promise(r=>setTimeout(r,500));
  }
  return {id,status:'catalog_not_available'};
 }finally{frame.remove()}
}
