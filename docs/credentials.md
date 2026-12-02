# Provider credentials and client keys

English · [简体中文](credentials.zh-CN.md)

**Admin Key** logs in to the dashboard. **Client keys** let applications call your proxy. **Provider credentials** let the proxy call upstream models. Keep them separate. Add client keys or configure providers in the dashboard, or use SSH for recovery and offline maintenance.

## Change the Admin Key

Sign in at `/management.html`. Under **Config Panel → Access & Authentication → Remote Management**, replace **Management Key** (`management.secret-key`) with a new `openssl rand -hex 32` value. Save and confirm only that change. Sign back in with the new key and verify the old key is rejected. Changing Railway Variables cannot rotate an initialized key.

If you lost the key or your volume predates the dashboard, [enter private maintenance](recovery.md#enter-private-maintenance) and [edit and install a private config copy](#update-config-and-rotate-keys). Set `management.allow-remote: true`, `management.disable-control-panel: false`, `management.disable-auto-update-panel: true`, and set `management.secret-key` to a new random key. Preserve existing client keys, `server.server-id`, and `/data/auths`. Verify login privately before restoring the public route.

## Set up SSH

Install and sign in to the Railway CLI, then register your public key using the [Railway SSH guide](https://docs.railway.com/cli/ssh). These examples use Bash and `scp` from OpenSSH 9+ in SFTP mode. Keep SSH host verification enabled and transfer files only to the verified Railway SSH host.

Set `project`, `environment`, and `target` first. Use the generated domain without a protocol as `target`. If the service has no domain, use **Copy Service Instance ID**, not the Service ID. Confirm all three values identify the same service instance, then run the following in the same Bash session:

```bash
set +x
umask 077
rail=(railway ssh --project "$project" --environment "$environment" --service cliproxyapi)
ssh_target="$target@ssh.railway.com"
```

[Back up the entire volume](recovery.md#create-a-backup) before making changes. Only one operator should write at a time; do not transfer files during a deployment cutover. Keep login directories, credentials, config copies, and backups in a private directory outside the repository, even if Git would ignore them.

## Import OAuth credentials

Use a supported upstream local login flow to obtain a CLIProxyAPI authentication JSON file for an account you are authorized to use. This deployment does not provide HTTP uploads, public OAuth callback ports, or browser login automation.

Set `credential` to the local path and replace the remote name `account.json` with an unused account filename. Upload to a private staging file that does not end in `.json`. The script installs it atomically only if it contains a JSON object and the destination does not exist. Continue only after each command succeeds.

```bash
credential="$HOME/.local/share/cliproxyapi-private/account.json"
chmod 600 "$credential" || exit 1
stage=$("${rail[@]}" -- mktemp /data/auths/.incoming-XXXXXXXX) || exit 1
scp -p "$credential" "$ssh_target:$stage" || exit 1
"${rail[@]}" -- python3 - "${stage##*/}" account.json <<'IMPORT_CREDENTIAL'
import json, os, re, stat, sys
from pathlib import Path

stage, final = sys.argv[1:]
if not re.fullmatch(r'\.incoming-[A-Za-z0-9_-]+', stage) or not re.fullmatch(r'[A-Za-z0-9_-]+\.json', final):
    sys.exit('Invalid staging or destination name')
base = Path('/data/auths')
source = base / stage
try:
    if not stat.S_ISDIR(base.lstat().st_mode) or not stat.S_ISREG(source.lstat().st_mode):
        sys.exit('Expected regular credential staging file in the auth directory')
    with source.open('rb') as file:
        os.fchmod(file.fileno(), 0o600)
        if not isinstance(json.load(file), dict):
            sys.exit('Credential must be a JSON object')
        os.fsync(file.fileno())
    os.link(source, base / final)  # Atomic, fails if the destination exists.
    source.unlink()
    fd = os.open(base, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
except FileExistsError:
    sys.exit('Destination exists; no credential was overwritten')
except (OSError, ValueError, RecursionError):
    sys.exit('Credential import failed; inspect private staging without printing contents')
IMPORT_CREDENTIAL
```

Check file type and permissions over SSH without printing the contents. If the import fails, inspect the destination and staging state, and clean up only the `.incoming-*` file from this attempt. Do not overwrite an existing account. If the service has not loaded the credential, use **Redeploy** with the same volume and [check proxy access](railway.md#check-access). A file on disk or a `200` from `/v1/models` does not replace an actual model call.

## Update config and rotate keys

### Edit a private copy

Work during a maintenance window. The commands below retrieve config from the running instance. For a cold migration to an empty volume, use `config.yaml` from the same backup as `auths/` and skip `scp`.

```bash
work=$(mktemp -d /tmp/cliproxy-config-XXXXXXXX) || exit 1
scp -p "$ssh_target:/data/config.yaml" "$work/config.yaml" || exit 1
```

Edit the copy using a secure editor with unprotected swap and backup files disabled. Keep `server.server-id` and the [required config fields](#required-config). After saving, run `chmod 600 "$work/config.yaml"`.

- **Add a provider API key:** Use the corresponding provider settings in the [upstream v8 config example](https://github.com/router-for-me/CLIProxyAPI/blob/v8.1.11/config.example.yaml). Do not put the key in `access.api-keys`.
- **Rotate a client key:** Edit `access.api-keys`. For routine rotation, add the new key, migrate clients, then use the same procedure to remove the old key. When restoring a snapshot, do not keep any revoked keys. Prefer 64 random hexadecimal characters for new keys. Existing shorter keys must still be nonempty, printable, free of whitespace, and not example values.

### Run a local preflight

On a trusted local Linux Docker host, run `make build` from the same repository revision as the target deployment. Set `candidate_port` to the decimal value of the candidate's `server.port` (default: `candidate_port=8317`). The commands below start the pinned binary with the candidate config and check `/healthz`. They do not access the real volume or OAuth files, use the network, publish a port, or print upstream parser logs. Preflight does not verify provider availability or affect production logs.

```bash
preflight_config() (
  set +x
  local image=$1 candidate=$2 port=$3 digest
  digest=$(sha256sum < "$candidate") || exit 1
  digest=${digest%% *}
  docker run --rm --pull never --network none --log-driver none --read-only \
    --memory 512m --cap-drop ALL --security-opt no-new-privileges \
    --tmpfs /data:mode=0700 --tmpfs /tmp:mode=1777 \
    --mount "type=bind,src=$candidate,dst=/candidate.yaml,readonly" \
    --env "PORT=$port" "$image" preflight "$digest" >&2 || exit 1
  printf '%s\n' "$digest"
)
checked_sha256=$(preflight_config cliproxyapi-railway:local "$work/config.yaml" "$candidate_port") || exit 1
```

### Install and verify

If preflight fails, stop and do not upload. Otherwise, create an exclusive staging directory. If it already exists, determine its origin rather than overwriting it. The installer accepts only the exact file that passed preflight.

```bash
"${rail[@]}" -- mkdir -m 700 /data/.config-edit || exit 1
scp -p "$work/config.yaml" "$ssh_target:/data/.config-edit/config.yaml" || exit 1
"${rail[@]}" -- env "PORT=$candidate_port" python3 - "$checked_sha256" <<'INSTALL_CONFIG'
import hashlib, os, subprocess, sys
from pathlib import Path

base = Path('/data')
staging = base / '.config-edit'
candidate = staging / 'config.yaml'
try:
    check = subprocess.run(['python3', '/usr/local/lib/cliproxy/bootstrap.py', 'check-config'])
    if check.returncode:
        sys.exit('Candidate rejected; live config unchanged')
    with candidate.open('rb') as file:
        if hashlib.file_digest(file, 'sha256').hexdigest() != sys.argv[1]:
            sys.exit('Candidate changed since isolated preflight; live config unchanged')
        os.fsync(file.fileno())
    candidate.replace(base / 'config.yaml')  # Both paths are on the same volume.
    staging.rmdir()
    fd = os.open(base, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
except OSError:
    sys.exit('Config installation failed; check the staged and live paths privately before retrying')
INSTALL_CONFIG
```

- **Private maintenance instance:** Keep public networking disabled and return to the [maintenance guide](recovery.md) to finish the operation. Do not start the proxy early.
- **Running proxy:** Replacing the config can **hot-reload keys immediately**, before any restart. Use **Redeploy** with the same volume, confirm provider state remains, and [check access](railway.md#check-access), including the Admin Key if management is enabled. For a port change, use the [cold cutover procedure](recovery.md#change-the-listening-port) instead.

After verification, clean up your staging files and local copy. On failure, retain protected recovery materials. Stale seed values in Railway Variables no longer control persisted keys and can be removed according to your secrets policy.

## Required config

| Purpose | v8 config requirements |
| --- | --- |
| Format and identity | `config-version: 8`; preserve the existing `server.server-id`. |
| Listener | `server.host: ""`; `server.port` matches Railway `PORT`; `server.tls.enable: false`. |
| Persistent state | `oauth.auth-dir: /data/auths`; enable `server.kv-store` at `/data/auths/kv.db`. |
| Client authentication | `access.api-keys` may be empty (proxy requests then return `401`); keep `oauth.providers.aistudio.ws-auth: true`. |
| Management and dashboard | For Web login, use `management.allow-remote: true`, `management.disable-control-panel: false`, and a separate `management.secret-key` (32–72 printable ASCII characters without spaces, or the existing bcrypt hash). Keep `management.disable-auto-update-panel: true` to use the bundled panel. Older volumes with management disabled do not change automatically. |

Use v8 fields only. Do not use explicit YAML tags, aliases, merge keys, duplicate keys, or legacy fields such as top-level `ws-auth`. If an older volume lacks `oauth.providers.aistudio.ws-auth: true`, add it in a [private maintenance deployment](recovery.md#enter-private-maintenance) before starting the upgraded proxy.
