"""Compare fresh native Go processes with different certificate pools."""
import os
from pathlib import Path
import subprocess

from go_probe import Probe
from tls_fixture import endpoint


def main():
    if "ZOO_GO_PROBE" in os.environ:
        binary = os.environ["ZOO_GO_PROBE"]
    else:
        binary = str(Path.cwd() / "probe")
        subprocess.run(["go", "build", "-trimpath", "-o", binary,
                        Path(__file__).with_name("main.go")], check=True, timeout=120,
                       env=dict(os.environ, CGO_ENABLED="0", GOTOOLCHAIN="local", GOPROXY="off"))
    with endpoint() as args:
        probe = Probe(*args)
        count = probe.check([binary], "system", "unknown-issuer")
        if probe.check([binary], "append", "verified") != count + 1:
            raise SystemExit("Expected one added root")
        probe.check([binary], "explicit", "verified")
        probe.check([binary], "explicit", "wrong-name", "other.test")
        probe.check([binary], "system", "unknown-issuer")


if __name__ == "__main__":
    main()
