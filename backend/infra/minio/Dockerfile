FROM golang:1.25-alpine AS build

# Final MinIO community release: RELEASE.2025-10-15T17-29-55Z.
# Public container tags and release binaries are no longer served upstream.
WORKDIR /verify
COPY go.mod go.sum ./
RUN --mount=type=secret,id=breastcare_build_ca \
    if [ -s /run/secrets/breastcare_build_ca ]; then \
        cat /etc/ssl/certs/ca-certificates.crt /run/secrets/breastcare_build_ca > /tmp/breastcare-build-ca.pem; \
        export SSL_CERT_FILE=/tmp/breastcare-build-ca.pem; \
        trap 'rm -f /tmp/breastcare-build-ca.pem' EXIT; \
    fi; \
    export GOTOOLCHAIN=local CGO_ENABLED=0 GOMAXPROCS=2; \
    go mod download github.com/minio/minio && \
    cd "$(go list -m -f '{{.Dir}}' github.com/minio/minio)" && \
    go build -mod=readonly -trimpath -o /go/bin/minio .

FROM debian:bookworm-slim
COPY --from=build /go/bin/minio /usr/local/bin/minio
ENTRYPOINT ["/usr/local/bin/minio"]
