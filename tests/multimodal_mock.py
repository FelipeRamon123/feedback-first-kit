"""Browser audio/rewrite path with a controlled assist service, NOT real model inference."""
import os,sys,subprocess,tempfile,time,urllib.request,json,sqlite3
from pathlib import Path
from playwright.sync_api import sync_playwright
BASE='http://127.0.0.1:18293'
def test():
 with tempfile.TemporaryDirectory() as t:
  db=Path(t)/'db.sqlite'
  p=subprocess.Popen([sys.executable,'backend/server.py'],env={**os.environ,'FEEDBACK_DB':str(db),'FEEDBACK_PORT':'18293','FEEDBACK_REPORT_AI':'0','FEEDBACK_LOCAL_ASR':'0'},stdout=subprocess.DEVNULL)
  try:
   for _ in range(50):
    try:urllib.request.urlopen(BASE+'/api/report-assist',timeout=.5).close();break
    except OSError:time.sleep(.15)
   with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH') or None,headless=True,args=['--no-sandbox','--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream'])
    ctx=b.new_context(viewport={'width':393,'height':852},permissions=['microphone'])
    pg=ctx.new_page();pg.set_default_timeout(12000);jobs={};received=[]
    def assist(route):
     req=route.request;path=req.url.removeprefix(BASE)
     def fulfill(status,obj):route.fulfill(status=status,content_type='application/json',body=json.dumps(obj))
     if path=='/api/report-assist':
      return fulfill(200,{'visualSelection':True,'attachments':True,'transcribe':True,'rewrite':True,'resumable':True})
     if path in ('/api/report-assist/jobs','/api/report-assist/jobs/rewrite') and req.method=='POST':
      job=req.headers['x-report-job'];raw=req.post_data_buffer or b''
      if path.endswith('rewrite'):
       obj=json.loads(raw);assert obj['componentId']=='dashboard.deliveries' and obj['reportId'];received.append(('rewrite',obj['text']));jobs[job]=('O gráfico precisa de uma legenda clara.',True)
      else:
       assert req.headers['content-type'].startswith('audio/') and len(raw)>16;received.append(('audio',len(raw)));jobs[job]=('Ah, esse gráfico devia ter uma legenda.',False)
      return fulfill(202,{'ok':True})
     if req.method=='GET':
      job=path.rsplit('/',1)[-1];txt,changed=jobs[job]
      if not changed and len([item for item in received if item[0]=='audio'])==1:
       return fulfill(200,{'state':'failed','code':'quota'})
      return fulfill(200,{'state':'ready','text':txt,'changed':changed})
     return fulfill(200,{'ok':True})
    pg.route('**/api/report-assist**',assist);pg.goto(BASE);pg.locator('#dashboard h3').first.scroll_into_view_if_needed();r=pg.locator('#dashboard h3').first.bounding_box();pg.get_by_role('button',name='Feedback',exact=True).click();pg.mouse.click(r['x']+r['width']/2,r['y']+r['height']/2)
    pg.get_by_role('button',name='Record audio').click();pg.locator('report-composer [data-stop]').wait_for(state='visible');pg.wait_for_timeout(1100)
    pg.locator('report-composer [data-stop]').click()
    pg.get_by_text('Transcription has reached its limit. Try again later or type your feedback.').wait_for()
    pg.locator('report-composer [data-retry]').click()
    pg.wait_for_function("""()=>document.querySelector('report-composer').shadowRoot.querySelector('textarea').value.includes('esse gráfico')""")
    pg.get_by_role('button',name='Improve with AI').click()
    pg.wait_for_function("""()=>document.querySelector('report-composer').shadowRoot.querySelector('textarea').value==='O gráfico precisa de uma legenda clara.'""")
    assert pg.locator('report-composer [data-original]').inner_text()=='Ah, esse gráfico devia ter uma legenda.'
    pg.locator('report-composer button[type=submit]').click();pg.locator('report-composer dialog').wait_for(state='hidden')
    assert [item[0] for item in received]==['audio','audio','rewrite'],received
    print('PASS controlled assist fixture: actual MediaRecorder bytes, transcript, rewrite, review, submission',received)
    b.close()
   with sqlite3.connect(db) as c:assert c.execute('select body from reports').fetchone()[0]=='O gráfico precisa de uma legenda clara.'
  finally:p.terminate();p.wait()
if __name__=='__main__':test()
