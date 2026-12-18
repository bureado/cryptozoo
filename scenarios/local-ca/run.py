"""Offline chain and identity checks. Run through zoo.py in a fresh directory."""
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


def main():
    os.umask(0o077)
    print(openssl("version"))
    key = ["-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-noenc"]
    openssl("req", "-new", "-x509", *key, "-days", "1", "-subj", "/CN=Zoo CA",
            "-addext", "basicConstraints=critical,CA:TRUE",
            "-addext", "keyUsage=critical,keyCertSign,cRLSign",
            "-keyout", "ca.key", "-out", "ca.pem")
    openssl("req", "-new", *key, "-subj", "/CN=zoo.test",
            "-keyout", "server.key", "-out", "server.csr")
    Path("extensions").write_text(
        "basicConstraints=critical,CA:FALSE\nextendedKeyUsage=serverAuth\n"
        "subjectAltName=DNS:zoo.test\n", encoding="ascii")
    openssl("x509", "-req", "-in", "server.csr", "-CA", "ca.pem",
            "-CAkey", "ca.key", "-days", "1", "-extfile", "extensions",
            "-out", "server.pem")
    verify = ["verify", "-purpose", "sslserver"]
    private = ["-CAfile", "ca.pem", "-no-CApath", "-no-CAstore"]
    for label, store, host, error in [
        ("default", [], "zoo.test", 20),
        ("private", private, "zoo.test", None),
        ("private", private, "other.test", 62),
    ]:
        output = openssl(*verify, *store, "-verify_hostname", host, "server.pem",
                         error=error)
        print(f"PASS {label} / {host} (expected {error or 'success'})\n{output}")


if __name__ == "__main__":
    main()
