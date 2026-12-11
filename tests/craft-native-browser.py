import asyncio, base64, subprocess, tempfile, sys, wave, struct, json, shutil
from pathlib import Path
from zipfile import ZipFile
from PIL import Image
from reportlab.pdfgen import canvas
from pptx import Presentation
from playwright.async_api import async_playwright

root=Path(sys.argv[1]).resolve()
fixtures=Path(tempfile.mkdtemp(prefix='craft-fixtures-'))
out=Path(sys.argv[2]).resolve()
out.mkdir(parents=True,exist_ok=True)
Image.new('RGB',(64,48),(20,40,100)).save(fixtures/'input.png')
c=canvas.Canvas(str(fixtures/'input.pdf')); c.drawString(80,800,'Craft PDF fixture'); c.showPage(); c.save()
r=Presentation(); r.slides.add_slide(r.slide_layouts[0]).shapes.title.text='Craft slides'; r.save(fixtures/'input.pptx')
(fixtures/'input.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg" width="150" height="100"><rect width="150" height="100" fill="blue"/></svg>')
(fixtures/'input.csv').write_text('Item,Count\nPhoto,2\nVideo,3\n')
(fixtures/'input.txt').write_text('Craft native document fixture.')
subprocess.run(['ffmpeg','-loglevel','error','-y','-f','lavfi','-i','sine=frequency=440:duration=1',str(fixtures/'input.wav')],check=True)
subprocess.run(['ffmpeg','-loglevel','error','-y','-f','lavfi','-i','color=c=blue:s=160x90:d=1','-i',str(fixtures/'input.wav'),'-c:v','libx264','-c:a','aac','-shortest',str(fixtures/'input.mp4')],check=True)
for app,source,dest in [('effectcraft','crates/engine/src/tests/fixtures/tracked-0.22.ecproj','input.ecproj'),('figcraft','examples/glass-and-vectors.figcraft','input.figcraft'),('cadcraft','examples/apartment.dxf','input.dxf')]:
    subprocess.run(['git','clone','--depth=1','--filter=blob:none','--sparse','https://github.com/storytold/'+app+'.git',str(fixtures/app)],check=True)
    subprocess.run(['git','-C',str(fixtures/app),'sparse-checkout','set','--no-cone',source],check=True)
    shutil.copyfile(fixtures/app/source,fixtures/dest)
ns='http://ns.adobe.com/AdobeInDesign/idml/1.0/packaging'
with ZipFile(fixtures/'input.idml','w') as z:
    z.writestr('mimetype','application/vnd.adobe.indesign-idml-package')
    z.writestr('designmap.xml',f'<Document xmlns:idPkg="{ns}" Self="d" DOMVersion="20.0"><Layer Self="l" Name="Layer 1"/><idPkg:Spread src="Spreads/Spread_s.xml"/></Document>')
    z.writestr('Spreads/Spread_s.xml',f'<idPkg:Spread xmlns:idPkg="{ns}"><Spread Self="s" PageCount="1" ItemTransform="1 0 0 1 0 0"><Page Self="p" GeometricBounds="0 0 200 300" ItemTransform="1 0 0 1 0 0"/></Spread></idPkg:Spread>')
cases={'photocraft_invert':'png','lightcraft_exposure':'png','filmcraft_audio':'mp4','effectcraft_frame':'ecproj','vectorcraft_pdf':'svg','figcraft_pdf':'figcraft','designcraft_pdf':'idml','soundcraft_normalize':'wav','cadcraft_pdf':'dxf','deckcraft_pdf':'pptx','pdfcraft_rotate':'pdf','wordcraft_pdf':'txt','gridcraft_pdf':'csv'}
def validate(op,path):
    if path.suffix=='.png':
        with Image.open(path) as im:
            im.load()
            assert im.width>0 and im.height>0
            if op=='photocraft_invert': assert im.getpixel((0,0))[:3]==(235,215,155)
            if op=='lightcraft_exposure': assert im.getpixel((0,0))[:3]!=(20,40,100)
    elif path.suffix=='.wav':
        with wave.open(str(path)) as w:
            assert w.getnframes()>0 and w.getframerate()>0
            assert any(w.readframes(w.getnframes()))
    elif path.suffix=='.pdf':
        info=subprocess.check_output(['pdfinfo',str(path)],text=True)
        assert any(line.startswith('Pages:') and int(line.split(':')[1])>0 for line in info.splitlines())
        if op=='pdfcraft_rotate': assert any(line.startswith('Page rot:') and int(line.split(':')[1])==90 for line in info.splitlines())
        if op in ('wordcraft_pdf','gridcraft_pdf'):
            txt=subprocess.check_output(['pdftotext',str(path),'-'],text=True)
            assert ('Craft native document fixture' if op=='wordcraft_pdf' else 'Photo') in txt
    else: raise AssertionError('Unexpected output')
async def main():
    results={}
    async with async_playwright() as pw:
        browser=await pw.chromium.launch(args=['--no-sandbox','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-timer-throttling'])
        for op,ext in cases.items():
            page=await browser.new_page(service_workers='block')
            logs=[]
            page.on('pageerror',lambda err: logs.append(str(err)[:300]))
            try:
                await page.goto('http://127.0.0.1:3020/artcraft-web/craft-ai/',wait_until='domcontentloaded')
                result=await asyncio.wait_for(page.evaluate("""async ({op,name,contents}) => {
                  const {runNative}=await import('./native-runner.mjs');
                  const file=new File([Uint8Array.from(atob(contents),c=>c.charCodeAt(0))],name,{type:name.endsWith('.png')?'image/png':''});
                  const out=await runNative({name:op,args:op==='lightcraft_exposure'?{stops:1}:{}},file,async file=>{
                    const input=await file.arrayBuffer();
                    return new Promise((resolve,reject)=>{
                      const worker=new Worker('./photo-worker.js',{type:'module'});
                      worker.onerror=()=>{worker.terminate();reject(Error('Photo worker failed'))};
                      worker.onmessage=({data})=>{worker.terminate();data.ok?resolve(new Blob([data.buffer],{type:'image/png'})):reject(Error('Photo worker rejected input'))};
                      worker.postMessage({operation:'invert',input},[input]);
                    });
                  });
                  const bytes=new Uint8Array(await out.blob.arrayBuffer());let binary='';
                  for(let i=0;i<bytes.length;i+=16384)binary+=String.fromCharCode(...bytes.subarray(i,i+16384));
                  return {name:out.name,data:btoa(binary)};
                }""",{'op':op,'name':'input.'+ext,'contents':base64.b64encode((fixtures/('input.'+ext)).read_bytes()).decode()}),135)
                dest=out/result['name'];dest.write_bytes(base64.b64decode(result['data']))
                validate(op,dest)
                results[op]={'status':'PASS','bytes':dest.stat().st_size}
            except Exception as e: results[op]={'status':'FAIL','error':repr(e)[:700],'browser_errors':logs[-5:]}
            finally: await page.close()
            print(op,results[op],flush=True)
        page=await browser.new_page(service_workers='block')
        try:
            await page.goto('http://127.0.0.1:3020/artcraft-web/craft-ai/',wait_until='domcontentloaded')
            result=await asyncio.wait_for(page.evaluate("""async () => {
              const {runNative}=await import('./native-runner.mjs');
              const out=await runNative({name:'wordcraft_pdf',args:{text:'القهوة السعودية\\nSaudi Coffee native test'}},null,()=>{throw Error('wrong_engine')});
              const bytes=new Uint8Array(await out.blob.arrayBuffer());let binary='';
              for(let i=0;i<bytes.length;i+=16384)binary+=String.fromCharCode(...bytes.subarray(i,i+16384));
              return btoa(binary);
            }"""),135)
            dest=out/'wordcraft-new-arabic.pdf';dest.write_bytes(base64.b64decode(result))
            info=subprocess.check_output(['pdfinfo',str(dest)],text=True)
            assert any(line.startswith('Pages:') and int(line.split(':')[1])>0 for line in info.splitlines())
            extracted=subprocess.check_output(['pdftotext',str(dest),'-'],text=True)
            assert 'Saudi Coffee native test' in extracted
            results['wordcraft_new_text']={'status':'PASS','bytes':dest.stat().st_size}
        except Exception as e: results['wordcraft_new_text']={'status':'FAIL','error':repr(e)[:700]}
        finally: await page.close()
        print('wordcraft_new_text',results['wordcraft_new_text'],flush=True)
        await browser.close()
    (out/'results.json').write_text(json.dumps(results,indent=2))
    assert len(results)==14 and all(r['status']=='PASS' for r in results.values()), 'Native engine test failed'
server=subprocess.Popen([sys.executable,'-m','http.server','3020','--bind','127.0.0.1','--directory',str(root)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
try:
    import time, urllib.request
    for i in range(30):
        try:
            urllib.request.urlopen('http://127.0.0.1:3020/',timeout=1).close();break
        except Exception: time.sleep(.2)
    asyncio.run(main())
finally:
    server.terminate();server.wait()
