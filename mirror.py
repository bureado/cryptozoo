"""Serve a fixture directory on a temporary loopback TLS endpoint."""
from contextlib import contextmanager
from functools import partial
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
import ssl
import threading


class Mirror(HTTPServer):
    def get_request(self):
        raw, address = super().get_request()
        raw.settimeout(5)
        return self.context.wrap_socket(raw, server_side=True), address


class Handler(SimpleHTTPRequestHandler):
    def handle(self):
        try:
            super().handle()
        except (BrokenPipeError, ConnectionResetError):
            # Clients can abandon the connection during certificate verification.
            pass

    def log_request(self, code, size=None):
        self.server.requests.append((str(Path(self.path)), int(code)))


@contextmanager
def serve(directory):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain("server.pem", "server.key")
    with Mirror(("127.0.0.1", 0), partial(Handler, directory=directory)) as server:
        server.context = context
        server.requests = []
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()
