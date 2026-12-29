"""Shared local Distribution registry and zero-layer OCI image controls."""
import hashlib
from http.client import HTTPSConnection
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import time
from urllib.parse import urlsplit

from fixtures import issue_chain

IMAGE = "application/vnd.oci.image.manifest.v1+json"
BASE = "/v2/zoo/demo/"


def cli(*args, reject=()):
    result = subprocess.run(args, text=True, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=20)
    if reject:
        if result.returncode > 0 and any(msg in result.stdout.lower() for msg in reject):
            return
    elif not result.returncode:
        return result.stdout
    raise SystemExit(f"Unexpected {args[0]} {args[1]} result ({result.returncode})\n{result.stdout}")


def digest(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


class Registry:
    def __init__(self, port):
        self.port = port
        self.repo = f"registry.test:{port}/zoo/demo"
        self.context = ssl.create_default_context(cafile="ca.pem")

    def request(self, method, path, status, data=None, content_type="application/octet-stream"):
        conn = HTTPSConnection("registry.test", self.port, context=self.context, timeout=4)
        try:
            conn.request(method, path, data, {"Content-Type": content_type, "Accept": IMAGE})
            response = conn.getresponse()
            body = response.read()
            if response.status != status:
                raise SystemExit(f"{method} {path}: HTTP {response.status} {body[:300]}")
            return response.headers
        finally:
            conn.close()

    def push(self, label):
        config = json.dumps({"architecture": "amd64", "os": "linux",
                             "config": {"Labels": {"fixture": label}},
                             "rootfs": {"type": "layers", "diff_ids": []}}).encode()
        location = self.request("POST", BASE + "blobs/uploads/", 202)["Location"]
        upload = urlsplit(location)
        self.request("PUT", f"{upload.path}?{upload.query}&digest={digest(config)}", 201, config)
        manifest = json.dumps({"schemaVersion": 2, "mediaType": IMAGE, "layers": [],
                               "config": {"mediaType": "application/vnd.oci.image.config.v1+json",
                                          "size": len(config), "digest": digest(config)}}).encode()
        path = BASE + "manifests/current"
        self.request("PUT", path, 201, manifest, IMAGE)
        actual = self.request("HEAD", path, 200)["Docker-Content-Digest"]
        if actual != digest(manifest):
            raise SystemExit("Registry digest differs from uploaded manifest")
        print("current ->", actual, flush=True)
        return self.repo + "@" + actual


def exercise(setup, sign, verify):
    addresses = {entry[4][0] for entry in socket.getaddrinfo("registry.test", None)}
    if addresses != {"127.0.0.1"}:
        raise SystemExit("Map registry.test exclusively to 127.0.0.1 (see README.md)")
    root = Path.cwd()
    os.environ.update(HOME=str(root), XDG_CONFIG_HOME=str(root / "config"),
                      DOCKER_CONFIG=str(root / "docker"), NO_PROXY="*", no_proxy="*")
    issue_chain("registry.test")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    reg = Registry(port)
    Path("registry.yml").write_text(f"""version: 0.1
storage:
  filesystem:
    rootdirectory: {root}/storage
http:
  addr: 127.0.0.1:{port}
  tls:
    certificate: {root}/server.pem
    key: {root}/server.key
""")
    with open("registry.log", "w") as log:
        proc = subprocess.Popen(["registry", "serve", "registry.yml"], stdout=log, stderr=log)
    try:
        for _ in range(60):
            if proc.poll() is not None:
                raise SystemExit(Path("registry.log").read_text()[-800:])
            try:
                reg.request("GET", "/v2/", 200)
                break
            except ConnectionRefusedError:
                time.sleep(0.1)
        else:
            raise SystemExit("Registry startup timed out")
        setup(reg.repo)
        original = reg.push("original")
        tag = reg.repo + ":current"
        verify(tag, "tls")
        print("PASS unknown registry CA")
        os.environ["SSL_CERT_FILE"] = str(root / "ca.pem")
        verify(tag, "unsigned")
        print("PASS trusted transport, unsigned digest rejected")
        sign(original, "vendor")
        verify(original, "vendor")
        print("PASS unauthorized signer rejected")
        sign(original, "archive")
        verify(original, "valid")
        verify(tag, "valid")
        print("PASS authorized digest and tag")
        replacement = reg.push("replacement")
        if original == replacement:
            raise SystemExit("Tag did not move")
        verify(tag, "unsigned")
        verify(original, "valid")
        print("PASS moved tag rejected, original digest still verified")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
