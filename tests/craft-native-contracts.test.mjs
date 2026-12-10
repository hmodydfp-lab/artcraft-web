import test from 'node:test';
import assert from 'node:assert/strict';
import { nativeTools, declarations, validCall } from '../craft-ai/native-tools.mjs';
const samples = {
 photocraft_invert:'photo.png', lightcraft_exposure:'photo.png', filmcraft_audio:'clip.mp4',
 effectcraft_frame:'comp.ecproj', vectorcraft_pdf:'guide.svg', figcraft_pdf:'mock.fig',
 designcraft_pdf:'layout.idml', soundcraft_normalize:'track.wav', cadcraft_pdf:'drawing.dxf',
 deckcraft_pdf:'slides.pptx', pdfcraft_rotate:'sample.pdf', wordcraft_pdf:'letter.docx', gridcraft_pdf:'sheet.xlsx'
};
test('all thirteen fixed operation contracts', () => {
 assert.equal(Object.keys(nativeTools).length,13);
 for(const [name,file] of Object.entries(samples)){
  const args=name==='lightcraft_exposure'?{stops:1}:{};
  assert.ok(declarations(file).some(tool=>tool.name===name));
  assert.ok(validCall({name,args},file));
  assert.ok(!validCall({name,args:{...args,command:'risky'}},file));
  assert.ok(!validCall({name,args},'unrelated.html'));
 }
 assert.deepEqual(declarations().map(t=>t.name),['wordcraft_pdf']);
 assert.ok(!validCall({name:'lightcraft_exposure',args:{stops:4}},'photo.png'));
 assert.ok(validCall({name:'wordcraft_pdf',args:{text:'Example'}},undefined));
});
test('Edge routing and owner checks with mocked services',async()=>{
 let handler, selected, providerCalls=0;
 globalThis.Deno={serve:fn=>handler=fn,env:{get:key=>({SUPABASE_URL:'https://mock.test',SUPABASE_ANON_KEY:'test',CRAFT_OWNER_USER_ID:'owner',GEMINI_API_KEY:'test'})[key]}};
 const oldFetch=globalThis.fetch;
 globalThis.fetch=async(url,opt)=>{
  if(url.endsWith('/auth/v1/user'))return Response.json({id:opt.headers.Authorization.slice(7)});
  providerCalls++;
  assert.ok(JSON.parse(opt.body).tools[0].functionDeclarations.some(t=>t.name===selected.name));
  return Response.json({candidates:[{content:{parts:[{functionCall:selected}]}}]});
 };
 try {
  await import('../supabase/functions/craft-chat/index.ts');
  const call=(filename,token='owner')=>handler(new Request('https://mock.test/functions/v1/craft-chat',{method:'POST',headers:{authorization:'Bearer '+token,origin:'https://hmodydfp-lab.github.io'},body:JSON.stringify({messages:[{role:'user',content:'Test file operation'}],filename,nativeTools:1})}));
  assert.equal((await call('photo.png','non-owner')).status,403);
  assert.equal(providerCalls,0);
  for(const [name,file] of Object.entries(samples)){
   selected={name,args:name==='lightcraft_exposure'?{stops:1}:{}};
   assert.deepEqual(await (await call(file)).json(),{toolCall:selected});
  }
  assert.equal(providerCalls,13);
  selected={name:'lightcraft_exposure',args:{stops:100}};
  assert.equal((await call('photo.png')).status,400);
 } finally {globalThis.fetch=oldFetch;delete globalThis.Deno;}
});
