"""Real browser and HTTP checks for rectangle selection; all data are synthetic."""
import hashlib,json,os,sqlite3,subprocess,sys,tempfile,time,urllib.request,urllib.error
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parent.parent
URL="http://127.0.0.1:18292"

def post(obj):
    req=urllib.request.Request(URL+'/api/feedback',data=json.dumps(obj).encode(),headers={'Content-Type':'application/json','Origin':URL})
    try:return urllib.request.urlopen(req).status
    except urllib.error.HTTPError as e:return e.code

def run():
    with tempfile.TemporaryDirectory() as tmp:
        db=Path(tmp)/'old.db'
        old_view='catalog';old_path='body:nth-of-type(1) > main:nth-of-type(1)'
        old_id='visual:'+hashlib.sha256((old_view+'\n'+old_path).encode()).hexdigest()[:32]
        old_report={'reportId':'a'*32,'componentId':old_id,'text':'Previous report preserved.','selection':{'viewId':old_view,'selector':old_path,'anchor':None}}
        # Database from before this change.
        with sqlite3.connect(db) as c:
            c.executescript("""CREATE TABLE reports(id TEXT PRIMARY KEY, component_id TEXT NOT NULL, instance_id TEXT NOT NULL, view_id TEXT NOT NULL, revision TEXT NOT NULL, body TEXT NOT NULL, created_at TEXT NOT NULL);
                CREATE TABLE report_targets(id TEXT PRIMARY KEY REFERENCES reports(id), selection_view TEXT NOT NULL, selector TEXT NOT NULL, anchor TEXT);""")
            c.execute("INSERT INTO reports VALUES(?,?,?,?,?,?,?)",('a'*32,old_id,old_id,old_view,'demo-v1',old_report['text'],'2026-01-01'))
            c.execute("INSERT INTO report_targets VALUES(?,?,?,?)",('a'*32,old_view,old_path,None))
        env={**os.environ,'FEEDBACK_DB':str(db),'FEEDBACK_PORT':'18292','FEEDBACK_REPORT_AI':'0','FEEDBACK_LOCAL_ASR':'0','FEEDBACK_VISUAL_SELECTION':'1'}
        p=subprocess.Popen([sys.executable,str(ROOT/'backend/server.py')],env=env,stdout=subprocess.DEVNULL)
        try:
            for _ in range(50):
                try:
                    with urllib.request.urlopen(URL+'/api/report-assist',timeout=.5):break
                except OSError:time.sleep(.15)
            else:raise RuntimeError('Server not ready')
            assert post(old_report)==200
            with sync_playwright() as pw:
                opts={'headless':True,'args':['--no-sandbox']}
                if os.getenv('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
                b=pw.chromium.launch(**opts);pg=b.new_page(viewport={'width':1024,'height':768});pg.set_default_timeout(7000)
                errors=[];pg.on('pageerror',lambda e:errors.append(str(e)))
                pg.goto(URL);launcher=pg.get_by_role('button',name='Feedback',exact=True);launcher.wait_for()
                dlg=pg.locator('report-composer dialog')
                pg.evaluate("""()=>{window.hostClicks=0;document.querySelector('#dashboard').addEventListener('click',()=>hostClicks++);document.querySelector('#dashboard').addEventListener('pointerdown',()=>hostClicks++)}""")
                def position(locator):
                    locator.scroll_into_view_if_needed();r=locator.bounding_box()
                    return round(r['x']+r['width']/2),round(r['y']+r['height']/2)
                x,y=position(pg.locator('#dashboard h3').first)
                x2,y2=position(pg.locator('#dashboard article').nth(1).locator('p'))
                assert abs(x-x2)>=10 and abs(y-y2)>=10,(x,y,x2,y2)
                launcher.click();pg.mouse.move(x,y);pg.mouse.down();pg.mouse.move(x2,y2,steps=6)
                box=pg.locator('.highlight.region');assert box.is_visible()
                r=box.bounding_box();assert abs(r['width']-abs(x2-x))<=1 and abs(r['height']-abs(y2-y))<=1,r
                assert not dlg.is_visible()
                pg.mouse.up();dlg.wait_for();assert pg.evaluate('hostClicks')==0
                pg.locator('report-composer textarea').fill('Region spanning two dashboard cards.')
                pg.reload();dlg.wait_for();assert pg.locator('report-composer textarea').input_value()=='Region spanning two dashboard cards.'
                draft=pg.evaluate('getFeedbackDraft()');region=draft['context']['selection']['region']
                assert region=={'x':min(x,x2),'y':min(y,y2),'width':abs(x2-x),'height':abs(y2-y),'viewportWidth':1024,'viewportHeight':768,'scrollX':0,'scrollY':0},region
                assert draft['context']['selection']['anchor'] is None
                pg.locator('report-composer button[type=submit]').click();dlg.wait_for(state='hidden')
                # Cancel mid-drag; pointerup cannot open a composer.
                launcher.click();pg.mouse.move(x,y);pg.mouse.down();pg.mouse.move(x2,y2,steps=3);pg.keyboard.press('Escape');pg.mouse.up()
                assert not dlg.is_visible() and launcher.get_attribute('aria-pressed')=='false'
                # Narrow accidental swipe does not submit a tap.
                launcher.click();pg.mouse.move(x,y);pg.mouse.down();pg.mouse.move(x+30,y+2);pg.mouse.up()
                assert not dlg.is_visible() and pg.get_by_role('button',name='Cancel selection').is_visible()
                pg.get_by_role('button',name='Cancel selection').click()
                assert pg.locator('.selection-surface').is_hidden()
                pg.get_by_role('button',name='Online shop').click();assert pg.locator('#shop').is_visible()
                assert not errors,errors
                # An emulated phone with actual CDP touch movement (not synthetic DOM events).
                mobile=b.new_context(viewport={'width':393,'height':852},is_mobile=True,has_touch=True,device_scale_factor=1)
                mp=mobile.new_page();mp.set_default_timeout(7000);mp.goto(URL)
                ml=mp.get_by_role('button',name='Feedback',exact=True);ml.wait_for()
                desc=mp.locator('#dashboard h3').first;desc.scroll_into_view_if_needed();rb=desc.bounding_box();tx=round(rb['x']+10);ty=round(rb['y']+10)
                ex=tx+120;ey=ty+85
                ml.tap();session=mobile.new_cdp_session(mp)
                session.send('Input.dispatchTouchEvent',{'type':'touchStart','touchPoints':[{'x':tx,'y':ty}]})
                for step in range(1,8):
                    session.send('Input.dispatchTouchEvent',{'type':'touchMove','touchPoints':[{'x':tx+(ex-tx)*step/7,'y':ty+(ey-ty)*step/7}]})
                    mp.wait_for_timeout(16)
                assert mp.locator('.highlight.region').is_visible()
                session.send('Input.dispatchTouchEvent',{'type':'touchEnd','touchPoints':[]})
                md=mp.locator('report-composer dialog');md.wait_for()
                mp.locator('report-composer textarea').fill('Region selected with a touch gesture.')
                mobile_region=mp.evaluate("getFeedbackDraft().context.selection.region")
                assert mobile_region['width']>=10 and mobile_region['height']>=10,mobile_region
                mp.wait_for_timeout(700)  # Allow a human-like pause after the emulated drag and text input.
                mp.locator('report-composer button[type=submit]').tap();md.wait_for(state='hidden')
                # Real cancellation leaves selection active but never opens the composer.
                mp.get_by_role('button',name='Feedback',exact=True).tap()
                session.send('Input.dispatchTouchEvent',{'type':'touchStart','touchPoints':[{'x':tx,'y':ty}]})
                for step in range(1,8):
                    session.send('Input.dispatchTouchEvent',{'type':'touchMove','touchPoints':[{'x':tx+(ex-tx)*step/7,'y':ty+(ey-ty)*step/7}]})
                    mp.wait_for_timeout(16)
                session.send('Input.dispatchTouchEvent',{'type':'touchCancel','touchPoints':[]})
                assert mp.locator('.highlight').is_hidden() and md.is_hidden()
                mp.wait_for_timeout(700)
                mp.get_by_role('button',name='Cancel selection').tap();assert mp.locator('.selection-surface').is_hidden()
                mobile.close();b.close()
            with sqlite3.connect(db) as c:
                assert c.execute('SELECT count(*) FROM reports').fetchone()[0]==3
                assert c.execute("SELECT count(*) FROM report_regions").fetchone()[0]==2
                found=[json.loads(row[0]) for row in c.execute('SELECT region FROM report_regions ORDER BY id')]
                assert region in found and mobile_region in found,found
                assert c.execute("SELECT count(*) FROM report_regions WHERE id=?",('a'*32,)).fetchone()[0]==0
                assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
            sel={**old_report['selection'],'region':region}
            new={**old_report,'reportId':'b'*32,'selection':sel}
            assert post(new)==201 and post(new)==200
            assert post({**new,'selection':{**sel,'region':{**region,'x':region['x']+1}}})==409
            bad=[None,[],{**region,'extra':1},{**region,'x':True},{**region,'width':0},{**region,'height':1.5},{**region,'x':region['viewportWidth']},{**region,'viewportWidth':32769},{**region,'scrollY':10000001}]
            for i,r in enumerate(bad):
                assert post({**new,'reportId':f'{i+20:032x}','selection':{**sel,'region':r}})==400,r
            print('PASS: real desktop drag, touch CDP drag, draft recovery, narrow gesture, Escape, touchCancel, mode exit, legacy DB migration, valid geometry persistence, duplicate/conflict and malformed payloads')
        finally:p.terminate();p.wait(timeout=5)

if __name__=='__main__':run()
