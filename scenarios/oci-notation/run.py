"""Notation strict policy with a dedicated signing CA and subject constraint."""
import json
from pathlib import Path

from fixtures import openssl
from oci import cli, exercise


def setup(repo):
    print(cli("notation", "version"))
    key = ["-newkey", "rsa:2048", "-noenc"]
    openssl("req", "-new", "-x509", *key, "-days", "2", "-subj", "/CN=Signing CA",
            "-addext", "basicConstraints=critical,CA:TRUE",
            "-addext", "keyUsage=critical,keyCertSign,cRLSign",
            "-keyout", "issuer.key", "-out", "issuer.pem")
    Path("signing.ext").write_text("basicConstraints=critical,CA:FALSE\n"
                                   "keyUsage=critical,digitalSignature\n"
                                   "extendedKeyUsage=codeSigning\n")
    keys = []
    for name in ("archive", "vendor"):
        openssl("req", "-new", *key, "-subj", f"/C=US/ST=WA/O=Zoo/CN={name}",
                "-keyout", name + ".key", "-out", name + ".csr")
        openssl("x509", "-req", "-in", name + ".csr", "-CA", "issuer.pem",
                "-CAkey", "issuer.key", "-days", "1", "-extfile", "signing.ext",
                "-out", name + ".pem")
        with open(name + ".pem", "a") as chain:
            chain.write(Path("issuer.pem").read_text())
        keys.append({"name": name, "keyPath": str(Path(name + ".key").resolve()),
                     "certPath": str(Path(name + ".pem").resolve())})
    config = Path("config/notation")
    config.mkdir(parents=True, exist_ok=True)
    (config / "signingkeys.json").write_text(json.dumps({"default": "archive", "keys": keys}))
    cli("notation", "cert", "add", "--type", "ca", "--store", "zoo", "issuer.pem")
    policy = {"version": "1.0", "trustPolicies": [{
        "name": "zoo", "registryScopes": [repo],
        "signatureVerification": {"level": "strict"}, "trustStores": ["ca:zoo"],
        "trustedIdentities": ["x509.subject: C=US, ST=WA, O=Zoo, CN=archive"]}]}
    Path("policy.json").write_text(json.dumps(policy))
    cli("notation", "policy", "import", "policy.json")


def sign(ref, name):
    cli("notation", "sign", "--key", name, ref)


def verify(ref, state):
    errors = {"tls": ["certificate signed by unknown authority"],
              "unsigned": ["no signatures", "no signature"],
              "vendor": ["trusted identities", "trusted identity"],
              "valid": []}
    cli("notation", "verify", "--verbose", ref, reject=errors[state])


if __name__ == "__main__":
    exercise(setup, sign, verify)
