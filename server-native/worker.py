import base64, json, os, re, signal, subprocess, sys, threading, urllib.request, urllib.error, tempfile, shutil
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO

ORIGIN = "http://craft-web"
SUPABASE = "https://upuiqjsykvlolvghysur.supabase.co/functions/v1/craft-chat"
MAX_INPUT = 100 * 1024 * 1024
MAX_OUTPUT = 64 * 1024 * 1024
MAX_REQUEST = 9 * 1024 * 1024
MAX_PIXELS = 50_000_000
SLOT = threading.BoundedSemaphore(1)
OPS = {
    "photocraft_invert": "PhotoCraft", "designcraft_pdf": "DesignCraft",
    "wordcraft_pdf": "WordCraft", "gridcraft_pdf": "GridCraft",
    "pdfcraft_rotate": "PdfCraft", "lightcraft_exposure": "LightCraft",
    "soundcraft_normalize": "SoundCraft", "cadcraft_pdf": "CADCraft",
    "vectorcraft_pdf": "VectorCraft", "figcraft_pdf": "FigCraft",
    "effectcraft_frame": "EffectCraft", "filmcraft_audio": "FilmCraft",
    "deckcraft_pdf": "DeckCraft",
}
MIMES = {"pdf":"application/pdf", "png":"image/png", "wav":"audio/wav"}

def authorize(auth, key):
    if not re.fullmatch(r"Bearer [A-Za-z0-9_.-]{20,8192}", auth) or not key or len(key)>4096:
        return 401
    req = urllib.request.Request(SUPABASE, data=b'{"nativeAuthorize":1}',
        headers={"Authorization":auth,"apikey":key,"Content-Type":"application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            return 200 if json.load(response).get("nativeAuthorized") is True else 403
    except urllib.error.HTTPError as e:
        return e.code if e.code in (401,403) else 503
    except Exception:
        return 503

def validate_output(name, data):
    import wave
    from PIL import Image
    from pypdf import PdfReader
    if not 0 < len(data) <= MAX_OUTPUT:
        raise ValueError("native_output_invalid")
    if name.endswith(".pdf"):
        reader = PdfReader(BytesIO(data), strict=False)
        if not len(reader.pages): raise ValueError("native_output_invalid")
        for page in reader.pages: page.mediabox
    elif name.endswith(".png"):
        with Image.open(BytesIO(data)) as im:
            if im.format != "PNG" or im.width*im.height > MAX_PIXELS: raise ValueError("native_output_invalid")
            im.verify()
    elif name.endswith(".wav"):
        with wave.open(BytesIO(data)) as audio:
            if audio.getnframes() < 1 or not audio.readframes(1): raise ValueError("native_output_invalid")
    else:
        raise ValueError("native_output_invalid")

def execute(payload):
    with tempfile.TemporaryDirectory(prefix='craft-job-') as work:
        return execute_inner(payload, work)

def execute_inner(payload, work):
    from playwright.sync_api import sync_playwright
    call = payload["call"]
    filename = payload.get("filename")
    contents = payload.get("contents")
    input_path = payload.get("input_path")
    if call.get("name") not in OPS: raise ValueError("unsupported_operation")
    if filename is not None:
        if not isinstance(filename,str) or not re.fullmatch(r"[^/\\\x00-\x1f]{1,255}",filename): raise ValueError("invalid_attachment")
        if input_path is None:
            if not isinstance(contents,str): raise ValueError("invalid_attachment")
            raw = base64.b64decode(contents, validate=True)
            if not 0 < len(raw) <= MAX_INPUT: raise ValueError("attachment_too_large")
            input_path=os.path.join(work,"input")
            with open(input_path,"wb") as f: f.write(raw)
            del raw
        if not 0 < os.path.getsize(input_path) <= MAX_INPUT: raise ValueError("attachment_too_large")
        contents=None
        ext=filename.rsplit(".",1)[-1].lower()
        if call["name"] in ("photocraft_invert","lightcraft_exposure"):
            from PIL import Image, ImageOps
            Image.MAX_IMAGE_PIXELS=MAX_PIXELS
            try:
                if ext in ("heic","heif"):
                    from pillow_heif import register_heif_opener
                    register_heif_opener(thumbnails=False,depth_images=False)
                with Image.open(input_path) as source:
                    if source.width*source.height > MAX_PIXELS: raise ValueError("image_dimensions_too_large")
                    if ext in ("heic","heif") and source.format != "HEIF": raise ValueError("image_decode_failed")
                    if ext not in ("heic","heif","png","jpg","jpeg","webp"): raise ValueError("invalid_attachment")
                    if ext != "png" and (ext in ("heic","heif") or call["name"]=="photocraft_invert"):
                        converted=os.path.join(work,"normalized.png")
                        image=ImageOps.exif_transpose(source)
                        image=image.convert("RGBA" if "A" in image.getbands() else "RGB")
                        image.save(converted,format="PNG",icc_profile=source.info.get("icc_profile"))
                        if os.path.getsize(converted)>MAX_INPUT: raise ValueError("attachment_too_large")
                        input_path=converted
                        filename=filename.rsplit(".",1)[0]+".png"
            except (Image.DecompressionBombError,Image.DecompressionBombWarning):
                raise ValueError("image_dimensions_too_large")
            except ValueError:
                raise
            except Exception:
                raise ValueError("image_decode_failed")
    elif contents is not None or input_path is not None:
        raise ValueError("invalid_attachment")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader",
            "--enable-unsafe-swiftshader","--disable-background-timer-throttling",
            "--unsafely-treat-insecure-origin-as-secure="+ORIGIN])
        try:
            context = browser.new_context(service_workers="block",accept_downloads=False)
            def intercept(route):
                if input_path and route.request.url==ORIGIN+"/craft-native-input":
                    route.fulfill(path=input_path,content_type="application/octet-stream",headers={"Cache-Control":"no-store"})
                elif route.request.url.startswith(ORIGIN+"/"): route.continue_()
                else: route.abort()
            context.route("**/*",intercept)
            context.route_web_socket("**/*",lambda ws: ws.close())
            page = context.new_page()
            page.goto(ORIGIN+"/craft-ai/engine-diagnostics.html",wait_until="domcontentloaded",timeout=20000)
            result = page.evaluate("""async ({call,filename}) => {
                const {runNative}=await import('./native-runner.mjs?v=server-2');
                const file=filename?new File([await (await fetch('/craft-native-input',{cache:'no-store'})).blob()],filename,{type:filename.toLowerCase().endsWith('.png')?'image/png':''}):null;
                const result=await runNative(call,file,async file=>{
                  const input=await file.arrayBuffer();
                  return new Promise((resolve,reject)=>{
                    const worker=new Worker('./photo-worker.js',{type:'module'});
                    const timer=setTimeout(()=>{worker.terminate();reject(Error('native_timeout'))},180000);
                    worker.onerror=()=>{clearTimeout(timer);worker.terminate();reject(Error('photo_execution_failed'))};
                    worker.onmessage=({data})=>{clearTimeout(timer);worker.terminate();data.ok?resolve(new Blob([data.buffer],{type:'image/png'})):reject(Error('photo_execution_failed'))};
                    worker.postMessage({operation:'invert',input},[input]);
                  });
                });
                const bytes=new Uint8Array(await result.blob.arrayBuffer());let binary='';
                for(let i=0;i<bytes.length;i+=16384)binary+=String.fromCharCode(...bytes.subarray(i,i+16384));
                return {name:result.name,app:result.app,data:btoa(binary)};
            }""",{"call":call,"filename":filename})
        finally:
            browser.close()
    name = result["name"]
    if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,100}",name) or result["app"] != OPS[call["name"]]:
        raise ValueError("native_output_invalid")
    validate_output(name, base64.b64decode(result["data"],validate=True))
    return result

def run_job(payload):
    proc=subprocess.Popen([sys.executable,__file__,"--job"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE,start_new_session=True)
    try:
        stdout,stderr=proc.communicate(json.dumps(payload).encode(),timeout=330)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid,signal.SIGKILL)
        proc.communicate()
        raise ValueError("native_timeout")
    if proc.returncode: raise ValueError("native_worker_failed")
    result=json.loads(stdout)
    if "error" in result: raise ValueError(result["error"])
    return result

class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(60)
    def log_message(self, fmt, *args):
        pass
    def respond(self,status,data,content_type="application/json",extra=None):
        if isinstance(data,dict): data=json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type",content_type)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        for k,v in (extra or {}).items(): self.send_header(k,v)
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        self.respond(404,{"error":"not_found"})
    def do_POST(self):
        if self.path!="/craft-native/execute": return self.respond(404,{"error":"not_found"})
        if self.headers.get("Origin")!="https://mazaji.duckdns.org": return self.respond(403,{"error":"origin_denied"})
        try: size=int(self.headers.get("Content-Length","0"))
        except ValueError: size=0
        raw=self.headers.get("Content-Type","").split(";")[0]=="application/octet-stream"
        if raw:
            if size<0 or size>MAX_INPUT or self.headers.get("Content-Length") is None:
                return self.respond(413,{"error":"request_too_large"})
        elif not 0<size<=MAX_REQUEST: return self.respond(413,{"error":"request_too_large"})
        if not SLOT.acquire(blocking=False): return self.respond(429,{"error":"native_worker_busy"})
        try:
            status=authorize(self.headers.get("Authorization",""),self.headers.get("apikey",""))
            if status!=200: return self.respond(status,{"error":"authentication_required" if status==401 else "access_denied" if status==403 else "native_auth_unavailable"})
            with tempfile.TemporaryDirectory(prefix="craft-upload-") as upload:
                try:
                    if raw:
                        meta=self.headers.get("X-Craft-Job","")
                        if not 0<len(meta)<=16000: raise ValueError()
                        payload=json.loads(base64.b64decode(meta,validate=True))
                        if not isinstance(payload,dict) or set(payload)-{"call","filename"}: raise ValueError()
                        if size:
                            if not payload.get("filename"): raise ValueError()
                            target=os.path.join(upload,"original")
                            remaining=size
                            with open(target,"wb") as dest:
                                while remaining:
                                    chunk=self.rfile.read(min(remaining,1024*1024))
                                    if not chunk: raise ValueError()
                                    dest.write(chunk)
                                    remaining-=len(chunk)
                            payload["input_path"]=target
                        elif payload.get("filename") is not None: raise ValueError()
                    else:
                        payload=json.loads(self.rfile.read(size))
                        if not isinstance(payload,dict) or set(payload)-{"call","filename","contents"}: raise ValueError()
                    if not isinstance(payload.get("call"),dict): raise ValueError()
                except Exception: return self.respond(400,{"error":"invalid_request"})
                self.execute_job(payload)
        finally:
            SLOT.release()

    def execute_job(self,payload):
            try:
                result=run_job(payload)
                data=base64.b64decode(result["data"],validate=True)
                self.respond(200,data,MIMES[result["name"].rsplit(".",1)[-1]],{"X-Craft-App":result["app"],"X-Craft-Filename":result["name"]})
            except ValueError as e:
                code=str(e)
                if not re.fullmatch(r"[a-z_]{1,80}",code): code="native_execution_failed"
                self.respond(422,{"error":code})
            except Exception:
                self.respond(502,{"error":"native_worker_failed"})

if __name__=="__main__":
    if "--job" in sys.argv:
        try: print(json.dumps(execute(json.load(sys.stdin))))
        except Exception as e:
            msg=str(e)
            code=next((x for x in ("native_timeout","native_output_invalid","unsupported_operation","native_import_failed","invalid_attachment","attachment_too_large","image_dimensions_too_large","image_decode_failed","photo_execution_failed","native_execution_failed") if x in msg),"native_execution_failed")
            print(json.dumps({"error":code}))
    elif "--self-test" in sys.argv:
        result=run_job({"call":{"name":"wordcraft_pdf","args":{"text":"القهوة السعودية\nSaudi Coffee server smoke test"}}})
        print("NATIVE WORDCRAFT PASS",result["name"],len(base64.b64decode(result["data"])))
    else:
        ThreadingHTTPServer(("0.0.0.0",8765),Handler).serve_forever()
