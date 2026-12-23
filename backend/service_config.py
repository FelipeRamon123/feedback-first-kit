"""Private service boundary. The trusted host gateway owns reporter access."""
import hmac
import os
import re
import secrets
from pathlib import Path
from urllib.parse import urlsplit
from http.server import ThreadingHTTPServer
from threading import BoundedSemaphore

class Config:
    def __init__(self, port):
        self.service = os.environ.get("FEEDBACK_SERVICE_MODE") == "1"
        self.token = None
        self.host_adapter = False
        if not self.service:
            self.origins = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}
            self.hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
            self.bind = "127.0.0.1"
            return
        raw = os.environ.get("FEEDBACK_PUBLIC_ORIGIN", "")
        u = urlsplit(raw)
        if not u.hostname or u.username or u.password or u.query or u.fragment or u.path or u.scheme != "https":
            raise ValueError("Set FEEDBACK_PUBLIC_ORIGIN to an exact HTTPS origin")
        self.origins = {raw}
        self.hosts = {u.netloc}
        self.token = os.environ.get("FEEDBACK_GATEWAY_TOKEN", "")
        token_file=os.environ.get("FEEDBACK_GATEWAY_TOKEN_FILE")
        if token_file and self.token: raise ValueError("Use only one gateway token source")
        if token_file:
            path=Path(token_file)
            try:
                fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            except FileExistsError: pass
            else:
                with os.fdopen(fd,"w") as f: f.write(secrets.token_hex(32))
            self.token=path.read_text().strip()
        if not re.fullmatch(r"[0-9a-f]{64}", self.token):
            raise ValueError("Set a random 64-character hex FEEDBACK_GATEWAY_TOKEN")
        self.bind = os.environ.get("FEEDBACK_BIND", "0.0.0.0")
        self.host_adapter = os.environ.get("FEEDBACK_HOST_ADAPTER") == "1"

    def permits(self, handler, write=False):
        if handler.headers.get("Host") not in self.hosts:
            return False
        if self.service and not hmac.compare_digest(handler.headers.get("X-Feedback-Gateway", "").encode(), self.token.encode()):
            return False
        origin = handler.headers.get("Origin")
        return origin in self.origins if write else origin is None or origin in self.origins

class BoundedServer(ThreadingHTTPServer):
    """Bound request threads and socket waits. Long inference runs as separate jobs."""
    daemon_threads = True
    def __init__(self, address, handler):
        self.slots = BoundedSemaphore(16)
        super().__init__(address, handler)
    def get_request(self):
        sock, address = super().get_request()
        sock.settimeout(15)
        return sock, address
    def process_request(self, request, address):
        if not self.slots.acquire(False):
            try:
                request.sendall(b"HTTP/1.1 503 Service Unavailable\r\nConnection: close\r\nContent-Length: 0\r\n\r\n")
            finally:
                self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except BaseException:
            self.slots.release()
            raise
    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()
