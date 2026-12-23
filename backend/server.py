"""Local single-user reference server. Do not expose it to a public network."""
import json, os, re, sqlite3, shutil
from datetime import datetime, timezone
from pathlib import Path
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from report_ai import OpenRouterReports, OPTIONS, REWRITE, TRANSCRIBE, CANCEL, PROGRESS, units, REPORT_MAX
from report_voice_jobs import VoiceJobs, PATH as JOBS
from targets import load_targets, resolve, valid_token
from service_config import Config, BoundedServer
from host_adapter import trusted_target, trusted_context, list_reports
from report_image import normalize_image, ImageInvalid, ImageBusy, MAX_ENCODED, MAX_TOTAL
ROOT=Path(__file__).resolve().parent.parent
DB=Path(os.environ.get("FEEDBACK_DB",str(ROOT/"var"/"feedback.sqlite3")))
TARGETS={
 "dashboard.deliveries":("dashboard","weekly-deliveries","Weekly deliveries chart"),
 "dashboard.summary":("dashboard","summary","Summary metrics"),
 "shop.product-image":("shop","shoe-photo","Product image"),
 "shop.product-description":("shop","shoe-description","Product description"),
 "music.track-1":("recommendations","track-1","Music recommendation: Evening Tide"),
 "music.track-2":("recommendations","track-2","Music recommendation: Silent Shore"),
}
TARGETS=load_targets(TARGETS)
VISUAL=os.environ.get("FEEDBACK_VISUAL_SELECTION","1")=="1"
REVISION=os.environ.get("FEEDBACK_REVISION","demo-v1")
if not valid_token(REVISION): raise ValueError("Invalid revision")
KEY=re.compile(r"[a-f0-9]{32}")
def connect():
 c=sqlite3.connect(DB,timeout=5); c.row_factory=sqlite3.Row; c.execute("PRAGMA foreign_keys=ON"); return c
def init():
 DB.parent.mkdir(parents=True,exist_ok=True)
 with closing(connect()) as c,c:
  c.executescript("""
     CREATE TABLE IF NOT EXISTS reports(id TEXT PRIMARY KEY, component_id TEXT NOT NULL, instance_id TEXT NOT NULL, view_id TEXT NOT NULL, revision TEXT NOT NULL, body TEXT NOT NULL, created_at TEXT NOT NULL);
     CREATE TABLE IF NOT EXISTS report_images(id TEXT PRIMARY KEY REFERENCES reports(id), image BLOB NOT NULL);
     CREATE TABLE IF NOT EXISTS report_targets(id TEXT PRIMARY KEY REFERENCES reports(id), selection_view TEXT NOT NULL, selector TEXT NOT NULL, anchor TEXT);
     CREATE TABLE IF NOT EXISTS report_regions(id TEXT PRIMARY KEY REFERENCES report_targets(id), region TEXT NOT NULL);
     CREATE TABLE IF NOT EXISTS rewrite_guard(id TEXT PRIMARY KEY, used INTEGER NOT NULL);
     CREATE TABLE IF NOT EXISTS report_host_context(id TEXT PRIMARY KEY REFERENCES reports(id), metadata TEXT NOT NULL);
  """)
def context(obj):
 try: return resolve(obj,TARGETS,VISUAL,REVISION)[-1]
 except ValueError: return ""
def claim(rid):
 with closing(connect()) as c,c:
  try: c.execute("INSERT INTO rewrite_guard VALUES (?,0)",(rid,))
  except sqlite3.IntegrityError: return "rewrite_used"
def finish(rid,ok):
 with closing(connect()) as c,c:
  if ok: c.execute("UPDATE rewrite_guard SET used=1 WHERE id=?",(rid,))
  else: c.execute("DELETE FROM rewrite_guard WHERE id=? AND used=0",(rid,))
 return True
def make_handler(port,ai,jobs,config=None):
 config=config or Config(port)
 paths={"/":("examples/widget.html","text/html"),"/flags":("examples/index.html","text/html"),"/examples/widget-demo.js":("examples/widget-demo.js","text/javascript"),"/src/feedback-widget.js":("src/feedback-widget.js","text/javascript"),"/src/feedback-i18n.js":("src/feedback-i18n.js","text/javascript"),"/src/feedback-widget.css":("src/feedback-widget.css","text/css"),"/src/report-composer-shadow.css":("src/report-composer-shadow.css","text/css"),"/examples/app.js":("examples/app.js","text/javascript"),"/examples/style.css":("examples/style.css","text/css"),"/src/report-composer.js":("src/report-composer.js","text/javascript"),"/src/report-composer.css":("src/report-composer.css","text/css"),"/src/feedback-client.js":("src/feedback-client.js","text/javascript")}
 browser=os.environ.get("FEEDBACK_BROWSER_ASR")=="1"
 browser_assets={}
 if browser:
  paths["/browser-asr"]=paths["/"]
  paths["/browser-asr-fallback"]=paths["/"]
  paths["/src/browser-transcriber.mjs"]=("src/browser-transcriber.mjs","text/javascript")
  paths["/src/browser-asr-worker.mjs"]=("src/browser-asr-worker.mjs","text/javascript")
  for file,typ in (("transformers.min.js","text/javascript"),("ort-wasm-simd-threaded.jsep.mjs","text/javascript"),("ort-wasm-simd-threaded.jsep.wasm","application/wasm")):
   browser_assets["/src/browser-asr/"+file]=(ROOT/"src/browser-asr"/file,typ)
  for file in ("config.json","tokenizer.json","tokenizer_config.json","preprocessor_config.json","generation_config.json","onnx/encoder_model_quantized.onnx","onnx/decoder_model_merged_quantized.onnx"):
   rel="src/browser-asr/models/Xenova/whisper-small/"+file
   browser_assets["/"+rel]=(ROOT/rel,"application/json" if file.endswith(".json") else "application/octet-stream")
 csp="default-src 'self'; img-src 'self' blob: data:; media-src 'self' blob:; style-src 'self'; script-src 'self'; frame-ancestors 'none'; base-uri 'none'"
 if browser: csp=csp.replace("script-src 'self'","script-src 'self' 'wasm-unsafe-eval'; worker-src 'self' blob:")
 if config.service:
  paths={k:v for k,v in paths.items() if k.startswith("/src/")}
 class Handler(BaseHTTPRequestHandler):
  def log_message(self,*args): pass
  def send(self,status,data=b"",typ="text/plain",modern=False,extra=()):
   self.send_response(status);self.send_header("Content-Type",typ);self.send_header("Content-Length",str(len(data)));self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff");self.send_header("Referrer-Policy","no-referrer");self.send_header("Content-Security-Policy",csp);self.send_header("Connection","close")
   if browser: self.send_header("Cross-Origin-Opener-Policy","same-origin");self.send_header("Cross-Origin-Embedder-Policy","require-corp")
   for k,v in extra: self.send_header(k,v)
   self.end_headers()
   if data: self.wfile.write(data)
  def js(self,status,msg): self.send(status,json.dumps(msg,ensure_ascii=False).encode(),"application/json; charset=utf-8")
  def do_GET(self):
   if self.path=="/health" and config.service:
    try:
     with closing(connect()) as c: c.execute("SELECT 1 FROM reports LIMIT 1").fetchone()
     return self.js(200,{"ok":True})
    except sqlite3.Error: return self.js(503,{"code":"storage"})
   if not config.permits(self): return self.js(403,{"code":"forbidden"})
   if config.host_adapter and (self.path=="/internal/host-reports" or self.path.startswith("/internal/host-reports/")):
    suffix=self.path.removeprefix("/internal/host-reports").strip("/")
    try:
     with closing(connect()) as c:
      if not suffix: return self.js(200,list_reports(c))
      if suffix.startswith("after/") and KEY.fullmatch(suffix[6:]): return self.js(200,list_reports(c,suffix[6:]))
      if suffix.startswith("image/") and KEY.fullmatch(suffix[6:]):
       row=c.execute("SELECT i.image FROM report_images i JOIN report_host_context h ON h.id=i.id WHERE i.id=?",(suffix[6:],)).fetchone()
       if row: return self.send(200,row[0],"image/webp")
    except sqlite3.Error: return self.js(503,{"code":"storage"})
    return self.js(404,{"code":"missing"})
   if self.path==OPTIONS: return self.js(200,{**ai.flags(),"attachments":True,"resumable":True,"visualSelection":VISUAL})
   if config.host_adapter and self.path.startswith(PROGRESS) and KEY.fullmatch(self.path.removeprefix(PROGRESS)): return ai.progress(self,self.path.removeprefix(PROGRESS))
   if self.path.startswith(JOBS+"/"): return jobs.status(self,self.path.removeprefix(JOBS+"/"))
   if self.path in browser_assets:
    path,typ=browser_assets[self.path]
    if not path.is_file(): return self.js(404,{"code":"browser_assets_missing"})
    self.send_response(200);self.send_header("Content-Type",typ);self.send_header("Content-Length",str(path.stat().st_size))
    self.send_header("Cache-Control","public, max-age=86400");self.send_header("X-Content-Type-Options","nosniff")
    self.send_header("Cross-Origin-Resource-Policy","same-origin");self.send_header("Cross-Origin-Embedder-Policy","require-corp");self.send_header("Cross-Origin-Opener-Policy","same-origin");self.send_header("Content-Security-Policy",csp);self.end_headers()
    try:
     with path.open("rb") as f: shutil.copyfileobj(f,self.wfile,1024*1024)
    except (BrokenPipeError,ConnectionResetError): pass
    return
   if self.path not in paths: return self.js(404,{"code":"missing"})
   path,typ=paths[self.path]; return self.send(200,(ROOT/path).read_bytes(),typ+"; charset=utf-8")
  def do_POST(self):
   if not config.permits(self,write=True): return self.js(403,{"code":"forbidden"})
   if config.host_adapter and self.path==TRANSCRIBE and ai.transcribe: return ai.handle(self,None,None,None)
   if config.host_adapter and self.path==OPTIONS+"/rewrite-host" and ai.rewrite:
    self.path=REWRITE;return ai.handle(self,trusted_context,claim,finish)
   if config.host_adapter and self.path.startswith(CANCEL) and KEY.fullmatch(self.path.removeprefix(CANCEL)) and self.headers.get("Content-Length","0")=="0": return ai.cancel(self,self.path.removeprefix(CANCEL))
   if self.path==JOBS and ai.transcribe: return jobs.schedule(self)
   if self.path==JOBS+"/rewrite" and ai.rewrite: return jobs.schedule(self,lambda h:ai.handle(h,context,claim,finish))
   if self.path==JOBS+"/rewrite-host" and config.host_adapter and ai.rewrite: return jobs.schedule(self,lambda h:ai.handle(h,trusted_context,claim,finish))
   if self.path.startswith(JOBS+"/") and self.path.endswith("/cancel"): return jobs.cancel(self,self.path[len(JOBS)+1:-7])
   host=self.path=="/api/feedback/host" and config.host_adapter
   if self.path!="/api/feedback" and not host: return self.js(404,{"code":"missing"})
   if self.headers.get_content_type()!="application/json": return self.js(415,{"code":"format"})
   try:
    n=int(self.headers.get("Content-Length",""))
    if not 1<=n<=MAX_ENCODED+32768: return self.js(413,{"code":"too_large"})
    obj=json.loads(self.rfile.read(n));rid=obj["reportId"];text=obj["text"].strip()
    if not isinstance(rid,str) or not KEY.fullmatch(rid) or not 8<=units(text)<=REPORT_MAX: raise ValueError()
    if host: target,instance,view,revision,selection,host_meta=trusted_target(obj)
    else:
     target,instance,view,revision,selection,_=resolve(obj,TARGETS,VISUAL,REVISION)
     host_meta=None
    image=normalize_image(obj["image"]) if obj.get("image") else None
    with closing(connect()) as c,c:
     c.execute("BEGIN IMMEDIATE")
     old=c.execute("SELECT component_id,body,instance_id,view_id,revision FROM reports WHERE id=?",(rid,)).fetchone()
     if old:
      oldimg=c.execute("SELECT image FROM report_images WHERE id=?",(rid,)).fetchone()
      oldsel=c.execute("SELECT t.selection_view,t.selector,t.anchor,r.region FROM report_targets t LEFT JOIN report_regions r ON t.id=r.id WHERE t.id=?",(rid,)).fetchone()
      old_meta=c.execute("SELECT metadata FROM report_host_context WHERE id=?",(rid,)).fetchone()
      if tuple(old)!=(target,text,instance,view,revision) or (oldimg[0] if oldimg else None)!=image or (tuple(oldsel) if oldsel else None)!=selection or (old_meta[0] if old_meta else None)!=host_meta: return self.js(409,{"code":"conflict"})
      return self.js(200,{"ok":True,"id":rid})
     if image and c.execute("SELECT COALESCE(SUM(length(image)),0) FROM report_images").fetchone()[0]+len(image)>MAX_TOTAL: return self.js(413,{"code":"storage"})
     c.execute("INSERT INTO reports VALUES (?,?,?,?,?,?,?)",(rid,target,instance,view,revision,text,datetime.now(timezone.utc).isoformat()))
     if selection:
      c.execute("INSERT INTO report_targets VALUES (?,?,?,?)",(rid,*selection[:3]))
      if selection[3] is not None: c.execute("INSERT INTO report_regions VALUES (?,?)",(rid,selection[3]))
     if image: c.execute("INSERT INTO report_images VALUES (?,?)",(rid,image))
     if host_meta is not None: c.execute("INSERT INTO report_host_context VALUES (?,?)",(rid,host_meta))
    return self.js(201,{"ok":True,"id":rid})
   except ImageBusy: return self.js(429,{"code":"busy"})
   except (ImageInvalid,ValueError,KeyError,TypeError,AttributeError,UnicodeError): return self.js(400,{"code":"invalid"})
   except sqlite3.Error: return self.js(503,{"code":"storage"})
 return Handler
if __name__=="__main__":
 port=int(os.environ.get("FEEDBACK_PORT","8000"));config=Config(port)
 os.umask(0o077);init();ai=OpenRouterReports();jobs=VoiceJobs(connect,ai)
 print("Private feedback service" if config.service else f"Local feedback demo: http://127.0.0.1:{port}",flush=True)
 BoundedServer((config.bind,port),make_handler(port,ai,jobs,config)).serve_forever()

