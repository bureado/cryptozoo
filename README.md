# CryptoZoo

Which keys does a Linux machine trust? The answer depends on what is being verified, by which process, and in which filesystem. CryptoZoo is a collection of reproducible experiments for tracing those decisions from firmware to containerized applications.

See the [design and roadmap](DESIGN.md) for the VM model, scenario contract, and implementation sequence. The [research backlog](DESIGN.md#deferred-research-on-results-and-instrumentation) tracks possible result formats and runtime instrumentation.

## Run the first experiment

Use Python 3.11+ and the OpenSSL 3.x command line with a working default CA store. The package names are in the [manifest](scenarios/local-ca/scenario.toml).

```sh
python3 zoo.py list
python3 zoo.py show local-ca
python3 zoo.py run local-ca
```

Expect three PASS lines. The default verifier rejects a fresh issuer (20), a verifier given the private CA accepts the same leaf, and a different hostname fails (62). The rejection diagnostics are intentional. An unexpected result exits nonzero.

This is offline certificate verification. It makes no TLS connection, installs no roots and needs no privileges. The runner removes its temporary working directory on normal exit. Run only trusted scenarios. The working directory provides no sandbox.

## Debian container for local-ca

The Debian image needs network access during build. The experiment can run offline.

```sh
docker build -t cryptozoo-local .
docker run --rm --network none cryptozoo-local
```

## Compare live HTTPS trust

Run the [tls-trust scenario](scenarios/tls-trust/scenario.toml) with Python ssl and an OpenSSL-backed curl. Both clients connect directly to the same ephemeral IPv4 loopback listener. No DNS setup is needed.

```sh
python3 zoo.py run tls-trust
```

Both clients must reject the unknown issuer, retrieve the expected body with an explicit CA, then reject the wrong hostname. Python also checks the peer certificate fingerprint. The numbers 20 and 62 are Python's OpenSSL verification codes. curl reports exit 60 for both failures and the scenario checks its English diagnostics.

To see the stores diverge, use a local Linux Docker engine with host networking and the supplied Fedora client image. The build needs the base image cached or available for download.

```sh
docker build -t cryptozoo-tls-client scenarios/tls-trust
ZOO_TLS_IMAGE=cryptozoo-tls-client python3 zoo.py run tls-trust
```

The container shares the host network so both clients reach the same server. It receives only the public CA over stdin. After repeating the controls, it runs `update-ca-trust extract` as container root. Both container clients should now succeed with defaults while the host still rejects the issuer. Docker removes the container and its modified store on exit. Use only a trusted client image. Without the environment variable the runner explicitly skips Docker.

## Does replacing a CA bundle change a running client?

```sh
python3 zoo.py run tls-reload
```

This scenario runs six fresh TLS handshakes in memory. It sets `SSL_CERT_FILE` and an empty `SSL_CERT_DIR` only in the scenario process. The original Python SSL context keeps rejecting the server after its CA is added. A new context accepts it, while an explicit unrelated bundle still fails. After removal, the accepting context continues to trust the server and a fresh context rejects it. This tests file-loaded roots, not lazy directory lookups or session resumption.

## Signatures and secrets

Run each offline experiment independently. Use `python3 zoo.py show NAME` for package hints. No test installs keys into host trust stores. Generated private keys and credential files live in the temporary workspace, and the checks never print secret values.

| Command | What to look for |
| --- | --- |
| `python3 zoo.py run release-signature` | Two OpenPGP signers sign identical synthetic Release metadata. Each scoped keyring accepts its own signer. The archive ring reports `NO_PUBKEY` for the vendor and `BADSIG` after the archive content changes. |
| `python3 zoo.py run cms-envelope` | OpenSSL encrypts a random payload for one recipient using CMS and AES-256-GCM. Only the intended recipient recovers the exact bytes. A modified authentication tag also fails. |
| `python3 zoo.py run credential-scope` | Two directories supply different values under the same name. Removing one leaves the other available to `systemd-creds cat`. |

GnuPG needs a local agent socket. The runner uses a temporary GnuPG home and stops its agent on exit. The signature experiment invokes gpgv directly and does not run a package manager. The CMS experiment uses explicit recipient certificates and does not authenticate a sender. The credential experiment models lookup with `CREDENTIALS_DIRECTORY` under one user. It tests neither service isolation nor encryption at rest.

## Signed APT repository over HTTPS

Run `python3 zoo.py run apt-https` as an ordinary user on an APT host. See the [package prerequisites](scenarios/apt-https/scenario.toml). This builds a real flat repository on IPv4 loopback with one empty .deb, a Packages index and a clear-signed InRelease. No upstream mirror, external network or package installation is needed.

| Change | Expected APT evidence |
| --- | --- |
| Leave the server CA unknown | TLS verification fails before any HTTP request |
| Trust the CA but sign with the vendor key | HTTP 200 for InRelease, then Signed-By rejects the signer |
| Sign the same metadata with the archive key | APT verifies the index and downloads the exact package |
| Change one package byte without updating the index | A second download fails with a hash mismatch |

Each update uses a fresh source list, state, cache and configuration. The last download deliberately reuses the authenticated index. Only public repository files are served. The temporary CA and signing keys stay outside the document root. The runner removes the workspace on exit.

## Signed DNF repository over HTTPS

Build the [Fedora image](scenarios/dnf-https/Dockerfile) from the repository root. The build downloads tools. The experiment runs offline, using only the container's loopback interface.

```sh
docker build -t cryptozoo-dnf -f scenarios/dnf-https/Dockerfile .
docker run --rm --network none cryptozoo-dnf
```

The image runs `python3 zoo.py run dnf-https` as container root. DNF5 uses a fresh install root per trial and `tsflags=test` to import keys and check the transaction without installing the payload. Only the archive key is offered to DNF. Both `repo_gpgcheck` and `gpgcheck` are enabled.

| Trial | Expected evidence |
| --- | --- |
| Unknown CA | TLS fails before any HTTP request |
| Vendor signs repomd.xml | DNF fetches the detached signature and rejects it before downloading the RPM |
| Archive signs metadata covering a vendor-signed RPM | DNF fetches the RPM and rejects its signing key |
| Archive signs both | The test transaction succeeds |

The third trial indexes the vendor-signed RPM **after signing it**, so the authenticated checksum matches. This isolates RPM signer policy from download integrity. The mirror serves only RPMs and repository metadata. The client receives its CA and public signing key separately.

Tested with Fedora 45, DNF5 5.4.10 and RPM 6.1. The image tracks Fedora latest and the checks inspect English diagnostics, which may change across versions.

## OCI signatures with Notation and Cosign

Build once for Linux amd64. The build downloads checksum-pinned Notation 1.3.2 and Cosign 3.1.7. Each run starts its own Distribution registry with a fresh TLS CA and temporary signing keys. Map the test name to loopback because Notation 1.3.2 treats localhost as a plain HTTP registry.

```sh
docker build -t cryptozoo-oci -f Dockerfile.oci .
docker run --rm --network none --add-host registry.test:127.0.0.1 cryptozoo-oci oci-notation
docker run --rm --network none --add-host registry.test:127.0.0.1 cryptozoo-oci oci-cosign
```

- [Notation](scenarios/oci-notation/run.py) uses a separate signing CA. Both signers chain to it, but the strict repository policy authorizes only the archive certificate subject.
- [Cosign](scenarios/oci-cosign/run.py) verifies with the archive public key. This local-key experiment omits transparency log uploads and verification. It makes no claims about public logging or OIDC identity. Some offline flags are deprecated in the pinned CLI.

The [shared fixture](oci.py) pushes a zero-layer OCI image and checks the registry digest against the local manifest. Each scenario expects five PASS lines.

1. The verifier rejects the registry's unknown TLS issuer.
2. With the registry CA supplied through SSL_CERT_FILE, the unsigned image still fails.
3. A vendor signature alone fails the archive policy.
4. Adding the archive signature makes both the digest and the current tag verifiable.
5. Reassigning the tag to a new unsigned manifest breaks tag verification. The original digest still verifies.

## One Go executable, four filesystems

On Linux with Go 1.21+ installed, run `python3 zoo.py run tls-go`. The runner builds the [standard-library client](scenarios/tls-go/main.go) with CGO disabled. Each trial starts a new process. The default pool rejects the server, an augmented pool and an explicit one-root pool accept it, a wrong hostname fails, and the original defaults still reject it.

To use the same compiler output on the host and in three images, run these commands from the repository root with a local Linux Docker engine. No host Go installation is needed. The builds require network access.

```sh
for target in bare debian distroless; do
  docker build -f Dockerfile.go --target "$target" -t "cryptozoo-go-$target" .
done
out=$(mktemp -d)
docker build -f Dockerfile.go --target bare --output "type=local,dest=$out" .
ZOO_GO_PROBE="$out/probe" python3 zoo.py run tls-go
python3 zoo.py run distroless-trust
```

The exported executable stays in `$out`. The [container comparison](scenarios/distroless-trust/run.py) uses non-root, read-only containers with host networking to reach the same loopback endpoint. Only the public CA is mounted. No shell or inspection tools are needed inside the images.

| Client configuration | scratch | Debian with ca-certificates | Distroless static |
| --- | --- | --- | --- |
| Image defaults | Empty pool, rejects | Populated pool, rejects | Populated pool, rejects |
| Mounted CA selected via SSL_CERT_FILE and an empty SSL_CERT_DIR | Accepts | Accepts | Accepts |
| Same mount, application selects an empty pool | Rejects | Rejects | Rejects |
| Explicit CA from stdin, no mount | Accepts | Accepts | Accepts |

Compare the printed SHA-256 digests across runs. The runner enforces identical executable bytes within each scenario and checks the peer fingerprint on success. Subject counts describe the pool Go loaded. They do not identify individual roots or show which files were opened. The two scenarios generate separate server fixtures.

## Multiple OpenSSL contexts in one C process

Run `python3 zoo.py run tls-openssl-context` with the [listed build dependencies](scenarios/tls-openssl-context/scenario.toml), or build the Debian example from the repository root.

```sh
docker build -t cryptozoo-context -f scenarios/tls-openssl-context/Dockerfile .
docker run --rm --network none cryptozoo-context
```

The [C client](scenarios/tls-openssl-context/client.c) links against the distribution's libssl and libcrypto. A single PID performs ten checks against one loopback server. Each successful handshake must match the generated leaf fingerprint.

| Change | Expected observation |
| --- | --- |
| Use default verification paths, then a private CA on a separate SSL_CTX | Unknown issuer, then TLS 1.3 success. A wrong DNS name still fails. |
| Load a [named configuration](scenarios/tls-openssl-context/context.cnf) in a dedicated OSSL_LIB_CTX and apply it to one SSL_CTX | That client negotiates TLS 1.2. Fresh and existing default clients still negotiate TLS 1.3. |
| Load only the null provider in another library context | SHA-256 fetch fails there while the process default can still fetch it. Explicitly loading the default provider restores the local fetch and permits a verified handshake. |
| Select a single TLS 1.3 cipher suite | The client negotiates TLS_AES_128_GCM_SHA256. The original trust store still rejects the issuer. |

The provider check tests algorithm availability separately from TLS negotiation. The experiment requires both protocol versions and the selected suite to be permitted. It never edits system configuration or installs a CA. A host policy that excludes one of these options can produce a different outcome and fail the check.

## Status

Thirteen scenarios have passed local checks, including the optional Fedora HTTPS client. The Debian baseline Dockerfile remains untested. Package installation drivers, additional TLS backends, boot and kernel probes, and VM deployment are planned.
