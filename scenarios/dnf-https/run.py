"""Run DNF test transactions against a private, signed HTTPS repository."""
import os
from pathlib import Path
import shutil
import subprocess

from fixtures import issue_chain
from mirror import serve

ROOT = Path.cwd()
MIRROR = ROOT / "mirror"
PACKAGE = "cryptozoo-demo"


def run(*args):
    result = subprocess.run(args, timeout=30, text=True, capture_output=True)
    if result.returncode:
        raise SystemExit(f"{args[0]} failed: {result.stderr}")
    return result.stdout


def build():
    gpg = ["gpg", "--no-options", "--batch", "--pinentry-mode", "loopback",
           "--passphrase", ""]
    run("rpmbuild", "--define", f"_topdir {ROOT}/build", "-bb",
        Path(__file__).with_name("demo.spec"))
    unsigned, = Path("build/RPMS").glob("*/*.rpm")
    for name in ("archive", "vendor"):
        uid = name + "@zoo.test"
        run(*gpg, "--quick-generate-key", uid, "rsa2048", "sign", "1d")
        keys = run(*gpg, "--with-colons", "--list-keys", uid)
        fingerprint = next(row.split(":")[9] for row in keys.splitlines()
                           if row.startswith("fpr:"))
        print(name, fingerprint)
        run(*gpg, "--export", "--armor", "--output", name + ".asc", fingerprint)
        repo = MIRROR / name
        repo.mkdir(parents=True)
        rpm = repo / "demo.rpm"
        shutil.copyfile(unsigned, rpm)
        run("rpmsign", "--define", f"_openpgp_sign_id {fingerprint}",
            "--define", f"_gpg_name {fingerprint}", "--addsign", rpm)
        run("createrepo_c", repo)
    # Sign after indexing so the vendor RPM has a valid, authenticated checksum.
    for repo, signer in [("archive", "archive"), ("archive", "vendor"), ("vendor", "archive")]:
        run(*gpg, "--armor", "--detach-sign", "--local-user", signer + "@zoo.test",
            "--output", f"{repo}-{signer}.sig", MIRROR / repo / "repodata/repomd.xml")


def trial(server, name, repo="archive", signer="archive", expected=None):
    shutil.copyfile(f"{repo}-{signer}.sig", MIRROR / repo / "repodata/repomd.xml.asc")
    server.requests = []
    work = ROOT / name
    work.mkdir()
    config = work / "dnf.conf"
    config.write_text(f"""[main]
reposdir={work}
retries=1
timeout=5
ip_resolve=4

[zoo]
name=CryptoZoo
baseurl=https://localhost:{server.server_port}/{repo}/
skip_if_unavailable=False
sslverify=True
repo_gpgcheck=True
gpgcheck=True
gpgkey=file://{ROOT}/archive.asc
""")
    if name != "unknown-ca":
        with config.open("a") as stream:
            stream.write(f"sslcacert={ROOT}/ca.pem\n")
    result = subprocess.run(
        ["dnf5", "-y", "--no-plugins", "--config", config, "--installroot", work,
         "--releasever=1", "--repo=zoo", "--setopt=tsflags=test", "install", PACKAGE],
        timeout=30, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    paths = [path for path, code in server.requests if code == 200]
    print(name, paths, flush=True)
    if expected:
        passed = result.returncode > 0 and any(s in result.stdout.lower() for s in expected)
    else:
        passed = result.returncode == 0
    if name == "unknown-ca":
        passed &= not server.requests
    else:
        passed &= f"/{repo}/repodata/repomd.xml.asc" in paths
        passed &= (f"/{repo}/demo.rpm" in paths) == (name != "wrong-metadata")
    if not passed or (work / "usr/share/cryptozoo/demo").exists():
        raise SystemExit(f"Unexpected DNF outcome for {name}\n{result.stdout}")
    print("PASS", name, expected[0] if expected else "test transaction succeeded")


def main():
    if os.geteuid() != 0:
        raise SystemExit("Use the disposable Fedora container documented in README.md")
    os.umask(0o077)
    os.environ.update(LC_ALL="C", GNUPGHOME=str(ROOT / "gnupg"), NO_PROXY="*", no_proxy="*")
    Path("gnupg").mkdir()
    print(run("rpm", "-q", "dnf5", "rpm", "createrepo_c"))
    issue_chain("localhost")
    try:
        build()
    finally:
        run("gpgconf", "--kill", "gpg-agent")
    with serve(MIRROR) as server:
        trial(server, "unknown-ca", expected=["curl error (60)", "ssl certificate problem"])
        trial(server, "wrong-metadata", signer="vendor",
              expected=["repomd.xml gpg signature verification error: signing key not found"])
        trial(server, "wrong-package", repo="vendor",
              expected=["import of the key didn't help, wrong key?"])
        trial(server, "authorized")


if __name__ == "__main__":
    main()
