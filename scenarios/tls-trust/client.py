"""Run identical HTTPS checks locally and inside a disposable client image."""
import hashlib
import http.client
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys


def python_check(port, host, ca, expected, fingerprint):
    context = ssl.create_default_context(cafile=ca)
    with socket.create_connection(("127.0.0.1", port), timeout=4) as raw:
        try:
            peer = context.wrap_socket(raw, server_hostname=host)
        except ssl.SSLCertVerificationError as exc:
            if exc.verify_code != expected:
                raise
            return
        with peer:
            if expected or hashlib.sha256(peer.getpeercert(True)).hexdigest() != fingerprint:
                raise SystemExit("Unexpected Python TLS acceptance or peer")
            peer.sendall(f"GET / HTTP/1.0\r\nHost: {host}\r\n\r\n".encode())
            with http.client.HTTPResponse(peer) as response:
                response.begin()
                if response.status != 200 or response.read() != b"cryptozoo\n":
                    raise SystemExit("Unexpected Python HTTPS response")


def curl_check(port, host, ca, expected):
    args = ["curl", "-q", "--noproxy", "*", "--max-time", "4", "-fsS",
            "--resolve", f"{host}:{port}:127.0.0.1"]
    if ca:
        args.extend(["--cacert", ca])
    result = subprocess.run([*args, f"https://{host}:{port}/"], capture_output=True,
                            text=True, timeout=6, env=dict(os.environ, LC_ALL="C"))
    if expected:
        reason = {20: "unable to get local issuer certificate", 62: "subject"}[expected]
        if result.returncode == 60 and reason in result.stderr.lower():
            return
    elif result.returncode == 0 and result.stdout == "cryptozoo\n":
        return
    raise SystemExit(f"Unexpected curl result {result.returncode}: {result.stderr}")


def main():
    port, fingerprint, mode = sys.argv[1:]
    print(mode, ssl.OPENSSL_VERSION, subprocess.check_output(
        ["curl", "-q", "-V"], text=True, timeout=4).splitlines()[0])
    ca = Path("ca.pem")
    if mode == "container":
        ca = Path("/etc/pki/ca-trust/source/anchors/zoo.crt")
        ca.write_bytes(sys.stdin.buffer.read())

    def trial(label, expected, host="zoo.test", cafile=None):
        python_check(int(port), host, cafile, expected, fingerprint)
        curl_check(port, host, cafile, expected)
        print(f"PASS {mode} Python + curl / {label} / {host} / {expected or 'HTTP 200'}")

    trial("defaults", 20)
    if mode != "recheck":
        trial("explicit CA", 0, cafile=str(ca))
        trial("explicit CA", 62, "other.test", str(ca))
    if mode == "container":
        subprocess.run(["update-ca-trust", "extract"], check=True, timeout=15)
        trial("rebuilt defaults", 0)


if __name__ == "__main__":
    main()
