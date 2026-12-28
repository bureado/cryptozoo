"""Serve a single short-lived leaf on IPv4 loopback for all client trials."""
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
from pathlib import Path
import ssl
import subprocess
import sys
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


def main():
    issue_chain()
    leaf = fingerprint("server.pem")
    print("SHA256 CA", fingerprint("ca.pem"), "leaf", leaf, flush=True)
    with Server(("127.0.0.1", 0), Handler) as server:
        server.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server.context.load_cert_chain("server.pem", "server.key")
        args = [str(server.server_port), leaf]
        client = [sys.executable, "-u", str(Path(__file__).with_name("client.py")), *args]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            subprocess.run([*client, "host"], check=True, timeout=35)
            image = os.environ.get("ZOO_TLS_IMAGE")
            if image:
                subprocess.run(["docker", "run", "--rm", "--pull=never", "-i",
                                "--network=host", "--", image, *args, "container"],
                               input=Path("ca.pem").read_bytes(), check=True, timeout=65)
                subprocess.run([*client, "recheck"], check=True, timeout=12)
            else:
                print("SKIP container (ZOO_TLS_IMAGE unset)")
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    main()
