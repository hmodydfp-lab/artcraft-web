#!/usr/bin/env python3
"""Run all 13 original native operations through the deployed worker, without Gemini or mocks."""
import base64, io, json, math, shutil, struct, subprocess, sys, tempfile, time, urllib.request, wave
from pathlib import Path
from zipfile import ZipFile

sys.path.insert(0, "/app")
from worker import run_job, validate_output, MAX_INPUT
from PIL import Image
from pypdf import PdfWriter, PdfReader

def fetch_fixture(repo, path, dest):
    url = "https://raw.githubusercontent.com/storytold/" + repo + "/HEAD/" + path
    req = urllib.request.Request(url, headers={"User-Agent":"Craft-native-test"})
    with urllib.request.urlopen(req, timeout=90) as r:
        data = r.read(MAX_INPUT + 1)
    if not 0 < len(data) <= MAX_INPUT:
        raise RuntimeError("fixture size invalid: " + repo)
    dest.write_bytes(data)

def main():
    with tempfile.TemporaryDirectory(prefix="craft-native-test-") as tmp:
        root = Path(tmp)
        deps = root / "deps"
        ffmpeg = shutil.which("ffmpeg")
        packages = ["python-pptx==1.0.2"]
        if not ffmpeg:
            packages.append("imageio-ffmpeg==0.6.0")
        print("Preparing small test fixtures", flush=True)
        subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
                        "--quiet", "--no-cache-dir", "--target", str(deps), *packages], check=True)
        sys.path.insert(0, str(deps))
        from pptx import Presentation
        if not ffmpeg:
            import imageio_ffmpeg
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        Image.new("RGB",(64,48),(20,40,100)).save(root/"input.png")
        pdf=PdfWriter()
        pdf.add_blank_page(width=300,height=400)
        pdf.write(root/"input.pdf")
        r=Presentation()
        r.slides.add_slide(r.slide_layouts[0]).shapes.title.text="Craft slides"
        r.save(root/"input.pptx")
        (root/"input.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="150" height="100"><rect width="150" height="100" fill="blue"/></svg>')
        (root/"input.csv").write_text("Item,Count\nPhoto,2\nVideo,3\n")
        with wave.open(str(root/"input.wav"),"wb") as w:
            w.setparams((1,2,44100,0,"NONE","not compressed"))
            w.writeframes(b"".join(struct.pack("<h",round(8000*math.sin(2*math.pi*440*i/44100))) for i in range(44100)))
        subprocess.run([ffmpeg,"-loglevel","error","-y","-f","lavfi","-i","color=c=blue:s=160x90:d=1","-i",str(root/"input.wav"),"-c:v","libx264","-c:a","aac","-shortest",str(root/"input.mp4")],check=True)
        ns="http://ns.adobe.com/AdobeInDesign/idml/1.0/packaging"
        with ZipFile(root/"input.idml","w") as z:
            z.writestr("mimetype","application/vnd.adobe.indesign-idml-package")
            z.writestr("designmap.xml",f'<Document xmlns:idPkg="{ns}" Self="d" DOMVersion="20.0"><Layer Self="l" Name="Layer 1"/><idPkg:Spread src="Spreads/Spread_s.xml"/></Document>')
            z.writestr("Spreads/Spread_s.xml",f'<idPkg:Spread xmlns:idPkg="{ns}"><Spread Self="s" PageCount="1" ItemTransform="1 0 0 1 0 0"><Page Self="p" GeometricBounds="0 0 200 300" ItemTransform="1 0 0 1 0 0"/></Spread></idPkg:Spread>')
        fixtures = {
            "ecproj": ("effectcraft","crates/engine/src/tests/fixtures/tracked-0.22.ecproj"),
            "figcraft": ("figcraft","examples/glass-and-vectors.figcraft"),
            "dxf": ("cadcraft","examples/apartment.dxf"),
        }
        fixture_errors = {}
        for ext,(repo,path) in fixtures.items():
            try: fetch_fixture(repo,path,root/("input."+ext))
            except Exception as e: fixture_errors[ext]=str(e)
        cases = {
            "photocraft_invert":"png","lightcraft_exposure":"png",
            "filmcraft_audio":"mp4","effectcraft_frame":"ecproj",
            "vectorcraft_pdf":"svg","figcraft_pdf":"figcraft","designcraft_pdf":"idml",
            "soundcraft_normalize":"wav","cadcraft_pdf":"dxf","deckcraft_pdf":"pptx",
            "pdfcraft_rotate":"pdf","wordcraft_pdf":None,"gridcraft_pdf":"csv",
        }
        results={}
        for op,ext in cases.items():
            started=time.monotonic()
            try:
                if ext in fixture_errors:
                    raise RuntimeError("fixture_unavailable: "+fixture_errors[ext])
                args={"stops":1} if op=="lightcraft_exposure" else {"text":"القهوة السعودية\nSaudi Coffee native test"} if op=="wordcraft_pdf" else {}
                payload={"call":{"name":op,"args":args}}
                if ext:
                    f=root/("input."+ext)
                    payload.update(filename=f.name,contents=base64.b64encode(f.read_bytes()).decode())
                result=run_job(payload)
                data=base64.b64decode(result["data"],validate=True)
                name=result["name"]
                validate_output(name,data)
                if name.endswith(".png"):
                    with Image.open(io.BytesIO(data)) as im:
                        im.load()
                        if op=="photocraft_invert":
                            assert im.getpixel((0,0))[:3]==(235,215,155),"wrong inverted pixel"
                        if op=="lightcraft_exposure":
                            assert im.getpixel((0,0))[:3]!=(20,40,100),"exposure unchanged"
                elif name.endswith(".wav"):
                    with wave.open(io.BytesIO(data)) as audio:
                        assert audio.getnframes()>0 and any(audio.readframes(audio.getnframes())),"empty audio"
                elif name.endswith(".pdf"):
                    pages=PdfReader(io.BytesIO(data)).pages
                    assert len(pages)>0,"empty PDF"
                    if op=="pdfcraft_rotate":
                        assert pages[0].rotation % 360 == 90,"page not rotated"
                    if op in ("wordcraft_pdf","gridcraft_pdf"):
                        text=" ".join(p.extract_text() or "" for p in pages)
                        expected="Saudi Coffee native test" if op=="wordcraft_pdf" else "Photo"
                        assert expected in " ".join(text.split()),"expected text not found in PDF"
                results[op]={"status":"PASS","bytes":len(data),"seconds":round(time.monotonic()-started,2)}
            except Exception as e:
                results[op]={"status":"FAIL","error":str(e)[:240],"seconds":round(time.monotonic()-started,2)}
            print(op,json.dumps(results[op],ensure_ascii=False),flush=True)
        passed=sum(r["status"]=="PASS" for r in results.values())
        print(f"CRAFT SERVER TEST: {passed}/{len(cases)} PASS",flush=True)
        if passed!=len(cases): sys.exit(1)

if __name__=="__main__":
    main()
