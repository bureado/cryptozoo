"""Verify detached signatures against explicit OpenPGP keyrings."""
import os
from pathlib import Path
import subprocess


def main():
    os.umask(0o077)
    home = Path("gnupg").resolve()
    home.mkdir()
    env = dict(os.environ, GNUPGHOME=str(home), LC_ALL="C")
    gpg = ["gpg", "--no-options", "--batch", "--pinentry-mode", "loopback",
           "--passphrase", ""]

    def invoke(*args):
        return subprocess.run([*gpg, *args], env=env, check=True, timeout=15,
                              stdout=subprocess.PIPE).stdout

    def verify(ring, signer, expected):
        result = subprocess.run(
            ["gpgv", "--status-fd", "1", "--keyring", str(Path(ring + ".gpg").resolve()),
             signer + ".sig", "Release"], env=env, timeout=5, text=True, capture_output=True)
        statuses = [line.split() for line in result.stdout.splitlines()
                    if line.startswith("[GNUPG:] ")]
        matches = [row for row in statuses if row[1] == expected]
        if (not matches or (result.returncode == 0) != (expected == "VALIDSIG")
                or (expected == "VALIDSIG" and matches[0][2] != fingerprints[signer])):
            raise SystemExit(f"Unexpected gpgv outcome: {result.stdout} {result.stderr}")
        print(f"PASS ring={ring} signer={signer} {expected}")

    release = Path("Release")
    release.write_text("Origin: CryptoZoo\nSuite: experimental\n")
    fingerprints = {}
    try:
        for name in ("archive", "vendor"):
            uid = f"{name}@zoo.test"
            invoke("--quick-generate-key", uid, "ed25519", "sign", "1d")
            listing = invoke("--with-colons", "--list-keys", uid).decode()
            fingerprints[name] = next(row.split(":")[9] for row in listing.splitlines()
                                      if row.startswith("fpr:"))
            print(name, fingerprints[name])
            invoke("--output", name + ".gpg", "--export", fingerprints[name])
            invoke("--local-user", fingerprints[name], "--output", name + ".sig",
                   "--detach-sign", "Release")
        verify("archive", "archive", "VALIDSIG")
        verify("vendor", "vendor", "VALIDSIG")
        verify("archive", "vendor", "NO_PUBKEY")
        release.write_text("Origin: CryptoZoo\nSuite: changed\n")
        verify("archive", "archive", "BADSIG")
    finally:
        subprocess.run(["gpgconf", "--kill", "gpg-agent"], env=env, timeout=5, check=True)


if __name__ == "__main__":
    main()
