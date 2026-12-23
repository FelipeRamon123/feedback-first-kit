"""Interoperability check against a standalone fixture with only the widget entry script added."""
from pathlib import Path
from http.server import ThreadingHTTPServer
from urllib.parse import urlsplit,unquote
import os,sys,tempfile,sqlite3,mimetypes,threading,shutil
from playwright.sync_api import sync_playwright
from PIL import Image
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT/'backend'))
import server
from report_ai import OpenRouterReports
from report_voice_jobs import VoiceJobs
def test():
 source=ROOT/'tests/fixtures/host-app'
 with tempfile.TemporaryDirectory() as temp:
  root=Path(temp);app=root/'app';shutil.copytree(source,app,ignore=shutil.ignore_patterns('.git'))
  index=app/'index.html';original=index.read_text()
  snippet='<script src="/src/feedback-widget.js" data-feedback-init data-feedback-namespace="host-app-test" defer></script>'
  index.write_text(original.replace('</body>',snippet+'</body>'))
  server.DB=root/'feedback.sqlite';server.TARGETS={};server.VISUAL=True;server.init()
  port=18291;ai=OpenRouterReports({'FEEDBACK_REPORT_AI':'0','FEEDBACK_LOCAL_ASR':'0'});jobs=VoiceJobs(server.connect,ai)
  Base=server.make_handler(port,ai,jobs)
  class Handler(Base):
   def do_GET(self):
    path=urlsplit(self.path).path
    if path.startswith('/src/') or path.startswith('/api/'):return super().do_GET()
    f=(app/unquote(path).lstrip('/')).resolve()
    if not f.is_relative_to(app.resolve()):return self.send_error(403)
    if f.is_dir():f=f/'index.html'
    if not f.is_file():return self.send_error(404)
    data=f.read_bytes();self.send_response(200);self.send_header('Content-Type',mimetypes.guess_type(f)[0] or 'application/octet-stream');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
  http=ThreadingHTTPServer(('127.0.0.1',port),Handler);thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
  try:
   img=root/'sample.png';Image.new('RGB',(180,120),'#f1dbc8').save(img)
   with sync_playwright() as p:
    opts={'headless':True,'args':['--no-sandbox']}
    if os.getenv('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
    b=p.chromium.launch(**opts);pg=b.new_page(viewport={'width':393,'height':852});pg.set_default_timeout(8000);errors=[];pg.on('pageerror',lambda e:errors.append(str(e)))
    pg.goto('http://127.0.0.1:18291/');launcher=pg.get_by_role('button',name='Feedback',exact=True);launcher.wait_for()
    pg.get_by_role('button',name='Mark ready').click();assert pg.locator('#statusDisplay').inner_text()=='Ready'
    pg.locator('#taskInput').fill('Regression task');pg.locator('#taskForm button').click();assert 'Regression task' in pg.locator('#taskList').inner_text()
    for name,txt,with_image in [('#statusDisplay','Improve the status contrast.',True),('.tasks h2','Provide task list filters.',False)]:
     target=pg.locator(name);target.scroll_into_view_if_needed();box=target.bounding_box();x=box['x']+box['width']/2;y=box['y']+box['height']/2
     launcher.click();pg.mouse.move(x,y)
     pg.mouse.click(x,y);dlg=pg.locator('report-composer dialog');dlg.wait_for()
     pg.locator('report-composer textarea').fill(txt)
     if with_image:
      pg.locator('report-composer input[type=file]').set_input_files(str(img));pg.locator('report-composer [data-image-preview]').wait_for()
     pg.locator('report-composer button[type=submit]').click();dlg.wait_for(state='hidden')
    assert pg.locator('#statusDisplay').inner_text()=='Ready' and 'Regression task' in pg.locator('#taskList').inner_text()
    pg.get_by_role('button',name='Mark not ready').click();assert pg.locator('#statusDisplay').inner_text()=='Not ready'
    pg.locator('#taskInput').fill('Second task');pg.locator('#taskForm button').click();assert 'Second task' in pg.locator('#taskList').inner_text()
    assert not errors,errors;b.close()
   with sqlite3.connect(server.DB) as c:
    rows=c.execute('SELECT component_id,body FROM reports ORDER BY created_at').fetchall();assert len(rows)==2 and rows[0][0]!=rows[1][0] and all(r[0].startswith('visual:') for r in rows),rows
    assert {r[1] for r in rows}=={'Improve the status contrast.','Provide task list filters.'},rows
    assert c.execute('SELECT COUNT(*) FROM report_images').fetchone()[0]==1
    assert c.execute('SELECT COUNT(*) FROM report_targets').fetchone()[0]==2
    assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
    print('PASS: independent host fixture, one script, no flags, two targets + image; prior native features intact.',rows)
  finally:http.shutdown();http.server_close()
if __name__=='__main__':test()
