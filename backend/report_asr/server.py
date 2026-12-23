"""Private multilingual ASR sidecar. It has no persistent volume or outbound integration."""
import json
import logging
import os
import re
import signal
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from selectors import DefaultSelector, EVENT_READ
from subprocess import DEVNULL, PIPE, Popen, TimeoutExpired
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore, Lock
import wave
from audio_feedback import MAX_BYTES, MIME_TYPES, is_container

FORMATS={'audio/webm':'matroska','audio/mp4':'mov','audio/ogg':'ogg'}
LOCK=BoundedSemaphore(1)
BIN=os.environ.get('REPORT_WHISPER_BIN','/usr/local/bin/whisper-cli')
MODEL=os.environ.get('REPORT_WHISPER_MODEL','/models/ggml-small-q5_1.bin')
LANGUAGE=os.environ.get('REPORT_WHISPER_LANGUAGE','auto').lower()
if not re.fullmatch(r'auto|[a-z]{2,3}', LANGUAGE): raise ValueError('Invalid REPORT_WHISPER_LANGUAGE')
THREADS=max(1,min(4,int(os.environ.get('REPORT_WHISPER_THREADS','2'))))
INFERENCE_TIMEOUT=220
PROMPT=os.environ.get('REPORT_WHISPER_PROMPT','')
if len(PROMPT)>512: raise ValueError('REPORT_WHISPER_PROMPT too long')
LOG=logging.getLogger('report-asr')

class AudioLimit(Exception):
    pass

class AudioInvalid(Exception):
    pass

class AudioCancelled(Exception):
    pass


JOB_ID = re.compile(r'[0-9a-f]{32}')
JOBS_LOCK = Lock()
JOBS = {}
CANCELLED = {}
CANCEL_TTL = 180
MAX_CANCELLED = 2048
PROGRESS_LINE = re.compile(rb'whisper_print_progress_callback: progress = +([0-9]{1,3})%')


def _prune_cancelled(now):
    while CANCELLED:
        key = next(iter(CANCELLED))
        if CANCELLED[key] > now:
            break
        CANCELLED.pop(key)


def _kill(process):
    try:
        # Both media tools run in their own group, including any child processes.
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


class Job:
    def __init__(self):
        self.cancelled = False
        self.process = None
        self.percent = None

    def check_locked(self):
        if self.cancelled:
            raise AudioCancelled

    def _wait_progress(self, process, timeout):
        end = time.monotonic() + timeout
        buf = bytearray()
        with DefaultSelector() as sel:
            sel.register(process.stderr, EVENT_READ)
            while sel.get_map():
                remaining = end - time.monotonic()
                if remaining <= 0 or not sel.select(remaining):
                    raise TimeoutExpired(process.args, timeout)
                data = os.read(process.stderr.fileno(), 4096)
                if not data:
                    break
                for line in re.findall(rb'[^\n]*\n|[^\n]+', data):
                    if len(buf) <= 128:
                        buf.extend(line[:129 - len(buf)])
                    if line.endswith(b'\n'):
                        match = PROGRESS_LINE.fullmatch(buf.rstrip(b'\r\n'))
                        if match:
                            n = int(match.group(1))
                            if n <= 100:
                                with JOBS_LOCK:
                                    if not self.cancelled:
                                        self.percent = max(n, self.percent or 0)
                        buf.clear()
        return process.wait(timeout=max(0, end - time.monotonic()))

    def run(self, argv, timeout, progress=False):
        with JOBS_LOCK:
            self.check_locked()
            p = self.process = Popen(argv, stdout=DEVNULL, stderr=PIPE if progress else DEVNULL, start_new_session=True)
        try:
            try:
                rc = self._wait_progress(p, timeout) if progress else p.wait(timeout=timeout)
            except TimeoutExpired:
                with JOBS_LOCK:
                    if self.process is p:
                        _kill(p)
                p.wait()
                raise
        finally:
            if p.stderr is not None:
                p.stderr.close()
            with JOBS_LOCK:
                self.process = None
                self.check_locked()
        return rc


def cancel(job_id):
    with JOBS_LOCK:
        now = time.monotonic()
        _prune_cancelled(now)
        job = JOBS.get(job_id)
        if job is not None:
            job.cancelled = True
            if job.process is not None:
                _kill(job.process)
        if job is None and job_id not in CANCELLED and len(CANCELLED) >= MAX_CANCELLED:
            return False
        # Retain a bounded record in case cancel arrives before transcribe or
        # while the client is still unwinding. Do not expose job existence.
        if job_id in CANCELLED or len(CANCELLED) < MAX_CANCELLED:
            CANCELLED.pop(job_id, None)
            CANCELLED[job_id] = now + CANCEL_TTL
        return True


def transcribe(raw,mime,job=None):
    job = job or Job()
    with TemporaryDirectory(prefix='report-') as name:
        d=Path(name)
        src=d/('capture'+MIME_TYPES[mime])
        src.write_bytes(raw)
        wav=d/'voice.wav'
        # Force a media container and allow only the local input file protocol.
        rc=job.run(['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file','-f',FORMATS[mime],
                '-i',str(src),'-map','0:a:0','-vn','-sn','-dn','-t','122.5','-ar','16000','-ac','1',
                '-c:a','pcm_s16le',str(wav)],timeout=8)
        if rc or not wav.is_file():
            raise AudioInvalid
        with wave.open(str(wav),'rb') as normalized:
            seconds=normalized.getnframes()/normalized.getframerate()
            if seconds > 121.5:  # small encoding/stop-clock tolerance over 120 s
                raise AudioLimit
            if seconds < .15:
                raise AudioInvalid
        stem=d/'transcript'
        # Preserve timing inside Whisper. In v1.8.3 -nt also changes seek behavior
        # and can skip speech at a 30-second boundary. -otxt is already plain text.
        args=[BIN,'-m',MODEL,'-f',str(wav),'-l',LANGUAGE,'-t',str(THREADS),'-np','-pp','-bo','1','-bs','1','-nf']
        if PROMPT: args.extend(['--prompt',PROMPT])
        started=time.monotonic()
        try:
            rc=job.run(args+['-otxt','-of',str(stem)],timeout=INFERENCE_TIMEOUT,progress=True)
        finally:
            LOG.info('inference audio_seconds=%.2f elapsed_seconds=%.2f',seconds,time.monotonic()-started)
        if rc:
            raise RuntimeError
        text=stem.with_suffix('.txt').read_text(encoding='utf8').strip()
        if not text:
            raise AudioInvalid
        if len(text.encode())>65000:
            raise AudioInvalid
        return text

class Handler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(7)
        super().setup()

    def log_message(self,*args):
        pass

    def reply(self,code,data):
        raw=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type','application/json')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path.startswith('/progress/'):
            job_id = self.path.removeprefix('/progress/')
            if not JOB_ID.fullmatch(job_id):
                return self.reply(400, {'percent':None})
            with JOBS_LOCK:
                job = JOBS.get(job_id)
                percent = job.percent if job and not job.cancelled else None
            return self.reply(200, {'percent':percent})
        ready=Path(BIN).is_file() and os.access(BIN,os.X_OK) and Path(MODEL).is_file()
        return self.reply(200 if ready else 503,{'ok':ready}) if self.path=='/health' else self.reply(404,{'ok':False})

    def do_POST(self):
        started=time.monotonic()
        def fail(status):
            if self.path=='/transcribe':
                LOG.warning('transcribe status=%d elapsed_seconds=%.2f',status,time.monotonic()-started)
            return self.reply(status,{'ok':False})
        if self.path.startswith('/cancel/'):
            job_id = self.path.removeprefix('/cancel/')
            if not JOB_ID.fullmatch(job_id) or self.headers.get('Transfer-Encoding') or self.headers.get('Content-Length', '0') != '0':
                return fail(400)
            if not cancel(job_id):
                return fail(429)
            return self.reply(200,{'ok':True})
        if self.path!='/transcribe':
            return fail(404)
        ids = self.headers.get_all('X-Report-Job') or []
        if len(ids) > 1 or (ids and not JOB_ID.fullmatch(ids[0])):
            return fail(400)
        job_id = ids[0] if ids else None
        mime=self.headers.get_content_type()
        try:
            n=int(self.headers.get('Content-Length',''))
        except ValueError:
            return fail(400)
        if not 16<=n<=MAX_BYTES:
            return fail(413)
        if mime not in FORMATS:
            return fail(415)
        job = Job()
        with JOBS_LOCK:
            _prune_cancelled(time.monotonic())
            if job_id and job_id in CANCELLED:
                return fail(409)
            if not LOCK.acquire(blocking=False):
                return fail(429)
            if job_id:
                JOBS[job_id] = job
        try:
            b=self.rfile.read(n)
            if len(b)!=n or not is_container(mime,b):
                return fail(415)
            value=transcribe(b,mime,job)
        except AudioCancelled:
            return fail(409)
        except AudioLimit:
            return fail(413)
        except (AudioInvalid,wave.Error,EOFError):
            return fail(422)
        except TimeoutExpired:
            return fail(504)
        except (RuntimeError,OSError,UnicodeError):
            return fail(503)
        else:
            with JOBS_LOCK:
                cancelled = job.cancelled
                # Result is now complete; do not expose partial transcript.
                if job_id:
                    JOBS.pop(job_id, None)
            if cancelled:
                return fail(409)
            LOG.info('transcribe status=200 elapsed_seconds=%.2f',time.monotonic()-started)
            return self.reply(200,{'ok':True,'text':value})
        finally:
            with JOBS_LOCK:
                if job_id:
                    JOBS.pop(job_id, None)
                LOCK.release()

if __name__=='__main__':
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
    ThreadingHTTPServer((os.environ.get('REPORT_ASR_BIND','0.0.0.0'),int(os.environ.get('REPORT_ASR_PORT','8079'))),Handler).serve_forever()


