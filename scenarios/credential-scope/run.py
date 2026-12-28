"""Model two service credential directories with the same credential name."""
import os
from pathlib import Path
import secrets
import subprocess


def main():
    os.umask(0o077)
    name = "zoo.token"
    first, second = Path("first").resolve(), Path("second").resolve()
    for directory in (first, second):
        directory.mkdir()
    a, b = secrets.token_hex(32).encode(), secrets.token_hex(32).encode()

    def check(directory, expected):
        env = dict(os.environ, CREDENTIALS_DIRECTORY=str(directory), LC_ALL="C",
                   SYSTEMD_COLORS="0")
        env.pop("ENCRYPTED_CREDENTIALS_DIRECTORY", None)
        result = subprocess.run(["systemd-creds", "--newline=no", "cat", name],
                                env=env, timeout=5, capture_output=True)
        if expected is None:
            passed = (result.returncode == 1 and not result.stdout
                      and b"not set" in result.stderr)
        else:
            passed = result.returncode == 0 and secrets.compare_digest(result.stdout, expected)
        if not passed:
            raise SystemExit(f"Unexpected credential result in {directory.name}")
        print("PASS", directory.name, "absent" if expected is None else "matched")

    (first / name).write_bytes(a)
    check(first, a)
    check(second, None)
    (second / name).write_bytes(b)
    check(second, b)
    check(first, a)
    (first / name).unlink()
    check(first, None)
    check(second, b)


if __name__ == "__main__":
    main()
