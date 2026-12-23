"""Single-worker, resumable transcription for a private feedback backend."""
from email.message import Message
from io import BytesIO
import json
import hashlib
import logging
import re
import sqlite3
import time
from contextlib import closing
from threading import BoundedSemaphore, Event, Lock, Thread
from urllib.error import HTTPError

from audio_feedback import MAX_BYTES, MIME_TYPES, is_container
from report_ai import REWRITE, REWRITE_TIMEOUT_SECONDS, QuotaReached, TRANSCRIPT_MAX, units

PATH = '/api/report-assist/jobs'
KEY = re.compile(r'[0-9a-f]{32}')
TTL = 900
LOG = logging.getLogger(__name__)


class VoiceJobs:
    def __init__(self, connect, asr):
        self.connect = connect
        self.asr = asr
        self.slot = BoundedSemaphore(1)
        self.rewrite_slot = BoundedSemaphore(1)
        self.rewrite_lock = Lock()
        self.rewrite_events = {}
        with closing(self._db()) as c, c:
            c.execute("""CREATE TABLE IF NOT EXISTS voice_jobs(
                id TEXT PRIMARY KEY, owner TEXT NOT NULL, status TEXT NOT NULL,
                result TEXT, code TEXT, expires INTEGER NOT NULL, kind TEXT NOT NULL DEFAULT 'transcribe'
            )""")
            if 'kind' not in {row[1] for row in c.execute('PRAGMA table_info(voice_jobs)')}:
                c.execute("ALTER TABLE voice_jobs ADD COLUMN kind TEXT NOT NULL DEFAULT 'transcribe'")
            self.expire(c)
            c.execute("UPDATE voice_jobs SET status='failed',code='interrupted' WHERE status='working'")
        Thread(target=self._sweep, daemon=True).start()

    def _db(self):
        c = self.connect()
        c.execute('PRAGMA secure_delete=ON')
        return c

    @staticmethod
    def expire(c):
        c.execute('DELETE FROM voice_jobs WHERE expires<=?', (int(time.time()),))

    def _sweep(self):
        while True:
            time.sleep(60)
            try:
                with closing(self._db()) as c, c:
                    self.expire(c)
            except sqlite3.Error:
                LOG.warning('voice job expiry unavailable')

    @staticmethod
    def identity(handler):
        raw = handler.headers.get('X-Report-Resume', '')
        return hashlib.sha256(raw.encode()).hexdigest() if KEY.fullmatch(raw) else None

    def row(self, job, owner):
        with closing(self.connect()) as c:
            return c.execute('SELECT status,result,code,kind FROM voice_jobs WHERE id=? AND owner=? AND expires>?',
                             (job, owner, int(time.time()))).fetchone()

    def schedule(self, handler, rewrite=None):
        kind='rewrite' if rewrite is not None else 'transcribe'
        slot=self.rewrite_slot if rewrite is not None else self.slot
        job = handler.headers.get('X-Report-Job', '')
        owner = self.identity(handler)
        if not owner or not KEY.fullmatch(job):
            return handler.js(400, {'code':'invalid'})
        prior=self.row(job,owner)
        if prior:return self.accepted(handler, job) if prior['kind']==kind else handler.js(409,{'code':'invalid'})
        mime = handler.headers.get_content_type()
        if mime not in (('application/json',) if rewrite else MIME_TYPES):
            return handler.js(415, {'code':'format'})
        try:
            length = int(handler.headers.get('Content-Length',''))
        except ValueError:
            return handler.js(400, {'code':'invalid'})
        if not (1 if rewrite else 16) <= length <= (32768 if rewrite else MAX_BYTES):
            return handler.js(413, {'code':'too_large'})
        if not slot.acquire(False):
            return handler.js(429, {'code':'busy'})
        started = False
        try:
            audio = handler.rfile.read(length)
            if len(audio) != length or (not rewrite and not is_container(mime, audio)):
                return handler.js(415, {'code':'format'})
            def insert():
                with closing(self._db()) as c, c:
                    self.expire(c)
                    c.execute("INSERT INTO voice_jobs VALUES (?,?,'working',NULL,NULL,?,?)",
                              (job, owner, int(time.time())+TTL,kind))
            if rewrite:
                cancel_event = Event()
                with self.rewrite_lock:
                    insert()
                    self.rewrite_events[job] = cancel_event
                deadline = time.monotonic()+REWRITE_TIMEOUT_SECONDS
                t = Thread(target=self.work_rewrite,args=(job,audio,rewrite,cancel_event,deadline),daemon=True)
            else:
                insert()
                t = Thread(target=self.work,args=(job,mime,audio),daemon=True)
            try:
                t.start()
            except RuntimeError:
                self.finish(job, 'failed', None, 'unavailable')
                return handler.js(503, {'code':'unavailable'})
            started = True
            return self.accepted(handler, job)
        except (sqlite3.Error, OSError):
            return handler.js(503, {'code':'unavailable'})
        finally:
            if not started:
                if rewrite:
                    with self.rewrite_lock:
                        self.rewrite_events.pop(job,None)
                slot.release()

    @staticmethod
    def accepted(handler, job):
        raw = b'{"ok":true,"state":"working"}'
        return handler.send(202, raw, 'application/json; charset=utf-8', modern=True,
                            extra=(('Location', PATH+'/'+job), ('Retry-After','2')))

    def finish(self, job, status, result, code):
        with closing(self._db()) as c, c:
            c.execute("""UPDATE voice_jobs SET status=?,result=?,code=?,expires=?
                      WHERE id=? AND status='working'""",
                      (status,result,code,int(time.time())+TTL,job))

    def work(self, job, mime, audio):
        text = None
        code = 'unavailable'
        try:
            value = self.asr.transcribe_audio(mime, audio, job)
            if isinstance(value,str) and value.strip() and units(value.strip()) <= TRANSCRIPT_MAX:
                text=value.strip()
                code=None
            else:
                code='output'
        except QuotaReached:
            code='quota'
        except HTTPError as e:
            e.close()
            code={413:'duration',422:'audio',429:'busy',409:'cancelled',415:'format',504:'timeout'}.get(e.code,'unavailable')
        except TimeoutError:
            code='timeout'
        except (OSError, ValueError, KeyError, TypeError):
            pass
        finally:
            try:
                self.finish(job, 'ready' if text else 'failed', text, code)
                if code:
                    LOG.warning('voice job outcome: %s', code)
            except sqlite3.Error:
                LOG.warning('voice job result unavailable')
            self.slot.release()

    def work_rewrite(self,job,data,rewrite,cancel_event,deadline):
        jobs=self
        class Response:
            path=REWRITE
            rfile=BytesIO(data)
            headers=Message()
            headers['Content-Type']='application/json'
            headers['Content-Length']=str(len(data))
            status=503
            result={}
            rewrite_cancel_event=cancel_event
            rewrite_deadline=deadline
            rewrite_commit_lock=jobs.rewrite_lock
            def js(self,status,result):
                if status==200:
                    # OpenRouterReports holds rewrite_commit_lock while committing a
                    # successful report guard and result. Cancellation cannot erase a
                    # completed result or expose a late suggestion after cancelling.
                    jobs.finish(job,'ready',json.dumps(result,ensure_ascii=False),None)
                self.status=status
                self.result=result
        out=Response()
        try:
            rewrite(out)
            if out.status!=200:
                self.finish(job,'failed',None,out.result.get('code','unavailable'))
        except (sqlite3.Error,OSError,ValueError,TypeError):
            LOG.warning('rewrite job result unavailable')
            try:self.finish(job,'failed',None,'unavailable')
            except sqlite3.Error:pass
        finally:
            with self.rewrite_lock:
                self.rewrite_events.pop(job,None)
            self.rewrite_slot.release()

    def status(self, handler, job):
        owner = self.identity(handler)
        row = self.row(job, owner) if owner and KEY.fullmatch(job) else None
        if row is None:
            return handler.js(404, {'code':'missing'})
        state, text, code, kind = row
        if state == 'working':
            return handler.js(200,{'state':'working'}) if kind=='rewrite' else self.asr.progress(handler,job,include_state=True)
        if state == 'ready':
            return handler.js(200, {'state':'ready',**(json.loads(text) if kind=='rewrite' else {'text':text})})
        return handler.js(200, {'state':state,'code':code})

    def cancel(self, handler, job):
        owner = self.identity(handler)
        if not owner or not KEY.fullmatch(job):
            return handler.js(404, {'code':'missing'})
        old=self.row(job,owner)
        if old is None:return handler.js(404,{'code':'missing'})
        if old['kind']=='rewrite':
            with self.rewrite_lock:
                with closing(self._db()) as c, c:
                    r=c.execute("""UPDATE voice_jobs SET status='cancelled',result=NULL,code='cancelled'
                        WHERE id=? AND owner=? AND expires>? AND status='working'""",(job,owner,int(time.time())))
                    if r.rowcount:
                        event=self.rewrite_events.get(job)
                        if event is not None:event.set()
            return handler.js(200,{'ok':True})
        with closing(self._db()) as c, c:
            r=c.execute("""UPDATE voice_jobs SET status='cancelled',result=NULL,code='cancelled'
                        WHERE id=? AND owner=? AND expires>?""",(job,owner,int(time.time())))
            if not r.rowcount:
                return handler.js(404, {'code':'missing'})
        return self.asr.cancel(handler, job)
