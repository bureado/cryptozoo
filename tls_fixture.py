"""One TLS endpoint shared by the Python, curl and Go comparisons."""
from contextlib import contextmanager
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import ssl
import threading

from fixtures import issue_chain


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", "10")
        self.end_headers()
        self.wfile.write(b"cryptozoo\n")

    def log_message(self, *args):
        pass


class Server(HTTPServer):
    def get_request(self):
        raw, address = super().get_request()
        raw.settimeout(4)
        return self.context.wrap_socket(raw, server_side=True), address


def fingerprint(name):
    der = ssl.PEM_cert_to_DER_cert(Path(name).read_text())
    return hashlib.sha256(der).hexdigest()


@contextmanager
def endpoint():
    issue_chain()
    leaf = fingerprint("server.pem")
    print("SHA256 CA", fingerprint("ca.pem"), "leaf", leaf, flush=True)
    with Server(("127.0.0.1", 0), Handler) as server:
        server.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server.context.load_cert_chain("server.pem", "server.key")
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield str(server.server_port), leaf
        finally:
            server.shutdown()
            thread.join()
