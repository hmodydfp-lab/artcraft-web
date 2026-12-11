import init, { invert_png } from './engines/photocraft/craft_photo_browser.js';
let initialized;
self.onmessage=async ({data})=>{
 try{
  if(data.operation!=='invert'||!(data.input instanceof ArrayBuffer))throw Error('unsupported_operation');
  if(data.input.byteLength>100*1024*1024)throw Error('attachment_too_large');
  initialized??=init();await initialized;
  const output=invert_png(new Uint8Array(data.input));
  if(!(output instanceof Uint8Array)||output.length<8||output.length>64*1024*1024)throw Error('invalid_output');
  const buffer=output.slice().buffer;self.postMessage({ok:true,buffer},[buffer]);
 }catch(e){self.postMessage({ok:false,error:'photo_execution_failed'})}
};
