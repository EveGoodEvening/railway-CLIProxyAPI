# Official CLIProxyAPI image: Docker spike

## Image and runtime

- Stable GitHub release: [v8.1.11](https://github.com/router-for-me/CLIProxyAPI/releases/tag/v8.1.11), published 2026-12-01; GitHub marked it neither draft nor prerelease. The [tagged publish workflow](https://github.com/router-for-me/CLIProxyAPI/blob/v8.1.11/.github/workflows/docker-image.yml) publishes `docker.io/eceasy/cli-proxy-api:v8.1.11`.
- `docker pull` and `docker buildx imagetools inspect` agreed on OCI index digest `sha256:17eeaa3cd165f5ea7898b5e0b9fefd63a3c6ee4eaa9d6b1b49a3dbf8adfc0c39`. The `linux/amd64` manifest is `sha256:cfb46270944f0df6fc85f199f0ec52af686b1e14a1ea27587724e9b44ae9f985`; an `linux/arm64` manifest was listed but not run. Runtime tests used Docker Engine 29.9.2 on `linux/amd64` and ran the image by index digest.
- Image metadata: workdir `/CLIProxyAPI`, no entrypoint, CMD `./CLIProxyAPI`, exposes `8317/tcp`, no image healthcheck. The process runs as UID/GID 0 by default. `/CLIProxyAPI` contains the executable and `config.example.yaml`, not `config.yaml`. `./CLIProxyAPI -h` identified `v8.1.11`, commit `52532d8`, built `2026-12-01T15:15:16Z` and listed `-config` and `-local-model`. Overriding CMD requires including the executable before its flags.
- Unmodified CMD with no config mount exited 1, reporting missing `/CLIProxyAPI/config.yaml`. With the default CMD and a file mounted at that path containing `server.port: 19472`, only 19472 of the three tested ports answered. With `-config /state/config.yaml` and `server.port: 8317`, the service logged `:8317` and answered there. Injecting `PORT=19471` did not create a listener on 19471 in either case. Configure the listener and align the platform's target/health-check port; do not rely on `PORT` alone to change the listener.
- With no authentication header and `Host: healthcheck.railway.app`, `GET /healthz` returned 200 `{"status":"ok"}`, `HEAD /healthz` returned 200, and `GET /health` returned 404. `GET /` returned 200 with the server banner. `GET /v1/models` returned 401 without a proxy key and 200 with `data: []` for the synthetic client key; health did not establish provider readiness.

## State and reuse

- A single writable directory bind at `/state` held `config.yaml` and `auths/`. The command selected `/state/config.yaml`; `oauth.auth-dir` selected `/state/auths`. On first startup, CLIProxyAPI wrote a generated `server.server-id` and replaced the synthetic plaintext management key with a bcrypt hash in the mounted YAML. It created `auths/kv.db` and loaded the preseeded disabled synthetic Codex record.
- A local authenticated `POST /v0/management/auth-files?name=added.json` persisted a second disabled synthetic record under `auths/`; the on-disk JSON was reserialized but contained the supplied fields. `PUT /v0/management/request-retry` persisted `7`. Neither traffic to providers nor an actual refresh was needed for these app-initiated writes.
- Graceful stop, remove, and create a **different container** from the same digest and directory bind: health returned 200; authenticated management returned retry `7` and listed both records. The persisted YAML and both auth JSON files had identical SHA-256 checksums before and after the second container ran. The seed JSON also matched its original bytes. `kv.db` creation was checked, not its contents or byte stability.
- Separate stock-CMD probe: with writable binds at `/CLIProxyAPI/config.yaml` and `/root/.cli-proxy-api`, `oauth.auth-dir: "~/.cli-proxy-api"` placed `kv.db` in the latter. The generated server ID was written through the individual config-file bind. With both management secrets absent and `disable-control-panel: true`, `/management.html`, `/v0/management/auth-files`, and `/v8/management/credentials` returned 404. This probe did not exercise management edits through the single-file bind; the persistence proof above is for a directory mount.

Not tested: real OAuth login, callback/device flow, token refresh or live provider requests; a Railway deployment, actual Railway probe, public routing/TLS or Railway volume lifecycle/permissions; `DEPLOY=cloud`; ARM runtime; any downstream template/bootstrap logic. The bind-mount result verifies upstream behavior, not a future wrapper's seeding or redeploy behavior. All auth was synthetic, containers had no external network or published ports, and the cleanup removed containers and scratch state (the public image remains cached).

## Reproduction

Run with Bash, `jq`, and a local Docker daemon. The HTTP helper uses Bash inside the image to reach container loopback without publishing a host port.

```bash
set -euo pipefail
tag=eceasy/cli-proxy-api:v8.1.11
image=eceasy/cli-proxy-api@sha256:17eeaa3cd165f5ea7898b5e0b9fefd63a3c6ee4eaa9d6b1b49a3dbf8adfc0c39
docker pull "$tag"
docker buildx imagetools inspect "$tag"
docker image inspect "$image" --format '{{json .Config}}'
docker run --rm --network none --entrypoint /bin/sh "$image" -c 'id; pwd; ls -l; ./CLIProxyAPI -h'
scratch=$(mktemp -d /tmp/cliproxy-image-spike.XXXXXXXX)
name=${scratch##*/}
trap 'docker rm -f "$name" >/dev/null 2>&1 || true; rm -rf -- "$scratch"' EXIT
mkdir -p "$scratch/state/auths"
cat > "$scratch/state/config.yaml" <<'YAML'
config-version: 8
server:
  host: ""
  port: 8317
management:
  allow-remote: false
  secret-key: spike-only-management
  disable-control-panel: true
access:
  api-keys: [spike-only-client]
oauth:
  auth-dir: /state/auths
YAML
seed='{"type":"codex","email":"seed@example.invalid","access_token":"synthetic-only","disabled":true}'
added='{"type":"codex","email":"added@example.invalid","access_token":"synthetic-only","disabled":true}'
printf '%s' "$seed" > "$scratch/state/auths/seed.json"
request() {
  docker exec "$name" /bin/bash -c '
    LC_ALL=C; port=$1; method=$2; path=$3; key=$4; body=$5
    exec 3<>/dev/tcp/127.0.0.1/$port || exit 1
    printf "%s %s HTTP/1.1\r\nHost: healthcheck.railway.app\r\nConnection: close\r\n" "$method" "$path" >&3
    if [[ -n "$key" ]]; then printf "Authorization: Bearer %s\r\n" "$key" >&3; fi
    printf "Content-Type: application/json\r\nContent-Length: %s\r\n\r\n%s" "${#body}" "$body" >&3
    cat <&3
  ' _ "$1" "$2" "$3" "${4:-}" "${5:-}" | tr -d '\r'
}
check() {
  local expected=$1 text=$2 response; shift 2
  response=$(request "$@") || return 1
  [[ $response == "HTTP/1.1 $expected "* && $response == *"$text"* ]] || { printf '%s\n' "$response"; return 1; }
  printf '%s %s %s -> %s %s\n' "$1" "$2" "$3" "$expected" "$text"
}
ready() {
  for i in {1..40}; do
    if check 200 '{"status":"ok"}' "$1" GET /healthz 2>/dev/null; then return; fi
    sleep .1
  done
  docker logs "$name"; return 1
}
start() {
  docker run -d --name "$name" --network none -e PORT=19471 \
    --mount "type=bind,src=$scratch/state,dst=/state" "$image" \
    /CLIProxyAPI/CLIProxyAPI -config /state/config.yaml -local-model
  ready 8317
}
stop() { docker stop "$name" >/dev/null; docker rm "$name" >/dev/null; }
closed() {
  if request "$1" GET /healthz >/dev/null 2>&1; then echo "unexpected listener on $1"; return 1; fi
}
admin=spike-only-management
start
check 200 '' 8317 HEAD /healthz
check 404 '' 8317 GET /health
check 200 'CLI Proxy API Server' 8317 GET /
check 401 '' 8317 GET /v1/models
check 200 '"data":[]' 8317 GET /v1/models spike-only-client
closed 19471
check 401 '' 8317 GET /v0/management/auth-files
check 200 '"name":"seed.json"' 8317 GET /v0/management/auth-files "$admin"
grep -E 'server-id: [0-9a-f-]{36}|secret-key: \$2[aby]\$' "$scratch/state/config.yaml"
test -f "$scratch/state/auths/kv.db"
check 200 '"status":"ok"' 8317 POST '/v0/management/auth-files?name=added.json' "$admin" "$added"
jq -e --argjson added "$added" '. == $added' "$scratch/state/auths/added.json"
check 200 '"status":"ok"' 8317 PUT /v0/management/request-retry "$admin" '{"value":7}'
check 200 '"request-retry":7' 8317 GET /v0/management/request-retry "$admin"
check 200 '"name":"added.json"' 8317 GET /v0/management/auth-files "$admin"
stop
printf '%s' "$seed" | cmp - "$scratch/state/auths/seed.json"
(cd "$scratch/state" && sha256sum config.yaml auths/*.json) > "$scratch/written.sha256"
start
check 200 '"request-retry":7' 8317 GET /v0/management/request-retry "$admin"
check 200 '"name":"seed.json"' 8317 GET /v0/management/auth-files "$admin"
check 200 '"name":"added.json"' 8317 GET /v0/management/auth-files "$admin"
stop
(cd "$scratch/state" && sha256sum -c "$scratch/written.sha256")

sed 's/port: 8317/port: 19472/' "$scratch/state/config.yaml" > "$scratch/default.yaml"
docker run -d --name "$name" --network none -e PORT=19471 \
  --mount "type=bind,src=$scratch/state,dst=/state" \
  --mount "type=bind,src=$scratch/default.yaml,dst=/CLIProxyAPI/config.yaml" "$image"
ready 19472
closed 8317
closed 19471
stop
status=0
docker run --rm --network none "$image" || status=$?
[[ $status == 1 ]]

mkdir "$scratch/default-auths"
sed '/server-id:\|secret-key:/d; s@/state/auths@~/.cli-proxy-api@' "$scratch/default.yaml" > "$scratch/minimal.yaml"
docker run -d --name "$name" --network none \
  --mount "type=bind,src=$scratch/minimal.yaml,dst=/CLIProxyAPI/config.yaml" \
  --mount "type=bind,src=$scratch/default-auths,dst=/root/.cli-proxy-api" "$image"
ready 19472
check 404 '' 19472 GET /management.html
check 404 '' 19472 GET /v0/management/auth-files
check 404 '' 19472 GET /v8/management/credentials
test -f "$scratch/default-auths/kv.db"
grep -E 'server-id: [0-9a-f-]{36}' "$scratch/minimal.yaml"
stop
```
