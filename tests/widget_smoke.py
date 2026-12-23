"""Run the new browser widget against its real localhost backend."""
import os,sys,subprocess,tempfile,time,json,sqlite3,base64,hashlib,urllib.request,urllib.error
from pathlib import Path
from PIL import Image
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parent.parent
URL="http://127.0.0.1:18289"
def test():
 with tempfile.TemporaryDirectory() as temp:
  t=Path(temp);db=t/'widget.db';img=t/'image.png';Image.new('RGB',(240,160),'#b3bfa0').save(img)
  env={**os.environ,'FEEDBACK_DB':str(db),'FEEDBACK_PORT':'18289','FEEDBACK_REPORT_AI':'0','FEEDBACK_LOCAL_ASR':'0','FEEDBACK_VISUAL_SELECTION':'1'}
  p=subprocess.Popen([sys.executable,str(ROOT/'backend/server.py')],env=env,stdout=subprocess.DEVNULL)
  try:
   for _ in range(50):
    try:
     with urllib.request.urlopen(URL+'/api/report-assist',timeout=.5):break
    except OSError:time.sleep(.15)
   else:raise RuntimeError("Server not ready")
   with sync_playwright() as pw:
    opts={'headless':True,'args':['--no-sandbox']}
    if os.getenv('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
    b=pw.chromium.launch(**opts);pg=b.new_page(viewport={'width':393,'height':852});pg.set_default_timeout(8000)
    errors=[];pg.on('pageerror',lambda e:errors.append(str(e)))
    pg.goto(URL);launcher=pg.get_by_role('button',name='Feedback',exact=True);launcher.wait_for()
    assert pg.locator('#dashboard [data-feedback-target], #shop [data-feedback-target]').count()==0
    assert pg.locator('#music [data-feedback-target]').count()==2, "Music demo has predefined flags"
    # Host CSS must not leak in to either widget or form.
    pg.route('**/__test/hostile.css',lambda r:r.fulfill(status=200,content_type='text/css',body='button{background:rgb(255,0,0)!important;color:rgb(255,0,0)!important} textarea{display:none!important}'))
    pg.evaluate("""()=>new Promise((resolve,reject)=>{const l=document.createElement('link');l.rel='stylesheet';l.href='/__test/hostile.css';l.onload=resolve;l.onerror=reject;document.head.append(l)})""")
    assert pg.get_by_role('button',name='Online shop').evaluate('(el)=>getComputedStyle(el).backgroundColor')=='rgb(255, 0, 0)'
    assert launcher.evaluate('(el)=>getComputedStyle(el).backgroundColor')!='rgb(255, 0, 0)'
    # Normal navigation before selection remains untouched.
    pg.get_by_role('button',name='Online shop').click();assert pg.locator('#shop').is_visible()
    pg.get_by_role('button',name='Dashboard').click();assert pg.locator('#dashboard').is_visible()
    def point(locator):
     locator.scroll_into_view_if_needed();r=locator.bounding_box()
     return r['x']+r['width']/2,r['y']+r['height']/2
    x,y=point(pg.locator('#dashboard h3').first)
    launcher.click();pg.get_by_text('Tap an element or drag a region. Press Esc to cancel.').wait_for()
    pg.mouse.move(x,y);assert pg.locator('.highlight').is_visible()
    pg.mouse.click(x,y);dlg=pg.locator('report-composer dialog');dlg.wait_for()
    assert not pg.locator('report-composer [data-target-label]').is_visible() # internal IDs are not shown to the user
    text=pg.locator('report-composer textarea');assert text.is_visible()
    text.fill('The chart needs a separate legend.')
    pg.locator('report-composer input[type=file]').set_input_files(str(img));pg.locator('report-composer [data-image-preview]').wait_for(state='visible')
    assert pg.locator('report-composer button[type=submit]').evaluate('(el)=>getComputedStyle(el).backgroundColor')!='rgb(255, 0, 0)'
    pg.screenshot(path=str(ROOT.parent/'widget-selection-form.png'))
    pg.locator('report-composer button[type=submit]').click();dlg.wait_for(state='hidden')
    # Select an unmarked element. Click should not invoke the host action.
    pg.evaluate("""()=>{window.hostClicks=0;let x=document.createElement('button');x.id='ordinary';x.textContent='Original action';x.onclick=()=>window.hostClicks++;document.querySelector('#dashboard').prepend(x)}""")
    pg.get_by_role('button',name='Original action').click();assert pg.evaluate('hostClicks')==1
    x,y=point(pg.get_by_role('button',name='Original action'));launcher.click();pg.mouse.click(x,y);dlg.wait_for();assert pg.evaluate('hostClicks')==1
    text.fill('Feedback on the automatically selected element.')
    pg.reload();dlg.wait_for();assert text.input_value()=='Feedback on the automatically selected element.'
    pg.locator('report-composer button[type=submit]').click();dlg.wait_for(state='hidden')
    # Explicit flag mode is opt-in at host markup and must still work.
    pg.evaluate("""()=>{let button=document.createElement('button');button.type='button';button.setAttribute('data-feedback-target','dashboard.summary');button.textContent='Review summary';document.body.append(button);let normal=document.createElement('button');normal.setAttribute('data-target','dashboard.summary');normal.textContent='Regular button';normal.onclick=()=>{window.normalClicked=true};document.body.append(normal)}""")
    pg.get_by_role('button',name='Regular button').click();assert pg.evaluate('normalClicked');assert not dlg.is_visible()
    pg.get_by_role('button',name='Review summary').click();dlg.wait_for();text.fill('The summary needs a unit.');pg.locator('report-composer [data-cancel]').click();dlg.wait_for(state='hidden')
    launcher.click();pg.keyboard.press('Escape');assert launcher.get_attribute('aria-pressed')=='false'
    # Pressing a flagged button without selection registers a normal known target.
    pg.get_by_role('button',name='Review summary').click();dlg.wait_for();text.fill('The summary needs a unit.');pg.locator('report-composer button[type=submit]').click();dlg.wait_for(state='hidden')
    assert not errors,errors
    # Touch-style selection on mobile.
    mobile=b.new_context(viewport={'width':393,'height':852},is_mobile=True,has_touch=True,device_scale_factor=1)
    m=mobile.new_page();m.goto(URL);m.locator('#dashboard h3').nth(1).scroll_into_view_if_needed();r=m.locator('#dashboard h3').nth(1).bounding_box();m.get_by_role('button',name='Feedback',exact=True).tap();m.touchscreen.tap(r['x']+r['width']/2,r['y']+r['height']/2);m.locator('report-composer dialog').wait_for();m.locator('report-composer [data-cancel]').tap();m.locator('report-composer dialog').wait_for(state='hidden');mobile.close()
    b.close()
   with sqlite3.connect(db) as c:
    rows=c.execute('SELECT component_id,body FROM reports ORDER BY created_at').fetchall();assert len(rows)==3,rows
    assert rows[0][0]=='dashboard.deliveries' and rows[1][0].startswith('visual:') and rows[2][0]=='dashboard.summary',rows
    assert c.execute('SELECT COUNT(*) FROM report_targets').fetchone()[0]==2
    assert c.execute('SELECT COUNT(*) FROM report_images').fetchone()[0]==1
    assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
    print('PASS: semantic anchor, unmarked target, attachment, restored draft, explicit flags, cancel, touch, host CSS isolation; SQLite', rows)
   # Malformed metadata, injection-like selectors and wrong IDs are rejected.
   def post(obj):
    req=urllib.request.Request(URL+'/api/feedback',data=json.dumps(obj).encode(),headers={'Content-Type':'application/json','Origin':URL})
    try:return urllib.request.urlopen(req).status
    except urllib.error.HTTPError as e:return e.code
   view='catalog';path='body:nth-of-type(1) > main:nth-of-type(1) > div:nth-of-type(2)';id='visual:'+hashlib.sha256((view+'\n'+path).encode()).hexdigest()[:32]
   sel={'viewId':view,'selector':path,'anchor':None};record={'reportId':'a'*32,'componentId':id,'text':'Idempotent selection test.','selection':sel}
   assert post(record)==201 and post(record)==200
   assert post({**record,'reportId':'b'*32,'componentId':'visual:fake'})==400
   assert post({**record,'reportId':'c'*32,'selection':{**sel,'selector':'<script>'}})==400
   print('PASS: backend ID validation and idempotency')
  finally:p.terminate();p.wait(timeout=5)
if __name__=='__main__':test()
