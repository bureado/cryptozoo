"""Run one static executable in three userlands, with and without a mounted root."""
from pathlib import Path

from go_probe import Probe
from tls_fixture import endpoint


def main():
    with endpoint() as args:
        probe = Probe(*args)
        ca = Path("ca.pem").resolve()
        ca.chmod(0o644)  # Only this public file is mounted into non-root clients.
        docker = ["docker", "run", "--rm", "--pull=never", "--read-only", "--network=host", "-i"]
        mount = ["--mount", f"type=bind,src={ca},dst=/zoo-ca.pem,readonly",
                 "--env", "SSL_CERT_FILE=/zoo-ca.pem", "--env", "SSL_CERT_DIR=/zoo-empty"]
        for target in ("bare", "debian", "distroless"):
            image = "cryptozoo-go-" + target
            print(image, flush=True)
            count = probe.check([*docker, image], "system", "unknown-issuer")
            if (count == 0) != (target == "bare"):
                raise SystemExit(f"Unexpected system pool size in {target}: {count}")
            mounted = [*docker, *mount, image]
            if probe.check(mounted, "system", "verified") != 1:
                raise SystemExit("Expected only the mounted root")
            probe.check(mounted, "empty", "unknown-issuer")
            probe.check([*docker, image], "explicit", "verified")


if __name__ == "__main__":
    main()
