# CryptoZoo design and roadmap

## The question behind each exhibit

On a single Linux container host, **which component made a cryptographic decision, what inputs did it see, and what change would alter the outcome?** Build a cabinet of small, repeatable experiments where a visitor can answer that question with evidence. A successful HTTPS download alone says little about who authenticated the downloaded package or which key authorized an image.

The reference environment is a disposable VM running Debian testing/unstable or Fedora, optionally on IaaS. It runs native services, applications with bundled dependencies and containers with separate PID and mount namespaces. Containers normally share the running kernel. An image can supply a different userspace, a bind mount can replace part of that image, and a process can select its own trust inputs. Record all three layers. Treat firmware and boot state as properties of the VM.

## Design criteria

- **Vary one input at a time.** Reuse the same endpoint, identity and artifact across clients. Pair acceptance with a specific expected rejection. Distinguish a missing executable, unavailable feature, clock error or unreachable peer from a policy decision.
- **Identify the consumer.** Record the operation, process, namespace IDs, root filesystem or image digest, loaded implementation and version, configuration, trust source and result. Separate a configured path from an observed file read. Report unknowns explicitly. Static linkage alone does not establish where roots came from.
- **Separate kinds of trust.** A TLS CA, repository signing key, firmware authorization database, kernel keyring, image policy and secret store have different roles. Trace each decision independently. Record key identifiers and public fingerprints. Keep secret values out of reports.
- **Use synthetic fixtures.** Create short-lived keys, chains, packages, images and payloads per run. Keep private material in a restricted workspace, copy only public anchors to clients, and avoid baking secrets into image layers. Make shared fixtures explicit so comparisons use identical inputs.
- **Bound effects.** Default to unprivileged, offline work. Declare network, runtime, capabilities, reboot and persistent mutations before execution. Prefer per-process overrides and disposable images. For host changes, inventory first, track owned resources, verify cleanup and retain a VM snapshot for recovery.
- **Keep exhibits independent.** A missing TPM, EFI variable interface, runtime or kernel feature should skip its dependents with a reason. Keep other experiments runnable. Capture exact versions and image digests for replay on moving distributions.

## Implementation choices

Start with **Python 3.11+** for orchestration. The standard library handles TOML, files, subprocesses and JSON. Use argument arrays, finite timeouts and checked outcomes. Keep shell snippets small and local to scenarios that need them. Prefer distribution tools installed by APT or DNF so their build choices and configuration remain visible.

Use **Go** for a native TLS client and later a self-contained probe where installing Python would change the image. Use C for explicit OpenSSL library contexts, providers and socket options. Use Rust and Python applications when their dependency choices are part of the experiment. Build these with scenario-specific recipes. Avoid a universal base image that makes every exhibit inherit the same libraries.

Start deployment with cloud-init for initial access and Ansible over SSH for repeatable host preparation. Keep the runner usable directly on an existing VM. Add Terraform only when provider-specific VM creation, firmware settings or networking need to be reproduced. Keep cloud credentials on the controller. Configuration management can prepare the machine while the scenario owns its temporary state.

## Scenario contract

Today the directory name under `scenarios/` is the ID. Copy [local-ca](scenarios/local-ca/) to start an exhibit. Version 1 uses `scenario.toml` for purpose, prerequisites, expected evidence, scope and optional package hints by manager. The runner checks the version, purpose, requires and evidence lists and presence of `run.py`. Package hints are informational. Discovery reads metadata without importing exhibit code.

The runner launches `run.py` in a fresh temporary directory and propagates its exit status. Resolve bundled sources relative to `__file__`. Write generated inputs in the working directory, print observations and exit zero only when expected outcomes match. The current runner trusts repository code and inherits the caller's environment.

Next, extend the manifest with typed prerequisites and ordered steps for **prepare → build → exercise → observe → clean up**. Reference local recipes, Dockerfiles and named fixtures. Add a plan command that resolves dependencies and prints actions before mutation. Keep cleanup in a finally block and provide recovery instructions for interrupted runs. Store sanitized evidence outside the disposable workspace.

### Run lifecycle

[run_scenario](zoo.py) gives every invocation a fresh opaque `ZOO_RUN_ID` and the directory ID as `ZOO_SCENARIO`. A trusted Python caller can pass `observe(run)`, a context manager entered before child launch and exited before workspace deletion. It sees the child return code on completion or an exception if launch fails. The CLI uses a no-op. The runner does not capture output or persist results. The workspace can contain private keys and credentials.

Existing scenarios need no edits. Keep the manifest's `evidence` list descriptive. For new checks, keep expected and observed values available separately before printing them. A future per-check reporter could consume those values at shared helpers such as [Probe.check](go_probe.py). A process exit code alone cannot recover individual checks or distinguish every failure cause.

### Deferred research on results and instrumentation

- [ ] **Results and inventory.** Compare JUnit XML, SARIF and CycloneDX CBOM against real examples. Try representing an expected certificate rejection, an unavailable tool and the same executable with different root pools. Decide whether separate exports are useful before choosing any serialization, including JSON Lines.
- [ ] **Runtime instrumentation.** Evaluate existing tools for process, file, library and network observations. Test startup timing, overhead, privileges, and attribution across namespaces and Docker daemon launches. A runner hook alone does not correlate container processes. Compare externally observed events with application-reported TLS parameters.
- [ ] **Correlation and privacy.** Use run IDs to relate optional observations to results. Distinguish declared settings, application reports and independently observed activity. Decide how to represent missing coverage and how to allowlist fields before retaining anything. Avoid raw environment dumps, unrestricted command lines and workspace copies.

## First end-to-end comparison

The implemented baseline generates an EC CA and server certificate, then checks issuer and DNS identity with the OpenSSL CLI. It exercises neither a handshake nor kernel TLS. The tls-trust scenario serves that leaf to Python and curl on loopback, optionally sharing the network with a disposable Fedora container. The tls-reload scenario isolates the unrelated-bundle and context lifetime controls in memory. The corresponding container override remains planned. Both clients map the certificate name to loopback directly. Keep the issuer out of the server's transmitted chain.

| Client view | Change | Expected observation |
| --- | --- | --- |
| Host defaults | None | Unknown issuer |
| Host process | Supply the fixture CA explicitly | Connection succeeds for the correct name |
| Stock container | Same server and default client | Unknown issuer |
| Derived container | Add public CA and rebuild distro bundle | Default bundle consumer succeeds |
| Same derived container | Select a separate, unrelated CA bundle | Unknown issuer |
| Original host | Repeat unchanged | Still rejects the issuer |

Record peer and bundle fingerprints. Repeat with a wrong name to separate identity checks from chain building. Use a fresh process per trial before investigating cached roots. Check application-level results independently of handshake success.

## Delivery sequence

### 1. Local runner and fixtures

- [x] Discover, describe and execute a scenario. Generate an ephemeral chain and check both positive and negative results.
- [x] Supply a Debian Dockerfile for the baseline.
- [x] Centralize the [run lifecycle](#run-lifecycle). Keep [reporting and instrumentation research](#deferred-research-on-results-and-instrumentation) deferred.
- [ ] Extract reusable CA, intermediate, leaf and unrelated-root fixtures. Add timeout and cleanup tests and malformed manifest cases.
- [ ] Add read-only platform discovery and APT/DNF drivers with separate plan and install actions. Resolve package availability on each target release. Validate the baseline on Debian and Fedora images.

### 2. TLS and application composition

- [x] Compare Python ssl and curl on the host and in Fedora before and after rebuilding container trust. Report curl’s backend.
- [x] Compare retained and fresh Python SSL contexts across CA bundle additions and removals.
- [x] [tls-openssl-context](scenarios/tls-openssl-context/) compares SSL_CTX trust stores, a named TLS profile, explicit provider loading in a separate OSSL_LIB_CTX and cipher suite selection within one C process.
- [ ] Add the container unrelated-bundle trial, libcurl and GnuTLS. Investigate the scope of system_default profiles across newly created library contexts separately from explicit named profiles.
- [x] [tls-go](scenarios/tls-go/) compares Go system, augmented and explicit pools with hostname and issuer controls.
- [ ] Compare Rust rustls with native and bundled roots and Python ssl with application-supplied bundles. Inspect Python cryptography's linked implementation separately. Compare packaged and vendored builds including AWS-LC, BoringSSL and mbedTLS where feasible.
- [x] [distroless-trust](scenarios/distroless-trust/) compares the same Go binary across scratch, Debian and distroless with a read-only CA mount. The probe reports its own digest, Go version, pool subject count and TLS outcome without requiring a shell.
- [ ] Compare rebuilt image bundles using update-ca-certificates on Debian and update-ca-trust on Fedora.
- [ ] Add nginx and lighttpd endpoints. Compare ordinary userspace TLS with kTLS on a capable kernel. Record negotiated protocol and cipher, socket-level TX/RX setup and kernel TLS counters. A configured option alone cannot establish offload.

### 3. Independent signatures and secrets

- [x] [release-signature](scenarios/release-signature/) verifies identical synthetic metadata against scoped gpgv keyrings and distinguishes missing signer keys from changed content.
- [x] [cms-envelope](scenarios/cms-envelope/) checks authenticated envelope recovery, wrong-recipient failure and tag rejection. Treat decrypted output as untrusted until the command succeeds.
- [x] [credential-scope](scenarios/credential-scope/) checks lookup and removal across two synthetic credential directories. Follow up with real systemd units on a VM.

- [x] [apt-https](scenarios/apt-https/) uses real APT over loopback HTTPS to distinguish an untrusted server, an unauthorized InRelease signer and a package hash mismatch.
- [x] [dnf-https](scenarios/dnf-https/) varies transport CA trust, metadata signer and RPM signer with DNF5 test transactions in an offline Fedora container. Both package scenarios share [the loopback mirror](mirror.py).
- [x] [oci-notation](scenarios/oci-notation/) tests repository-scoped X.509 subject policy independently of registry TLS.
- [x] [oci-cosign](scenarios/oci-cosign/) repeats the digest and tag controls with local keys and no transparency services.
- [ ] Add minisign for standalone files. Keep keyless signing separate until a suitable OIDC environment is available.
- [ ] Compare session and user kernel keyrings, a private Secret Service session via libsecret and systemd credentials. Record visibility, lifetime and retrieval outcomes using disposable secrets. Keep restricted kernel trust keyrings separate.
- [ ] Add age file encryption and an application that transports an encrypted envelope over TLS. Identify which recipient can open each layer. Later add an Oblivious HTTP relay and gateway with distinct observations.

### 4. VM-only integration

- [ ] Provision one disposable Debian and one Fedora VM over SSH. Inventory kernel configuration, firmware mode, Secure Boot state, lockdown, keyring access and runtime. Record unsupported combinations and verify a second preparation run is idempotent.
- [ ] Trace UEFI Boot Services image authorization, db/dbx, shim and MOK policy, GRUB and kernel verification where present. Distinguish observed boot logs from inferred decisions. Use dedicated test firmware state for enrollment experiments.
- [ ] Inventory accessible platform, built-in and secondary trusted keyrings. Inspect appended module PKCS#7 signatures and compare signed test module outcomes under the observed enforcement policy. Test CMS/PKCS#7 consumers separately. Never assume arbitrary keys can be inserted into restricted rings.
- [ ] Run the full composition matrix, including kTLS, on the same boot. Check cleanup against the initial inventory and repeat from a fresh snapshot.

A milestone is ready when its examples state the question, prerequisites, expected controls, evidence and recovery steps, and a second run can reproduce the conclusions. Until VM access is available, keep validation local, bounded and unprivileged or inside disposable containers.
