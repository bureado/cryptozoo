"""Encrypt one synthetic secret for a named CMS recipient."""
import os
import secrets
import subprocess

from fixtures import openssl


def main():
    os.umask(0o077)
    print(openssl("version"))
    for name in ("reader", "observer"):
        openssl("req", "-new", "-x509", "-newkey", "rsa:2048", "-noenc",
                "-days", "1", "-subj", f"/CN={name}", "-keyout", name + ".key",
                "-out", name + ".pem")
        print(name, openssl("x509", "-in", name + ".pem", "-noout", "-sha256",
                            "-fingerprint"))
    secret = secrets.token_bytes(64)
    envelope = subprocess.run(
        ["openssl", "cms", "-encrypt", "-binary", "-aes-256-gcm", "-outform", "DER",
         "reader.pem"], input=secret, stdout=subprocess.PIPE, check=True, timeout=5).stdout

    def check(name, data, error=None):
        result = subprocess.run(
            ["openssl", "cms", "-decrypt", "-binary", "-inform", "DER",
             "-recip", name + ".pem", "-inkey", name + ".key"],
            input=data, capture_output=True, timeout=5, env=dict(os.environ, LC_ALL="C"))
        if error:
            passed = result.returncode == 4 and error in result.stderr
        else:
            passed = result.returncode == 0 and secrets.compare_digest(secret, result.stdout)
        if not passed:
            raise SystemExit(f"Unexpected CMS outcome for {name} (exit {result.returncode})")
        print("PASS", name, error.decode() if error else "recovered exact payload")

    check("reader", envelope)
    check("observer", envelope, b"Error decrypting CMS using private key")
    # In this DER AuthEnvelopedData fixture the final field is the GCM tag.
    check("reader", envelope[:-1] + bytes([envelope[-1] ^ 1]), b"Error decrypting CMS structure")


if __name__ == "__main__":
    main()
