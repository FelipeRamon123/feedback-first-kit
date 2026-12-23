"""Local mock-provider tests for the real bounded rewrite subprocess and job API."""
import json,os,sqlite3,sys,tempfile,time,threading,urllib.error,urllib.request
from collections import deque
from contextlib import closing
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT/'backend'))
import server
from report_ai import OpenRouterReports, PROMPT, DEFAULT_MODELS, OUTPUT_TOKENS, REPORT_MAX, PREFERRED_MODEL, RETRY_PROMPT, RewriteTimeout, RewriteCancelled, QuotaReached, UpstreamRejected, units
from report_voice_jobs import VoiceJobs

def run():
    # No credential or traffic goes to a real provider. The subprocess connects only
    # to this explicit loopback test seam and receives a synthetic key via stdin.
    os.environ['NO_PROXY']='127.0.0.1,localhost'
    env={'FEEDBACK_REPORT_AI':'1','FEEDBACK_OPENROUTER_KEY':'test-only-synthetic-value','FEEDBACK_LOCAL_ASR':'0'}
    plans=deque(); requests=[]; lock=threading.Lock()
    class Mock(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):
            payload=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            with lock:
                requests.append(payload)
                plan=plans.popleft()
            delay,kind,value=plan
            if delay:time.sleep(delay)
            if kind in ('quota','route_quota','account_quota','unavailable','auth','route_json_quota','account_json_quota'):
                code={'quota':429,'route_quota':429,'account_quota':429,'unavailable':503,'auth':401,'route_json_quota':200,'account_json_quota':200}[kind]
                source={'route_quota':'upstream_provider_shared_pool','account_quota':'openrouter_free_tier_per_minute','route_json_quota':'upstream_provider_shared_pool','account_json_quota':'openrouter_free_tier_per_minute'}.get(kind)
                payload={'error':{'code':429 if kind.endswith('json_quota') else code,'metadata':{'limit_source':source} if source else {}}}
                raw=json.dumps(payload).encode()
                self.send_response(code);self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw);return
            raw=json.dumps({'choices':[{'message':{'content':value},'finish_reason':'length' if kind=='length' else 'stop'}]},ensure_ascii=False).encode()
            try:
                self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.end_headers()
                if kind=='drip':
                    for ch in raw:
                        self.wfile.write(bytes([ch]));self.wfile.flush();time.sleep(.04)
                else:self.wfile.write(raw)
            except (BrokenPipeError,ConnectionResetError):pass
    upstream=ThreadingHTTPServer(('127.0.0.1',0),Mock)
    threading.Thread(target=upstream.serve_forever,daemon=True).start()
    url='http://127.0.0.1:'+str(upstream.server_port)+'/mock'
    others=tuple(model for model in DEFAULT_MODELS.split(',') if model!=PREFERRED_MODEL)
    ai=OpenRouterReports({**env,'FEEDBACK_REWRITE_MODELS':','.join(others)},rewrite_timeout=1.35,rewrite_url=url)
    preferred=OpenRouterReports(env,rewrite_timeout=1.35,rewrite_url=url)
    def plan(delay,kind,value='Uma sugestão objetiva para o relato.'):
        with lock:plans.append((delay,kind,value))
    def count():
        with lock:return len(requests)
    def expect(exc,fn,limit=1.85):
        start=time.monotonic()
        try:fn()
        except exc:pass
        else:raise AssertionError('Expected '+exc.__name__)
        elapsed=time.monotonic()-start
        assert elapsed<limit,(exc,elapsed)
        return elapsed
    try:
        # Preserve full 3,600 UTF-16 units; original prompt and generation budget.
        text='x'*REPORT_MAX;value='y'*REPORT_MAX
        plan(0,'ok',value);assert ai.organize(text,'context')==value
        p=requests[-1]
        assert p['model']==others[0] and p['models']==list(others)
        assert p['provider']=={'sort':{'by':'latency','partition':'none'},'max_price':{'prompt':0,'completion':0,'request':0}}
        assert p['max_tokens']==OUTPUT_TOKENS==12000 and p['reasoning']=={'effort':'low','exclude':True}
        assert p['messages'][0]['content']==PROMPT
        assert units(json.loads(p['messages'][1]['content'])['REPORT'])==3600
        before=count();plan(0,'length','incomplete');plan(0,'ok')
        assert ai.organize('Relato de um problema').startswith('Uma sugestão') and count()==before+2
        before=count();plan(0,'quota')
        expect(QuotaReached,lambda:ai.organize('Relato de um problema'));assert count()==before+1
        before=count();plan(0,'drip')
        print('slow-drip timeout seconds',round(expect(RewriteTimeout,lambda:ai.organize('Relato de um problema')),3))
        assert count()==before+1
        # Both attempts share the original deadline, not 30 seconds each.
        before=count();plan(.52,'length','incomplete');plan(0,'drip')
        print('retry-total deadline seconds',round(expect(RewriteTimeout,lambda:ai.organize('Relato de um problema')),3))
        assert count()==before+2
        # Cancellation kills and reaps the local transport, not the upstream service.
        event=threading.Event();before=count();plan(0,'drip');timer=threading.Timer(.3,event.set);timer.start()
        print('cancellation seconds',round(expect(RewriteCancelled,lambda:ai.organize('Relato de um problema',cancelled=event),.85),3));timer.join()
        assert count()==before+1

        # Preferred route: one explicit NVIDIA ID, no fallback fields or reasoning.
        before=count();plan(0,'ok',value);assert preferred.organize(text,'context')==value
        p=requests[-1];assert count()==before+1 and p['model']==PREFERRED_MODEL and 'models' not in p
        assert p['reasoning']=={'enabled':False,'exclude':True}
        assert p['provider']=={'max_price':{'prompt':0,'completion':0,'request':0}}
        assert p['max_tokens']==12000 and p['messages'][0]['content']==PROMPT
        assert 'Correct spelling, accents, grammar, punctuation' in PROMPT
        assert 'When a word is ambiguous, retain the original expression' in PROMPT
        assert 'already clear, correct, and concise' in PROMPT
        assert 'never translate it' in PROMPT
        assert 'testão no card' in PROMPT and 'textão no card' in PROMPT
        assert 'The chart explanation is concentrated' in PROMPT
        assert units(json.loads(p['messages'][1]['content'])['REPORT'])==3600
        def check_fallback(first_kind,first_value=''):
            before=count();plan(0,first_kind,first_value);plan(0,'ok')
            assert preferred.organize('Relato original para revisar.').startswith('Uma sugestão')
            assert count()==before+2
            first,second=requests[-2:]
            assert first['model']==PREFERRED_MODEL and 'models' not in first
            assert second['models']==list(others) and PREFERRED_MODEL not in second['models']
            assert second['reasoning']=={'effort':'low','exclude':True} and second['provider']['max_price']==p['provider']['max_price']
            assert second['provider']['sort']=={'by':'latency','partition':'none'}
            return second
        assert check_fallback('route_quota')['messages'][0]['content']==PROMPT
        check_fallback('route_json_quota')
        check_fallback('unavailable')
        check_fallback('ok','   ')
        assert check_fallback('length','partial')['messages'][0]['content']==PROMPT+RETRY_PROMPT
        before=count();plan(0,'length','partial');plan(0,'length','partial again')
        assert preferred.organize('Relato original para revisar.') is None and count()==before+2
        for kind,exc in [('quota',QuotaReached),('account_quota',QuotaReached),('account_json_quota',QuotaReached),('auth',UpstreamRejected)]:
            before=count();plan(0,kind);expect(exc,lambda:preferred.organize('Relato original para revisar.'));assert count()==before+1
        # Local quota and paid/unknown IDs never make HTTP requests.
        prior_used=preferred._used;preferred._used=40;before=count()
        expect(QuotaReached,lambda:preferred.organize('Relato original para revisar.'))
        assert count()==before;preferred._used=prior_used
        bad=OpenRouterReports({**env,'FEEDBACK_REWRITE_MODELS':'nvidia/nemotron-3.5-lightning'},rewrite_url=url)
        assert not bad.rewrite;expect(UpstreamRejected,lambda:bad.organize('Relato original para revisar.'));assert count()==before
        solo=OpenRouterReports({**env,'FEEDBACK_REWRITE_MODELS':PREFERRED_MODEL},rewrite_url=url,rewrite_timeout=1.35)
        plan(0,'route_quota');before=count();expect(QuotaReached,lambda:solo.organize('Relato original para revisar.'));assert count()==before+1
        # Timeout on primary is capped by text size; fallback uses the remaining global deadline.
        # This one exercises the real minimum-six-second first-route budget rather than a mock clock.
        primary_timeout=OpenRouterReports(env,rewrite_timeout=8.5,rewrite_url=url)
        before=count();plan(0,'drip','x'*1000);plan(0,'ok');start=time.monotonic()
        assert primary_timeout.organize('Relato breve.').startswith('Uma sugestão')
        elapsed=time.monotonic()-start
        assert 6<=elapsed<8.5 and count()==before+2,elapsed
        print('preferred per-attempt timeout and fallback total seconds',round(elapsed,3))
        before=count();plan(0,'drip');event=threading.Event();timer=threading.Timer(.3,event.set);timer.start()
        expect(RewriteCancelled,lambda:preferred.organize('Relato original para revisar.',cancelled=event),.85);timer.join()
        assert count()==before+1
        print('PASS preferred payload, fallback excluding NVIDIA, provider-vs-account/local quota, invalid, truncation, deadline and cancellation')

        with tempfile.TemporaryDirectory() as tmp:
            server.DB=Path(tmp)/'feedback.db';server.init()
            jobs=VoiceJobs(server.connect,ai)
            # The actual backend routes, SQLite and asynchronous worker run unchanged.
            port=18297;http=ThreadingHTTPServer(('127.0.0.1',port),server.make_handler(port,ai,jobs))
            threading.Thread(target=http.serve_forever,daemon=True).start()
            origin=f'http://127.0.0.1:{port}'
            path='/api/report-assist/jobs'
            owner='a'*32
            report='b'*32
            payload={'componentId':'dashboard.deliveries','reportId':report,'text':'Relato original com informações para revisão.'}
            def req(method,suffix,job=None,data=None):
                headers={'Origin':origin,'X-Report-Resume':owner}
                if job:headers['X-Report-Job']=job
                if data is not None:headers['Content-Type']='application/json'
                q=urllib.request.Request(origin+path+suffix,data=json.dumps(data).encode() if data is not None else (b'' if method=='POST' else None),headers=headers,method=method)
                try:
                    with urllib.request.urlopen(q,timeout=3) as r:return r.status,json.load(r)
                except urllib.error.HTTPError as e:
                    with e:return e.code,json.load(e)
            def state(job):
                return req('GET','/'+job)[1]
            def await_state(job,name,limit=3):
                end=time.monotonic()+limit
                while time.monotonic()<end:
                    st=state(job)
                    if st.get('state')==name:return st
                    time.sleep(.035)
                raise AssertionError(st)
            def await_release():
                end=time.monotonic()+1.5
                while time.monotonic()<end:
                    with closing(server.connect()) as c:
                        row=c.execute('SELECT used FROM rewrite_guard WHERE id=?',(report,)).fetchone()
                    if row is None and jobs.rewrite_slot.acquire(False):
                        jobs.rewrite_slot.release();return
                    time.sleep(.035)
                raise AssertionError('slot or guard still held')
            try:
                # Timeout leaves original draft available and removes rewrite claim.
                plan(0,'drip');j='1'*32;assert req('POST','/rewrite',j,payload)[0]==202
                st=await_state(j,'failed');assert st['code']=='timeout',st
                await_release()
                with closing(server.connect()) as c:assert c.execute('SELECT count(*) FROM reports').fetchone()[0]==0
                # Cancel an actual in-flight subprocess, then retry the same report.
                plan(0,'drip');j='2'*32;before=count();assert req('POST','/rewrite',j,payload)[0]==202
                end=time.monotonic()+1
                while count()==before and time.monotonic()<end:time.sleep(.02)
                assert count()==before+1
                assert req('POST','/'+j+'/cancel')[0]==200
                assert await_state(j,'cancelled')['code']=='cancelled';await_release()
                plan(0,'ok');j2='3'*32;assert req('POST','/rewrite',j2,payload)[0]==202
                st=await_state(j2,'ready');assert st['text'].startswith('Uma sugestão') and st['changed'] is True
                assert req('POST','/'+j2+'/cancel')[0]==200 and state(j2)['state']=='ready'
                assert state(j)['state']=='cancelled'
                end=time.monotonic()+1.5
                while time.monotonic()<end:
                    if jobs.rewrite_slot.acquire(False):jobs.rewrite_slot.release();break
                    time.sleep(.035)
                j3='4'*32;assert req('POST','/rewrite',j3,payload)[0]==202
                assert await_state(j3,'failed')['code']=='rewrite_used'
                print('PASS actual rewrite job API: deadline, cancellation, slot release, retry guard, late result protection')
            finally:http.shutdown();http.server_close()
    finally:upstream.shutdown();upstream.server_close()
    print('PASS free routing, 3,600 units and unchanged generation budget, safe retry, quota, wall-clock deadline and cancellation')

if __name__=='__main__':run()
