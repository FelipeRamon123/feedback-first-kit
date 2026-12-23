import base64, io, json, os, sqlite3, subprocess, sys, tempfile, time, unittest
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from PIL import Image
ROOT=Path(__file__).resolve().parent.parent
class TestKit(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.t=tempfile.TemporaryDirectory();cls.db=Path(cls.t.name)/"test.db";cls.base="http://127.0.0.1:18384"
  env={**os.environ,"FEEDBACK_PORT":"18384","FEEDBACK_DB":str(cls.db),"FEEDBACK_REPORT_AI":"0","FEEDBACK_LOCAL_ASR":"0"}
  cls.p=subprocess.Popen([sys.executable,str(ROOT/"backend/server.py")],env=env,stdout=subprocess.DEVNULL)
  for _ in range(30):
   try:
    with urlopen(cls.base+"/api/report-assist",timeout=.3):return
   except OSError:time.sleep(.2)
  raise RuntimeError("Server did not start")
 @classmethod
 def tearDownClass(cls):
  cls.p.terminate();cls.p.wait(timeout=5);cls.t.cleanup()
 def post(self,obj,origin=None):
  data=json.dumps(obj).encode();req=Request(self.base+"/api/feedback",data=data,headers={"Content-Type":"application/json","Origin":origin or self.base})
  try:
   with urlopen(req,timeout=3) as r:return r.status,json.load(r)
  except HTTPError as e:return e.code,json.load(e)
 def test_01_flags_and_files(self):
  with urlopen(self.base+"/api/report-assist") as r:
   f=json.load(r);self.assertFalse(f["rewrite"]);self.assertFalse(f["transcribe"]);self.assertTrue(f["attachments"])
  for path in ("/","/src/report-composer.js","/src/feedback-client.js","/examples/style.css"):
   with urlopen(self.base+path) as r:self.assertEqual(r.status,200)
 def test_02_targets_images_and_idempotency(self):
  image=io.BytesIO();Image.new("RGB",(160,120),"#bba993").save(image,"PNG")
  a={"componentId":"dashboard.deliveries","reportId":"a"*32,"text":"Correct the chart legend.","image":base64.b64encode(image.getvalue()).decode()}
  b={"componentId":"music.track-1","reportId":"b"*32,"text":"Suggest music for relaxation."}
  self.assertEqual(self.post(a)[0],201);self.assertEqual(self.post(b)[0],201);self.assertEqual(self.post(a)[0],200)
  self.assertEqual(self.post({**a,"componentId":"shop.product-image"})[0],409)
  with sqlite3.connect(self.db) as c:
   self.assertEqual(c.execute("select component_id,instance_id from reports order by id").fetchall(),[("dashboard.deliveries","weekly-deliveries"),("music.track-1","track-1")])
   raw=c.execute("select image from report_images").fetchone()[0];self.assertEqual(Image.open(io.BytesIO(raw)).format,"WEBP")
   self.assertEqual(c.execute("pragma integrity_check").fetchone()[0],"ok")
 def test_03_invalid_and_cross_origin(self):
  a={"componentId":"unknown","reportId":"c"*32,"text":"Fictional product feedback."}
  self.assertEqual(self.post(a)[0],400)
  self.assertEqual(self.post({**a,"componentId":"shop.product-image","image":"invalid"})[0],400)
  self.assertEqual(self.post({**a,"componentId":"shop.product-image"},origin="https://example.com")[0],403)
  self.assertEqual(self.post({**a,"componentId":"shop.product-image","text":"x"*3601})[0],400)
if __name__=="__main__":unittest.main(verbosity=2)
