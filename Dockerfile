FROM debian:trixie-slim
RUN apt-get update && apt-get install -y --no-install-recommends python3 openssl ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /opt/cryptozoo
COPY zoo.py fixtures.py .
COPY scenarios/local-ca/ scenarios/local-ca/
USER 65534:65534
ENTRYPOINT ["python3", "zoo.py"]
CMD ["run", "local-ca"]
