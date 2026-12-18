# CryptoZoo

Which keys does a Linux machine trust? The answer depends on what is being verified, by which process, and in which filesystem. CryptoZoo is a collection of reproducible experiments for tracing those decisions from firmware to containerized applications.

See the [design and roadmap](DESIGN.md) for the VM model, scenario contract, and implementation sequence.

## Run the first experiment

Use Python 3.11+ and the OpenSSL 3.x command line with a working default CA store. The package names are in the [manifest](scenarios/local-ca/scenario.toml).

```sh
python3 zoo.py list
python3 zoo.py show local-ca
python3 zoo.py run local-ca
```

Expect three PASS lines. The default verifier rejects a fresh issuer (20), a verifier given the private CA accepts the same leaf, and a different hostname fails (62). The rejection diagnostics are intentional. An unexpected result exits nonzero.

This is offline certificate verification. It makes no TLS connection, installs no roots and needs no privileges. The runner removes its temporary working directory on normal exit. Run only trusted scenarios. The working directory provides no sandbox.

## Container option

The Debian image needs network access during build. The experiment can run offline.

```sh
docker build -t cryptozoo-local .
docker run --rm --network none cryptozoo-local
```

## Status

The Python runner and one OpenSSL scenario have passed a local smoke check. The Dockerfile is untested. Package installation drivers, live TLS clients, cross-container comparisons, boot and kernel probes, and VM deployment are planned. No VM or cloud account is needed for the current example.
