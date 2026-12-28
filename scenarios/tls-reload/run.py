"""Observe CA file loading across fresh TLS handshakes in one process."""
import hashlib
import os
from pathlib import Path
import ssl

from fixtures import issue_chain, openssl


def handshake(client, server):
    # Each direction has a separate byte queue. No socket or saved session is used.
    to_client, to_server = ssl.MemoryBIO(), ssl.MemoryBIO()
    peers = [
        client.wrap_bio(to_client, to_server, server_hostname="zoo.test"),
        server.wrap_bio(to_server, to_client, server_side=True),
    ]
    for _ in range(16):
        complete = True
        for peer in peers:
            try:
                peer.do_handshake()
            except ssl.SSLWantReadError:
                complete = False
        if complete:
            return peers[0].version()
    raise RuntimeError("TLS handshake did not converge")


def main():
    issue_chain()
    print(ssl.OPENSSL_VERSION)
    openssl("req", "-new", "-x509", "-newkey", "ec", "-pkeyopt",
            "ec_paramgen_curve:P-256", "-noenc", "-days", "1",
            "-subj", "/CN=Unrelated CA", "-addext", "basicConstraints=critical,CA:TRUE",
            "-keyout", "other.key", "-out", "other.pem")
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain("server.pem", "server.key")
    Path("empty").mkdir()
    os.environ["SSL_CERT_DIR"] = str(Path("empty").resolve())
    os.environ["SSL_CERT_FILE"] = str(Path("bundle.pem").resolve())

    def replace(source):
        data = Path(source).read_bytes()
        staging = Path("next.pem")
        staging.write_bytes(data)
        staging.replace("bundle.pem")
        print("Bundle SHA256", hashlib.sha256(data).hexdigest(), source)

    def check(label, context, trusted):
        try:
            protocol = handshake(context, server)
        except ssl.SSLCertVerificationError as exc:
            if trusted or exc.verify_code != 20:
                raise
            print("PASS", label, exc.verify_message)
        else:
            if not trusted:
                raise SystemExit(f"Unexpected trust for {label}")
            print("PASS", label, protocol)

    replace("other.pem")
    original = ssl.create_default_context()
    check("initial defaults", original, False)
    replace("ca.pem")
    check("original context after addition", original, False)
    updated = ssl.create_default_context()
    check("fresh context after addition", updated, True)
    check("explicit unrelated bundle", ssl.create_default_context(cafile="other.pem"), False)
    replace("other.pem")
    check("retained context after removal", updated, True)
    check("fresh context after removal", ssl.create_default_context(), False)


if __name__ == "__main__":
    main()
