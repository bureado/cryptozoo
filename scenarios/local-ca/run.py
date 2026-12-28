"""Offline chain and identity checks. Run through zoo.py in a fresh directory."""
from fixtures import issue_chain, openssl


def main():
    issue_chain()
    verify = ["verify", "-purpose", "sslserver"]
    private = ["-CAfile", "ca.pem", "-no-CApath", "-no-CAstore"]
    for label, store, host, error in [
        ("default", [], "zoo.test", 20),
        ("private", private, "zoo.test", None),
        ("private", private, "other.test", 62),
    ]:
        output = openssl(*verify, *store, "-verify_hostname", host, "server.pem",
                         error=error)
        print(f"PASS {label} / {host} (expected {error or 'success'})\n{output}")


if __name__ == "__main__":
    main()
