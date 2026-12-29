"""Compare Go trust decisions while checking the executable and TLS peer."""
import json
from pathlib import Path
import subprocess


class Probe:
    def __init__(self, port, leaf):
        self.port = port
        self.leaf = leaf
        self.binary = None

    def check(self, command, mode, expected, host="zoo.test"):
        ca = Path("ca.pem").read_bytes() if mode in ("append", "explicit") else b""
        output = subprocess.check_output([*command, self.port, host, mode], input=ca, timeout=15)
        report = json.loads(output)
        if self.binary is None:
            self.binary = report["binary"]
            print("Go", report["go"], "binary SHA256", self.binary, flush=True)
        if (report["binary"] != self.binary or report["mode"] != mode
                or report["outcome"] != expected
                or (expected == "verified" and report["peer"] != self.leaf)):
            raise SystemExit(f"Unexpected probe result: {report}")
        print("PASS", host, mode, expected, report.get("tls", ""),
              "subjects", report["subjects"], flush=True)
        return report["subjects"]
