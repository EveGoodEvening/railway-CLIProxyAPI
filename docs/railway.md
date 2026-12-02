# Railway deployment reference

English · [简体中文](railway.zh-CN.md)

For initial setup, use the [service settings in the README](../README.md#manual-deployment). This guide covers startup troubleshooting, access checks, and turning the same settings into a template.

## Startup and persistent storage

- **First startup:** `/data` must be a writable persistent volume. The service uses `PROXY_API_KEY` to create `/data/config.yaml` only when the volume has no config or existing credentials. The seed must contain at least 32 printable ASCII characters without whitespace and cannot be an example value. Use `openssl rand -hex 32`.
- **Redeploy:** The config on the volume takes precedence over the seed in Variables. `config.yaml` (`0600`) holds client keys and the upstream-generated `server.server-id`; `auths/` (`0700`) holds OAuth files, `kv.db`, and other state. Deployments sharing a volume cannot overlap, so a redeploy causes brief downtime.
- **Startup failure:** Check that the volume is mounted at `/data`, not `/CLIProxyAPI`, and that `PORT` matches `server.port`. A missing volume, a read-only volume, a memory-backed filesystem, nested mounts, or invalid config prevent startup. The volume is unavailable during build and pre-deploy. If credentials exist but the config is missing, [restore the matching backup](recovery.md#restore-from-a-snapshot); do not delete the volume or files to force initialization.

Do not set `MANAGEMENT_PASSWORD` or `REMOTE_MANAGEMENT_KEY`, or select alternate storage with `HOME_JWT`, `PGSTORE_DSN`, `GITSTORE_GIT_URL`, or `OBJECTSTORE_ENDPOINT` (including lowercase aliases recognized upstream). The startup checks reject `/CLIProxyAPI/.env`.

Railway provides `RAILWAY_VOLUME_MOUNT_PATH` and `RAILWAY_PUBLIC_DOMAIN`; do not set them manually. `PUBLIC_URL` and cross-service references are not needed. Keep keys and OAuth files out of the repository, build arguments, command-line arguments, and logs.

## Check access

Railway terminates public HTTPS and forwards HTTP to the container. `GET /healthz` and `HEAD /healthz` require no key. A `200` means the proxy is listening, not that providers can serve inference. This is a deployment probe, not continuous monitoring.

Choose **one** address in your local Bash session:

- Public deployment: Set `domain` to the domain shown in **Networking**, without a protocol or path, then set `base_url="https://$domain"`.
- Private maintenance: [Open a loopback tunnel](recovery.md#verify-privately-and-restore-public-access), then set `base_url=http://127.0.0.1:18880`. Do not enable public access for the check.

These commands print only status codes. Keys are not echoed as you type. Do not enable `set -x` or `curl -v`.

```bash
set +x
proxy_status() {
  local path=$1
  shift
  curl -q --noproxy 127.0.0.1 -sS -o /dev/null -w '%{http_code}\n' "$@" "$base_url$path"
}
check_key() {
  local key
  read -r -s -p "$1: " key || return 1
  printf '\n' >&2
  printf 'Authorization: Bearer %s\n' "$key" | proxy_status /v1/models --header @-
}
proxy_status /healthz           # 200
proxy_status /v1/models          # 401: no client key
proxy_status /v1/ws              # 401: AI Studio WebSocket also requires a key
for path in /v8/management/config /v0/management/config /management.html; do
  proxy_status "$path"           # All three return 404
done
check_key 'Current client key'   # 200
```

An incorrect key should return `401`. After rotation or recovery, run `check_key 'Revoked client key'` once for **each revoked key**; all should return `401`. To confirm provider availability, call a model with an account you are authorized to use.

## Create a Railway template

1. Open [Templates → New Template](https://docs.railway.com/templates/create) in an authorized workspace and add just one GitHub service. Use the actual published repository URL for Source Repo. For a nondefault branch, use `/tree/<branch>`.
2. Use the [service settings table](../README.md#manual-deployment) to fill out **Variables** and **Settings**, then right-click the service and choose **Attach Volume**. The only difference is `PROXY_API_KEY`: set its value to `${{secret(64, "abcdef0123456789")}}` and describe it as the client proxy key for first startup. Do not copy this expression into a manual deployment.
3. Check the HTTP Target Port, health check timeout, retry count, and volume mount. Include only the secret-generation expression, not a real key or exported state, then select **Create Template**.
4. Before sharing, deploy from the URL Railway returns. Check the settings, generated HTTPS domain, health probe, proxy authorization, private SSH, and persistence after redeploying with the same volume. Deploy a second fresh instance and confirm the two proxy keys differ without recording their values. Share only the actual Railway URL. Marketplace publication is a separate step.

## Verify locally

Run `make verify` from the repository root. It runs `make check` (Python syntax), `make build` (pinned image), then `make test` (image deployment tests). You need Python 3.11+, Make, and a local Linux Docker Engine with BuildKit. Keep the checkout on a non-tmpfs filesystem. KV tests also need Go 1.25+ and download pinned bbolt v1.5.0 on first use.

Tests use only synthetic credentials. They cover HTTP, startup failures, private import and rotation, and persistence of config and a logical bbolt record after container recreation on the same volume. Proxy tests publish a random port on the host's loopback interface only. Management writes and config preflight run in containers with no external network or published ports. Passing locally does not verify Railway deployment or SSH, real OAuth refresh, or model inference.
