# syntax=docker/dockerfile:1.6
FROM golang:1.26.10-bookworm@sha256:5de7c99eb78ca5e515a4c340235d0955ec5964a5071c492c15503d7c267da473 AS build

WORKDIR /src
ADD --checksum=sha256:87a0fd13e476ac592cee310aad0cc2a46b1e9b685b8bfc90fba66cbb38dfb868 https://codeload.github.com/router-for-me/CLIProxyAPI/tar.gz/52532d8f3d082d21360a192c6d76c8783847de97 /tmp/upstream.tar.gz
RUN tar -xzf /tmp/upstream.tar.gz --strip-components=1
COPY docker/require-client-auth.patch /tmp/
RUN --mount=type=cache,target=/go/pkg/mod --mount=type=cache,target=/root/.cache/go-build \
    git apply /tmp/require-client-auth.patch \
    && CGO_ENABLED=1 go build -mod=readonly -p 2 -buildvcs=false \
        -ldflags='-s -w -X main.Version=v8.1.11 -X main.Commit=52532d8' \
        -o /tmp/CLIProxyAPI ./cmd/server

FROM eceasy/cli-proxy-api:v8.1.11@sha256:17eeaa3cd165f5ea7898b5e0b9fefd63a3c6ee4eaa9d6b1b49a3dbf8adfc0c39

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 python3-yaml \
    && rm -rf /var/lib/apt/lists/*
COPY --from=build /tmp/CLIProxyAPI /CLIProxyAPI/CLIProxyAPI
COPY --from=build /src/LICENSE /usr/local/share/doc/cliproxyapi/LICENSE
ADD --chmod=0644 --checksum=sha256:6021c019954d8c6ae8071740f81e9a7591e0cd946ed38f8cc546885e743d4516 https://github.com/router-for-me/Cli-Proxy-API-Management-Center/releases/download/v1.29.3/management.html /CLIProxyAPI/static/management.html
ADD --chmod=0644 --checksum=sha256:48fc0d19e5d0918e7e2a7df2deed33b167d9aad1aebb07891a32a8e6f71f80ee https://raw.githubusercontent.com/router-for-me/Cli-Proxy-API-Management-Center/7e7f17f4953224cbd54953e0b6d1899f8a96bc0a/LICENSE /usr/local/share/doc/cliproxyapi-management/LICENSE
COPY docker/bootstrap.py /usr/local/lib/cliproxy/bootstrap.py

ENV PORT=8317 MANAGEMENT_STATIC_PATH=/CLIProxyAPI/static
ENTRYPOINT ["python3", "/usr/local/lib/cliproxy/bootstrap.py"]
CMD []
