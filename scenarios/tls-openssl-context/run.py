"""Build once and exercise every context in one client process."""
from pathlib import Path
import subprocess

from tls_fixture import endpoint


def main():
    source = Path(__file__).resolve().parent
    subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-O2", source / "client.c",
                    "-o", "client", "-lssl", "-lcrypto"], check=True, timeout=30)
    with endpoint() as (port, leaf):
        subprocess.run(["./client", port, leaf, source / "context.cnf"],
                       check=True, timeout=25)


if __name__ == "__main__":
    main()
