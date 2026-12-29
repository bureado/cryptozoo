"""Serve a single short-lived leaf on IPv4 loopback for all client trials."""
import os
from pathlib import Path
import subprocess
import sys

from tls_fixture import endpoint


def main():
    with endpoint() as args:
        client = [sys.executable, "-u", str(Path(__file__).with_name("client.py")), *args]
        subprocess.run([*client, "host"], check=True, timeout=35)
        image = os.environ.get("ZOO_TLS_IMAGE")
        if image:
            subprocess.run(["docker", "run", "--rm", "--pull=never", "-i",
                            "--network=host", "--", image, *args, "container"],
                           input=Path("ca.pem").read_bytes(), check=True, timeout=65)
            subprocess.run([*client, "recheck"], check=True, timeout=12)
        else:
            print("SKIP container (ZOO_TLS_IMAGE unset)")


if __name__ == "__main__":
    main()
