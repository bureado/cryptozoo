FROM golang:1.25-alpine AS build
COPY scenarios/tls-go/main.go /src/main.go
RUN CGO_ENABLED=0 go build -trimpath -o /probe /src/main.go

FROM scratch AS bare
COPY --from=build /probe /probe
USER 65532:65532
ENTRYPOINT ["/probe"]

FROM debian:trixie-slim AS debian
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates && rm -rf /var/lib/apt/lists/*
COPY --from=build /probe /probe
USER 65532:65532
ENTRYPOINT ["/probe"]

FROM gcr.io/distroless/static-debian12:nonroot AS distroless
COPY --from=build /probe /probe
ENTRYPOINT ["/probe"]
