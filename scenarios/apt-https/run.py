"""Exercise real APT clients against a disposable flat repository."""
from functools import partial
from http.server import HTTPServer, SimpleHTTPRequestHandler
import os
from pathlib import Path
import ssl
import subprocess
import threading

from fixtures import issue_chain

ROOT = Path.cwd()
MIRROR = ROOT / "mirror"
PACKAGE = "cryptozoo-demo"


def run(*args, cwd=ROOT):
    return subprocess.check_output(args, cwd=cwd, timeout=15)


def build():
    MIRROR.mkdir()
    Path("pkg/DEBIAN").mkdir(parents=True)
    Path("pkg/DEBIAN").chmod(0o755)
    Path("pkg/DEBIAN/control").write_text(
        f"Package: {PACKAGE}\nVersion: 1.0\nArchitecture: all\n"
        "Maintainer: Zoo <demo@zoo.test>\nDescription: Synthetic empty package\n")
    run("dpkg-deb", "--root-owner-group", "--build", "pkg", MIRROR / "demo.deb")
    (MIRROR / "Packages").write_bytes(run("apt-ftparchive", "packages", ".", cwd=MIRROR))
    Path("Release").write_bytes(run("apt-ftparchive", "release", ".", cwd=MIRROR))
    gpg = ["gpg", "--no-options", "--batch", "--pinentry-mode", "loopback",
           "--passphrase", ""]
    for name in ("archive", "vendor"):
        uid = name + "@zoo.test"
        run(*gpg, "--quick-generate-key", uid, "ed25519", "sign", "1d")
        run(*gpg, "--output", name + ".gpg", "--export", uid)
        run(*gpg, "--local-user", uid, "--output", name + ".signed", "--clearsign", "Release")


class Mirror(HTTPServer):
    def get_request(self):
        raw, address = super().get_request()
        raw.settimeout(5)
        return self.context.wrap_socket(raw, server_side=True), address


class Handler(SimpleHTTPRequestHandler):
    def log_request(self, code, size=None):
        self.server.requests.append((str(Path(self.path)), int(code)))


def trial(server, name, signer, trusted, error=None):
    (MIRROR / "InRelease").write_bytes(Path(signer + ".signed").read_bytes())
    server.requests = []
    work = ROOT / name
    (work / "lists/partial").mkdir(parents=True)
    (work / "archives/partial").mkdir(parents=True)
    (work / "status").touch()
    (work / "sources.list").write_text(
        f"deb [signed-by={ROOT}/archive.gpg] https://localhost:{server.server_port}/ ./\n")
    # APT_CONFIG is loaded before the distribution's config fragments and hooks.
    config = work / "apt.conf"
    config.write_text(f"""
Dir::Etc "{work}";
Dir::Etc::parts "-";
Dir::Etc::main "-";
Dir::Etc::sourceparts "-";
Dir::State "{work}";
Dir::State::status "{work}/status";
Dir::Cache "{work}";
Dir::Log "{work}";
Acquire::Languages "none";
Acquire::Retries "0";
Acquire::ForceIPv4 "true";
Acquire::https::Proxy "DIRECT";
Acquire::https::Timeout "4";
APT::Update::Error-Mode "any";
""")
    if trusted:
        with config.open("a") as stream:
            stream.write(f'Acquire::https::CaInfo "{ROOT}/ca.pem";\n')

    def apt(*args, expected=None):
        result = subprocess.run(["apt-get", *args], cwd=work, timeout=15,
                                env=dict(os.environ, APT_CONFIG=str(config)),
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if expected is None:
            passed = result.returncode == 0
        else:
            passed = result.returncode == 100 and any(
                reason in result.stdout for reason in expected)
        if not passed:
            raise SystemExit(f"{name} {args} unexpected APT outcome\n{result.stdout}")

    apt("update", expected=error)
    if not trusted and server.requests:
        raise SystemExit("Unexpected HTTP request before TLS rejection")
    if trusted and ("/InRelease", 200) not in server.requests:
        raise SystemExit(f"Missing signed metadata request: {server.requests}")
    if not error:
        artifact = MIRROR / "demo.deb"
        original = artifact.read_bytes()
        apt("download", PACKAGE)
        downloaded, = work.glob("*.deb")
        if downloaded.read_bytes() != original:
            raise SystemExit("Downloaded package differs from fixture")
        print("PASS verified package download")
        downloaded.unlink()
        artifact.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
        apt("download", PACKAGE, expected=["Hash Sum mismatch"])
        print("PASS modified package rejected against authenticated index")
    print("PASS", name, server.requests, flush=True)


def main():
    os.umask(0o077)
    os.environ.update(LC_ALL="C", GNUPGHOME=str(ROOT / "gnupg"))
    Path("gnupg").mkdir()
    print(run("apt-get", "--version").decode().splitlines()[0])
    issue_chain("localhost")
    try:
        build()
    finally:
        run("gpgconf", "--kill", "gpg-agent")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain("server.pem", "server.key")
    with Mirror(("127.0.0.1", 0), partial(Handler, directory=MIRROR)) as server:
        server.context = context
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            trial(server, "unknown-ca", "archive", False, ["Certificate verification failed"])
            trial(server, "wrong-signer", "vendor", True, ["NO_PUBKEY", "Missing key"])
            trial(server, "authorized", "archive", True)
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    main()
