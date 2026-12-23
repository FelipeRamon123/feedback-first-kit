"""Failures in the asynchronous rewrite UI must preserve editable original text."""
import json,os,sqlite3,subprocess,sys,tempfile,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parent.parent
URL='http://127.0.0.1:18298'
def run():
    with tempfile.TemporaryDirectory() as tmp:
        db=Path(tmp)/'feedback.db'
        env={**os.environ,'FEEDBACK_DB':str(db),'FEEDBACK_PORT':'18298','FEEDBACK_LOCAL_ASR':'0','FEEDBACK_REPORT_AI':'0'}
        server=subprocess.Popen([sys.executable,str(ROOT/'backend/server.py')],env=env,stdout=subprocess.DEVNULL)
        try:
            for _ in range(50):
                try:urllib.request.urlopen(URL+'/api/report-assist',timeout=.5).close();break
                except OSError:time.sleep(.15)
            else:raise RuntimeError('Server not ready')
            with sync_playwright() as pw:
                opts={'headless':True,'args':['--no-sandbox']}
                if os.getenv('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
                b=pw.chromium.launch(**opts);pg=b.new_page(viewport={'width':393,'height':852});pg.set_default_timeout(8000)
                jobs={};calls=[]
                def route(r):
                    path=r.request.url.removeprefix(URL)
                    def respond(status,data):r.fulfill(status=status,content_type='application/json',body=json.dumps(data))
                    if path=='/api/report-assist':
                        return respond(200,{'visualSelection':True,'attachments':True,'transcribe':False,'rewrite':True,'resumable':True})
                    if path.endswith('/rewrite'):
                        job=r.request.headers['x-report-job'];payload=json.loads(r.request.post_data)
                        calls.append(payload['text']);jobs[job]=len(calls)
                        return respond(202,{'ok':True,'state':'working'})
                    if r.request.method=='GET':
                        return respond(200,{'state':'failed','code':'cancelled' if jobs.get(path.rsplit('/',1)[-1])==1 else 'timeout'})
                    return respond(200,{'ok':True})
                pg.route('**/api/report-assist**',route);pg.goto(URL)
                heading=pg.locator('#dashboard h3').first;heading.scroll_into_view_if_needed();r=heading.bounding_box()
                pg.get_by_role('button',name='Feedback',exact=True).click();pg.mouse.click(r['x']+r['width']/2,r['y']+r['height']/2)
                field=pg.locator('report-composer textarea');field.wait_for()
                original='The chart needs a legend that identifies the weeks.'
                field.fill(original)
                for n, message in enumerate(['The rewrite was canceled. Your original text was kept.', 'The rewrite timed out']):
                    pg.get_by_role('button',name='Improve with AI').click()
                    pg.get_by_text(message,exact=False).wait_for()
                    assert field.input_value()==original and not field.get_attribute('readonly'),n
                    assert pg.locator('report-composer button[type=submit]').is_enabled()
                assert calls==[original,original],calls
                pg.locator('report-composer button[type=submit]').click();pg.locator('report-composer dialog').wait_for(state='hidden');b.close()
            with sqlite3.connect(db) as c:assert c.execute('SELECT body FROM reports').fetchone()[0]==original
            print('PASS mocked cancellation and timeout UI: original preserved, retry possible, original submitted and persisted')
        finally:server.terminate();server.wait(timeout=5)
if __name__=='__main__':run()
