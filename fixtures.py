"""Generate disposable certificates in the runner workspace."""
import os
import subprocess
from pathlib import Path


def openssl(*args, error=None):
    result = subprocess.run(
        ["openssl", *args], text=True, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, timeout=15, env=dict(os.environ, LC_ALL="C"),
    )
    output = result.stdout.strip()
    if error is None:
        passed = result.returncode == 0
    else:
        passed = result.returncode == 2 and f"error {error} at 0 depth" in output
    if not passed:
        raise SystemExit(f"Unexpected result for openssl {' '.join(args)}\n{output}")
    return output


def issue_chain(host="zoo.test"):
    os.umask(0o077)
    print(openssl("version"))
    key = ["-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-noenc"]
    openssl("req", "-new", "-x509", *key, "-days", "1", "-subj", "/CN=Zoo CA",
            "-addext", "basicConstraints=critical,CA:TRUE",
            "-addext", "keyUsage=critical,keyCertSign,cRLSign",
            "-keyout", "ca.key", "-out", "ca.pem")
    openssl("req", "-new", *key, "-subj", f"/CN={host}",
            "-keyout", "server.key", "-out", "server.csr")
    Path("extensions").write_text(
        "basicConstraints=critical,CA:FALSE\nextendedKeyUsage=serverAuth\n"
        f"subjectAltName=DNS:{host}\n", encoding="ascii")
    openssl("x509", "-req", "-in", "server.csr", "-CA", "ca.pem",
            "-CAkey", "ca.key", "-days", "1", "-extfile", "extensions",
            "-out", "server.pem")
