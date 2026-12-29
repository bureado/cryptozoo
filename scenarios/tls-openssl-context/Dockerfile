FROM debian:trixie-slim
RUN apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev libssl-dev openssl ca-certificates python3 && rm -rf /var/lib/apt/lists/*
WORKDIR /opt/cryptozoo
COPY zoo.py fixtures.py tls_fixture.py ./
COPY scenarios/tls-openssl-context/ scenarios/tls-openssl-context/
USER 65534:65534
ENTRYPOINT ["python3", "zoo.py", "run", "tls-openssl-context"]
