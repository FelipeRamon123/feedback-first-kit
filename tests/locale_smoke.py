"""Exercise UI locale resolution, accessible labels, failure/retry and content independence."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
URL='http://127.0.0.1:18301'

def main():
    with tempfile.TemporaryDirectory() as tmp:
        db=Path(tmp)/'locale.sqlite'
        p=subprocess.Popen([sys.executable,str(ROOT/'backend/server.py')],
            env={**os.environ,'FEEDBACK_PORT':'18301','FEEDBACK_DB':str(db),
                 'FEEDBACK_LOCAL_ASR':'0','FEEDBACK_REPORT_AI':'0'},stdout=subprocess.DEVNULL)
        try:
            for _ in range(60):
                try:
                    with urlopen(URL+'/api/report-assist',timeout=.5):break
                except OSError:time.sleep(.1)
            else:raise RuntimeError('Server not ready')
            with sync_playwright() as pw:
                opts={'headless':True,'args':['--no-sandbox','--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream']}
                if os.getenv('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
                browser=pw.chromium.launch(**opts)
                expected=[]
                for lang,override,locale in [('pt-BR','auto','pt-BR'),('pt-BR','en','en'),
                    ('en','pt-BR','pt-BR'),('fr','auto','en')]:
                    ctx=browser.new_context(viewport={'width':393,'height':852},permissions=['microphone'])
                    pg=ctx.new_page();pg.set_default_timeout(12000);jobs={};audio_calls=[]
                    attr='' if override=='auto' else f' data-feedback-locale="{override}"'
                    html=f'<!doctype html><html lang="{lang}"><body><main><h1>Host page</h1><button data-feedback-target="dashboard.deliveries">Host flag</button></main><script src="/src/feedback-widget.js" data-feedback-init data-feedback-namespace="locale-test"{attr} defer></script></body></html>'
                    pg.route('**/locale-host',lambda r:r.fulfill(status=200,content_type='text/html',body=html))
                    def assist(r):
                        path=r.request.url.removeprefix(URL)
                        def respond(code,obj):r.fulfill(status=code,content_type='application/json',body=json.dumps(obj))
                        if path=='/api/report-assist':
                            return respond(200,{'visualSelection':True,'attachments':True,'transcribe':True,'rewrite':True,'resumable':True})
                        if r.request.method=='POST':
                            job=r.request.headers.get('x-report-job')
                            if path.endswith('/rewrite'):
                                jobs[job]={'state':'ready','text':'Clarify the chart legend.','changed':True}
                            elif path.endswith('/jobs'):
                                raw=r.request.post_data_buffer;assert raw and len(raw)>16
                                audio_calls.append(len(raw))
                                jobs[job]={'state':'failed','code':'quota'} if len(audio_calls)==1 else {'state':'ready','text':'The chart needs a clearer legend.'}
                            return respond(202,{'ok':True})
                        return respond(200,jobs[path.rsplit('/',1)[-1]])
                    pg.route('**/api/report-assist**',assist)
                    pg.goto(URL+'/locale-host')
                    launcher=pg.get_by_role('button',name='Feedback',exact=True);launcher.wait_for()
                    launcher.click()
                    pt=locale=='pt-BR'
                    pg.get_by_role('button',name='Cancelar seleção' if pt else 'Cancel selection').wait_for()
                    pg.get_by_text('Toque em um elemento ou arraste uma área.' if pt else 'Tap an element or drag a region.',exact=False).wait_for()
                    pg.keyboard.press('Escape')
                    pg.get_by_role('button',name='Host flag').click()
                    dlg=pg.locator('report-composer dialog');dlg.wait_for()
                    assert dlg.get_attribute('lang')==locale
                    pg.get_by_role('heading',name='Enviar feedback' if pt else 'Send feedback').wait_for()
                    pg.get_by_role('button',name='Anexar imagem' if pt else 'Attach image').wait_for()
                    pg.get_by_role('button',name='Melhorar com IA' if pt else 'Improve with AI').wait_for()
                    pg.get_by_role('button',name='Gravar áudio' if pt else 'Record audio').wait_for()
                    field=pg.locator('report-composer textarea')
                    if lang=='pt-BR' and override=='auto':
                        pg.get_by_role('button',name='Gravar áudio').click()
                        pg.get_by_role('button',name='Parar e transcrever').wait_for()
                        pg.wait_for_timeout(1100)
                        pg.get_by_role('button',name='Parar e transcrever').click()
                        pg.get_by_text('A transcrição atingiu seu limite. Tente novamente mais tarde ou digite seu feedback.').wait_for()
                        pg.get_by_role('button',name='Transcrever novamente').click()
                        pg.wait_for_function("()=>document.querySelector('report-composer').shadowRoot.querySelector('textarea').value==='The chart needs a clearer legend.'")
                        pg.get_by_role('button',name='Melhorar com IA').click()
                        pg.get_by_role('heading',name='Comparar textos').wait_for()
                        assert field.input_value()=='Clarify the chart legend.'
                        pg.get_by_role('button',name='Restaurar original').click()
                        assert field.input_value()=='The chart needs a clearer legend.'
                        assert len(audio_calls)==2
                        value=field.input_value()
                    else:
                        value='O gráfico precisa de uma legenda.' if not pt else 'English feedback in a Portuguese interface.'
                        field.fill(value)
                    pg.get_by_role('button',name='Enviar feedback' if pt else 'Send feedback').click()
                    dlg.wait_for(state='hidden');expected.append(value)
                    ctx.close()
                # The standalone composer and HTTP client also expose locale configuration.
                ctx=browser.new_context();pg=ctx.new_page()
                pg.goto(URL+'/flags')
                pg.evaluate("window.configureFeedbackClient({locale:'pt-BR',namespace:'locale-direct'})")
                pg.get_by_role('button',name='Feedback on the chart').click()
                pg.get_by_role('heading',name='Enviar feedback').wait_for()
                text='A direct integration report.'
                pg.locator('report-composer textarea').fill(text);pg.get_by_role('button',name='Enviar feedback').click()
                pg.locator('report-composer dialog').wait_for(state='hidden')
                expected.append(text)
                ctx.close();browser.close()
            with sqlite3.connect(db) as con:
                values=[r[0] for r in con.execute('SELECT body FROM reports')]
                assert sorted(values)==sorted(expected),(values,expected)
            print('PASS: auto/explicit locale, unsupported fallback, accessible PT/EN, quota/retry, rewrite, direct component, preserved report language')
        finally:p.terminate();p.wait(timeout=10)

if __name__=='__main__':main()
