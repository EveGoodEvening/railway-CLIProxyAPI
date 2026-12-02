# Railway deployment reference

English · [简体中文](railway.zh-CN.md)

For initial setup, use the [service settings in the README](../README.md#manual-deployment). This guide covers startup troubleshooting, access checks, and turning the same settings into a template.

## Startup and persistent storage

- **First startup:** `/data` must be a writable persistent volume. When the volume has no config or existing credentials, the service uses `ADMIN_KEY` to enable the Web dashboard and leaves the client key list empty. The admin seed must be 32–72 printable ASCII characters without spaces. Use `openssl rand -hex 32` or the template's generated value.
- **Redeploy:** The saved Admin Key hash, client keys and `server.server-id` are in `config.yaml` (`0600`); `auths/` (`0700`) holds provider OAuth files, `kv.db`, and other state. Changing or removing the seed does not change the saved keys. Deployments sharing a volume cannot overlap, so a redeploy causes brief downtime.
- **Startup failure:** Check that the volume is mounted at `/data`, not `/CLIProxyAPI`, and that `PORT` matches `server.port`. A missing volume, a read-only volume, a memory-backed filesystem, nested mounts, or invalid config prevent startup. If credentials exist but the config is missing, [restore the matching backup](recovery.md#restore-from-a-snapshot); do not delete the volume or files to force initialization.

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
  local path=$1 key
  read -r -s -p "$2: " key || return 1
  printf '\n' >&2
  printf 'Authorization: Bearer %s\n' "$key" | proxy_status "$path" --header @-
}
proxy_status /healthz           # 200
proxy_status /v1/models          # 401: no client key
proxy_status /v1/ws              # 401: AI Studio WebSocket also requires a key
proxy_status /management.html                # 200: serves the dashboard login page
proxy_status /v8/management/config           # 401: no Admin Key
check_key /v8/management/config 'Admin Key'   # 200: management login works
check_key /v1/models 'Current client key'     # 200 after you create a client key
```

An incorrect key should return `401`. After rotation or recovery, check each revoked key once against its corresponding endpoint; all should return `401`. If you kept management disabled on a previous deployment, both dashboard and management endpoints return `404` until you [enable them explicitly](credentials.md#change-the-admin-key). Test a model call separately to confirm provider availability.

## Create a Railway template

1. Open [Templates → New Template](https://docs.railway.com/templates/create) in an authorized workspace and add just one GitHub service. Use the actual published repository URL for Source Repo. For a nondefault branch, use `/tree/<branch>`.
2. In **Variables**, add `ADMIN_KEY` with default `${{secret(64, "abcdef0123456789")}}`, label it “Initial Web Admin Key”, and leave it editable so deployers can use their own key. Do not add a client-key variable. Use the other [README settings](../README.md#manual-deployment) as written, including the `/data` volume.
3. To update the existing hosted template, edit that template in **Workspace → Templates**, replace the old `PROXY_API_KEY` variable with `ADMIN_KEY` and save. Commit and publish the matching repository version before testing the hosted template; editing the repository does not change the template's variables.
4. Before sharing, deploy from Railway's template URL. Confirm the dashboard accepts the generated key, the proxy returns `401` until a client key is added, and keys survive a redeploy with the same volume. Deploy a second fresh instance with a custom Admin Key and verify that it can log in. Do not record actual key values in template content or logs.

## Verify locally

Run `make verify` from the repository root. It runs `make check` (Python syntax), `make build` (pinned CLIProxyAPI source and dashboard), then `make test` (image deployment tests). You need Python 3.11+, Make, and a local Linux Docker Engine with BuildKit. Keep the checkout on a non-tmpfs filesystem. KV tests also need Go 1.25+ and download pinned bbolt v1.5.0 on first use.

Tests use only synthetic credentials. They cover first login, client key addition and removal, private import and rotation, startup failures, and persistence of config and a logical bbolt record. Tests publish only random host loopback ports; the management and config preflight tests also exercise the image without external networking. Local verification does not test Railway deployment, SSH, real OAuth refresh, or model inference.
