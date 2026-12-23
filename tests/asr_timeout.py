"""Exercise timeout classification, retry availability and log privacy in ASR."""
import io
import json
import logging
import sqlite3
import sys
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path
from subprocess import TimeoutExpired
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from report_asr import server as sidecar
import report_ai
from report_voice_jobs import VoiceJobs

def main():
    raw=b'OggS\x00OpusHead'+b'\x00'*20
    orig=sidecar.transcribe
    stream=io.StringIO()
    handler=logging.StreamHandler(stream)
    sidecar.LOG.addHandler(handler)
    sidecar.LOG.setLevel(logging.INFO)
    http=ThreadingHTTPServer(('127.0.0.1',0),sidecar.Handler)
    threading.Thread(target=http.serve_forever,daemon=True).start()
    base='http://127.0.0.1:'+str(http.server_port)
    def send():
        try:
            with urlopen(Request(base+'/transcribe',raw,headers={'Content-Type':'audio/ogg'}),timeout=3) as response:
                return response.status,json.load(response)
        except HTTPError as exc:
            with exc:
                return exc.code,json.load(exc)
    def fail(*args):
        raise TimeoutExpired('whisper-cli',sidecar.INFERENCE_TIMEOUT)
    try:
        sidecar.transcribe=fail
        assert send()==(504,{'ok':False})
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/'jobs.db'
            def connect(): 
                c=sqlite3.connect(db);c.row_factory=sqlite3.Row;return c
            report_ai.LOCAL_ASR=base+'/transcribe'
            ai=report_ai.OpenRouterReports(environ={'FEEDBACK_LOCAL_ASR':'1'})
            jobs=VoiceJobs(connect,ai)
            key='a'*32
            with connect() as c:
                c.execute('INSERT INTO voice_jobs VALUES (?,?,?,?,?,?,?)',
                          (key,'b'*32,'working',None,None,int(time.time())+900,'transcribe'))
            assert jobs.slot.acquire(blocking=False)
            jobs.work(key,'audio/ogg',raw)
            with connect() as c:
                row=c.execute('SELECT status,code FROM voice_jobs WHERE id=?',(key,)).fetchone()
                assert tuple(row)==('failed','timeout'),tuple(row)
            assert jobs.slot.acquire(blocking=False)
            jobs.slot.release()
        sidecar.transcribe=lambda *args: 'PRIVATE_SYNTHETIC_TRANSCRIPT'
        assert send()==(200,{'ok':True,'text':'PRIVATE_SYNTHETIC_TRANSCRIPT'})
        assert 'status=504' in stream.getvalue() and 'status=200' in stream.getvalue()
        assert 'PRIVATE_SYNTHETIC_TRANSCRIPT' not in stream.getvalue()
        job=sidecar.Job()
        try:
            job.run([sys.executable,'-c','import time;time.sleep(5)'],timeout=.1)
            raise AssertionError('expected timeout')
        except TimeoutExpired:
            assert job.process is None
        print('PASS: timeout 504, job code, slot release, subsequent retry, log privacy and subprocess kill')
    finally:
        sidecar.transcribe=orig
        http.shutdown();http.server_close()
        sidecar.LOG.removeHandler(handler)

if __name__=='__main__':
    main()
