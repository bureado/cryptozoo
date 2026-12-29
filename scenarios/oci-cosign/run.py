"""Cosign with ephemeral local keys and no public transparency services."""
import os
import secrets

from oci import cli, exercise


def setup(repo):
    print(next(line for line in cli("cosign", "version").splitlines() if "GitVersion:" in line))
    os.environ["COSIGN_PASSWORD"] = secrets.token_hex(24)
    for name in ("archive", "vendor"):
        cli("cosign", "generate-key-pair", "--output-key-prefix", name)


def sign(ref, name):
    cli("cosign", "sign", "--yes", "--key", name + ".key",
        "--use-signing-config=false", "--tlog-upload=false", ref)


def verify(ref, state):
    errors = {"tls": ["certificate signed by unknown authority"],
              "unsigned": ["no signatures", "no matching signatures"],
              "vendor": ["accepted signatures do not match threshold"],
              "valid": []}
    cli("cosign", "verify", "--key", "archive.pub", "--rekor-threshold=0",
        "--offline", ref, reject=errors[state])


if __name__ == "__main__":
    exercise(setup, sign, verify)
