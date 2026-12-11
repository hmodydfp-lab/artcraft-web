import io, os, tempfile
from PIL import Image
from pillow_heif import register_heif_opener
from worker import run_job, validate_output
import base64

register_heif_opener(thumbnails=False,depth_images=False)
with tempfile.TemporaryDirectory() as tmp:
    # High-entropy lossless PNG exceeds the old 6 MiB gate.
    path=os.path.join(tmp,"large.png")
    Image.frombytes("RGB",(2048,2048),os.urandom(2048*2048*3)).save(path)
    assert os.path.getsize(path)>6*1024*1024
    result=run_job({"call":{"name":"photocraft_invert","args":{}},"filename":"large.png","input_path":path})
    data=base64.b64decode(result["data"],validate=True)
    validate_output(result["name"],data)
    with Image.open(path) as source, Image.open(io.BytesIO(data)) as output:
        assert output.size==source.size
        assert output.getpixel((0,0))[:3]==tuple(255-x for x in source.getpixel((0,0))[:3])
    print("LARGE PNG PASS",os.path.getsize(path),len(data),flush=True)
    path=os.path.join(tmp,"iphone.heic")
    Image.new("RGB",(256,192),(30,60,120)).save(path,format="HEIF",quality=95)
    for op,args in [("photocraft_invert",{}),("lightcraft_exposure",{"stops":1})]:
        result=run_job({"call":{"name":op,"args":args},"filename":"iphone.heic","input_path":path})
        data=base64.b64decode(result["data"],validate=True)
        validate_output(result["name"],data)
        with Image.open(io.BytesIO(data)) as output:
            assert output.size==(256,192)
        print("HEIC PASS",op,len(data),flush=True)
print("LARGE ATTACHMENT TESTS PASS",flush=True)
