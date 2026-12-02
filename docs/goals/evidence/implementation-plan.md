# Single-volume Railway implementation plan

Design proposal for AC 1–3 in [the goal ledger](../railway-cliproxyapi.md). This document is not implementation approval or runtime evidence. Only this file was edited by the design task; no implementation, Docker execution, cloud action, browser action, or commit was performed.

## Evidence and status vocabulary

- [Railway/reference research](railway.md) establishes composer, volume, networking and new-service configuration contracts.
- [Upstream research](upstream.md) establishes v8 configuration, image paths, authentication and mutable state.
- Additional tagged-source checks: [Dockerfile](https://github.com/router-for-me/CLIProxyAPI/blob/v8.1.11/Dockerfile), [v8 config example](https://github.com/router-for-me/CLIProxyAPI/blob/v8.1.11/config.example.yaml), [startup](https://github.com/router-for-me/CLIProxyAPI/blob/v8.1.11/cmd/server/main.go), and [routes](https://github.com/router-for-me/CLIProxyAPI/blob/v8.1.11/internal/api/server_routes.go).
- The tagged route implementation registers unauthenticated `GET /healthz` returning HTTP 200 with `{"status":"ok"}`, and `HEAD /healthz` returning 200. This is a more appropriate deployment probe than `/`, authenticated `/v1/models`, or the reference project's `/healthcheck`. Runtime confirmation remains required.
- The [v8 management API](https://help.router-for.me/management/apiv8) uses `POST /v8/management/credentials` for credential upload, not a guessed v8 `/auth-files` endpoint. A file can be sent as multipart field `file` or raw JSON with `?name=<file.json>`.
- The [template composer documentation](https://docs.railway.com/templates/create#template-variable-functions) specifies `secret(length, alphabet)`; `secret()` defaults to 32 characters. The explicit hexadecimal recipe below avoids assumptions about its default alphabet.
- The current [Railway SSH documentation](https://docs.railway.com/cli/ssh) establishes `railway ssh --service <service> -- <command>`, non-PTY piped input, and native SCP/SFTP access to the mounted volume through `<service-domain>@ssh.railway.com`. It requires an authorized account and registered SSH key. This establishes a private import/editing recipe, not proof of an authenticated session here.
- `image-spike.md` was absent from the evidence directory at the initial design read. This proposal does not wait for, or claim results from, that parallel spike.

**Firm** means a supported constraint or selected recommendation ready for parent review, not a claim that its tests passed. **Tentative** means a concrete recommendation whose named local trigger can change it. **Unknown-until** identifies evidence that cannot be supplied by this design task. The parent must ratify decisions in the ledger before implementing and resolve or explicitly block every trigger before closing the goal.

## 1. Decisions and alternatives

| Concern | Comparison | Recommendation and status |
| --- | --- | --- |
| Runtime source | Rebuild all upstream code versus extend its official image versus run that image unmodified | **Firm:** thin wrapper around the pinned official image. An unmodified image lacks the needed volume/bootstrap contract; rebuilding upstream adds a toolchain and diverges from its distributed artifact. **Tentative pin:** `eceasy/cli-proxy-api:v8.1.11@sha256:17eeaa3cd165f5ea7898b5e0b9fefd63a3c6ee4eaa9d6b1b49a3dbf8adfc0c39`, subject to spike identity and startup confirmation. No `latest`. |
| Persistence | Auth-only volume and regenerated config versus persistent config plus auth versus external database/object/Git store | **Firm:** one `/data` volume containing config, auth files and KV state. Auth-only persistence loses management edits/server identity; external stores introduce credentials and extra services without serving this goal. Never mount over `/CLIProxyAPI`. |
| Missing volume | Trust a directory, trust Railway metadata, or require an actual mount | **Firm:** fail before bootstrap/listening unless `/data` is an actual mount. An image directory or `RAILWAY_VOLUME_MOUNT_PATH=/data` alone is not proof. No ephemeral-storage fallback or bypass variable. |
| Config ownership | Regenerate on every boot, reconcile selected environment fields each boot, or seed once | **Firm:** seed once, then persisted config is authoritative. Reconciliation can silently undo management edits or rotation. Validate deployment-critical invariants on each start without rewriting the existing file. |
| Public access | Anonymous proxy, authenticated proxy plus public management by default, or authenticated proxy with explicit management opt-in | **Firm:** authenticated public proxy; management API and panel disabled initially. A separately named optional remote-management seed is deliberate opt-in, not a side effect of a generic password. |
| Bootstrap tooling | Shell interpolation/sed, new Go helper/module, or small Python helper with YAML support | **Tentative:** one Python helper using Debian `python3` and `python3-yaml`. It safely serializes keys and validates existing YAML without maintaining a shell parser; no Go build/module is needed. The cost is two runtime packages and a larger wrapper image. Ratify after the spike confirms the distributed base; do not introduce a second bootstrap implementation. |
| Proxy/health layer | Add nginx/sidecar versus use upstream directly | **Firm:** upstream listener and `/healthz`; no second service, proxy, setup UI or synthetic health server. Readiness means this process accepts requests, not that any provider account is ready. |
| Railway resource definition | Copy reference `railway.json`, add project IaC, or provide exact composer/manual settings | **Firm:** root Dockerfile plus composer recipe/manual equivalent. Legacy config is unavailable for new services and expires for legacy services on 2027-01-01. Current project IaC needs authenticated plan/apply and is not automatically applied by a repository/template; omit it rather than ship a second unverified deployment route. |
| Hosted template | Placeholder badge, GitHub template claim, or actual Railway-created URL | **Firm:** no Deploy button/URL while unpublished. An actual platform-generated template must be deliberately created and shared/published, then verified, before its real URL is advertised. Marketplace listing is a separate status from a shareable template URL. Repository readiness is not platform publication. |

## 2. Proposed files and runtime contract

### Files

| File | Responsibility |
| --- | --- |
| `Dockerfile` | Extend the pinned image; install only the chosen bootstrap dependencies; copy the bootstrap outside `/data`; retain upstream binary/workdir; set `PORT=8317`; install the explicit entrypoint and clear inherited CMD. No secrets, seeded state, or Docker `VOLUME` instruction. An automatic anonymous volume would undermine the missing-volume gate. |
| `docker/bootstrap.py` | Mount/preflight checks, safe first-boot config creation, read-only validation of existing config, then exec upstream. No network server, secret printing, credential download, rotation scheduler or fallback storage. |
| `tests/test_deployment.py` | Standard-library test driver for disposable Docker resources and fake credentials, covering the gates below. It can use the image's Python/YAML packages to inspect state rather than require a host YAML installation. |
| `Makefile` | Narrow commands: `check` for Python syntax checks; `build` for the deployment image; `test` for its Docker tests; `verify` for those three in order. No unrelated upstream suite. |
| `.dockerignore` | Allowlist only build inputs, excluding local credentials/config, volume data, environment files, VCS state and test output from the context. Dockerfile COPY statements are explicit too. |
| `.gitignore` | Exclude local secret/environment files, `/data/`, `/auths/`, `/config.yaml`, Python caches and temporary test output; do not blanket-ignore all JSON/YAML or evidence. |
| `README.md` | Exact new-service and composer recipe; seed-versus-rotation contract; volume/backup/redeploy behavior; proxy usage; opt-in import/management; local verification; honest cloud/publication status. |

No Compose file, `railway.json`, `railway.toml`, project IaC file, copied upstream example containing example keys, or duplicate configuration template is needed for this slice. The generated minimal configuration has one source of truth in the bootstrap. Evidence/ledger updates remain the parent's responsibility.

### Process and storage

- Docker entrypoint: `["python3", "/usr/local/lib/cliproxy/bootstrap.py"]`; explicitly reset inherited `CMD` to `[]` so the upstream `./CLIProxyAPI` CMD is not accidentally appended to the helper's arguments.
- Final process: `exec /CLIProxyAPI/CLIProxyAPI -config /data/config.yaml -local-model`. The helper must replace itself, not leave a shell/parent process swallowing termination. `-local-model` avoids remote catalog dependency for this baseline; custom catalog settings are outside the default recipe. Confirm support in the spike.
- `/data/config.yaml`: authoritative mutable configuration, mode `0600`.
- `/data/auths/`: authoritative credential directory, mode `0700`; preserve the whole directory, not only initial `.json` files. Set `server.kv-store.path` explicitly to `/data/auths/kv.db`.
- Set umask `077` before initialization and exec. Keep the upstream runtime UID, currently root; do not add a user/chown migration to this slice. Do not recursively rewrite permissions/ownership on every start. Confirm the distributed image's UID before deciding this is firm.
- Bootstrap, binary and defaults live outside the volume. File/request logging, panel downloads, profiling, discovery and plugins are disabled in the default configuration. Optional log/plugin persistence is not promised; any later enablement requires an explicit path/security decision.
- One replica, one attached volume. Railway volume deployments cannot overlap; document expected redeploy downtime. A backup includes both config and the complete auth directory and must be treated as secret material.

### Environment contract

| Variable | First boot | Later starts |
| --- | --- | --- |
| `PORT` | Decimal integer 1–65535; image/composer default `8317`; becomes `server.port`. | Must equal the persisted port. Mismatch fails with a nonsecret explanation; never silently rewrite config or listen on a different port from Railway's target. |
| `PROXY_API_KEY` | Required non-example client-to-proxy key; seed one `access.api-keys` entry. Recommend 64 hexadecimal characters. | Not a rotation channel. May be absent; changed seed values do not replace persisted keys. Document that the volume, not this variable, is authoritative. |
| `REMOTE_MANAGEMENT_KEY` | Optional, empty by default. A valid distinct key deliberately seeds `management.allow-remote: true` and `management.secret-key`; otherwise management remains disabled. | Not an enable/disable or rotation channel. Changes do not overwrite management edits. Later enablement requires an explicit persisted-config edit through authorized access. |
| `RAILWAY_VOLUME_MOUNT_PATH` | Railway-provided metadata; if present, require `/data` in addition to the actual mount check. Do not tell users to manufacture it. | Same. Local Docker testing need not provide Railway variables. |
| `RAILWAY_PUBLIC_DOMAIN` | Informational hostname for instructions, not needed to boot or persist. | Never bake it into auth/config. Clients use `https://<domain>/v1`. |

Reject nonempty upstream `MANAGEMENT_PASSWORD`: it adds a second secret and enables remote management even when the persisted flag is false. Do not expose it in the recipe. Also reject alternate storage/Home selectors (`HOME_JWT`, `PGSTORE_DSN`, `GITSTORE_GIT_URL`, `OBJECTSTORE_ENDPOINT`, including the lowercase aliases accepted by tagged startup) because they bypass the advertised single-volume contract. Do not turn the helper into a validator for every upstream environment variable.

Seed keys must be suitable for an HTTP bearer value: at least 32 printable non-space ASCII characters, no control characters, no unresolved `${{...}}`, and no upstream example keys. The management seed must additionally fit bcrypt's 72-byte input limit and differ from the proxy seed. Do not restrict keys to hexadecimal in the implementation: use a real serializer and exercise quotes, colon, backslash and `#` in tests. Never trim/change a key silently. Existing persisted client keys must remain nonempty/non-example; stricter seed-generation policy must not prevent legitimate persisted rotation formats without a documented decision.

### Minimal generated v8 fields

These are values to serialize, not a shell-expanded YAML template. `<PORT>` and `<seed>` below describe runtime inputs and are not literal values to check in or accept.

```yaml
config-version: 8
server:
  host: ""
  port: <PORT>
  tls:
    enable: false
  kv-store:
    path: /data/auths/kv.db
  discovery:
    enabled: false
management:
  allow-remote: false
  secret-key: ""
  disable-control-panel: true
access:
  api-keys:
    - <PROXY_API_KEY seed>
oauth:
  auth-dir: /data/auths
observability:
  logs:
    debug: false
    logging-to-file: false
    request-log: false
  pprof:
    enable: false
plugins:
  enabled: false
```

Only an explicitly supplied `REMOTE_MANAGEMENT_KEY` changes the two management authentication fields at creation; the panel remains disabled. Upstream may generate/persist `server.server-id` and hash a plaintext management key. Those are expected first-start writes, not evidence that bootstrap should regenerate the file. Do not require provider credentials for health or startup.

## 3. Safe first boot, reuse and failure

1. Validate unsupported override variables and `PORT`; set restrictive umask. Do not print input values or dump environment/config on failure.
2. Require an actual mount whose mountpoint is exactly `/data`, using Linux `/proc/self/mountinfo`, not just `exists()`, device-number differences or an environment marker. Require a real directory, and reject config/auth path symlinks escaping the volume. A normal named volume or bind mount should satisfy the same check. Railway's actual mount representation remains a cloud verification item.
3. Check storage is writable through a small, immediately removed probe in the volume. Read-only storage must not limp along with an ephemeral identity or fail much later while refreshing a credential. Permission bits alone are insufficient, especially as root.
4. If config exists, require a readable, regular, nonempty valid YAML mapping. Validate the deployment-critical contract: v8 config, all-interface listener, expected plaintext HTTP/port, nonempty non-example client keys, auth/KV paths within the designated locations, and valid management structure. Reject violations without replacing the original bytes. Parse-error diagnostics must not include source excerpts that could reveal secrets. Do not fully reimplement upstream's schema or rewrite formatting/comments merely to validate.
5. If config is missing, require valid seed values. An already populated auth directory/KV store without config is incomplete state, not permission to reinitialize access to existing credentials: fail and explain restoration. A fresh filesystem's `lost+found` or an empty auth directory is not populated credential state.
6. Create missing owned directories and serialize config into a private temporary file on the same filesystem; flush it and install it atomically without replacing a concurrently appeared destination. Clean up the helper's temporary file on ordinary failure. No partially written final config, unescaped interpolation, or wholesale example copy.
7. On later starts, never reseed credentials, repair malformed config by deletion, clear the auth directory, or regenerate secrets. A missing auth directory can be created as an empty directory; that is not recovery of missing credentials. Emit at most a nonsecret reminder that existing config takes precedence over seed variables.
8. Exec upstream. Its own failure remains a deployment failure. Existing-state validation is at startup, not a runtime access-control boundary against an administrator who can change the config through management.

**Port changes are an explicit coordinated operation:** update persisted `server.port`, service `PORT` and public networking target together, then redeploy. Stable `PORT=8317` is simpler than automatic port/config rewriting. A nondefault port is still supported and tested from first boot.

## 4. Credential import, management and rotation

The default public API is available at `https://<Railway domain>/v1` using the client key. With no provider credentials it can pass health and authenticate a models request without being able to serve a real model completion. State this plainly; do not advertise a ready-to-infer account.

### Preferred private credential import

Keep management disabled when private Railway access is available. Register an authorized SSH key using Railway's documented CLI flow, select/link the intended project, and identify the actual service/environment before writing. Protect the local credential file with mode `0600`; SCP/SFTP transfer goes through the encrypted Railway SSH service, not the public proxy API.

- Use `scp -p ./account.json <actual-service-domain>@ssh.railway.com:/data/auths/.incoming-account` to stage a protected file under a name that is not a live `.json` credential. Choose a unique staging name and do not overwrite an existing account implicitly.
- Use `railway ssh --project <project-id> --service cliproxyapi --environment <environment> -- python3 -` with a nonsecret script on stdin to validate JSON, set `0600`, and atomically install it at `/data/auths/account.json`, refusing an existing destination unless replacement was explicitly intended. The README must supply the actual small script; this is an operator procedure, not a second bootstrap mode.
- The final file is in the same persistent path upstream watches. Confirm recognition with the pinned image's import/reload behavior; a documented redeploy is acceptable if needed. No provider request is needed to verify that the bytes persist. Protect and clean up failed staging files; never print token contents.
- Use the same authorized command channel and the included Python/YAML runtime for intentional config edits. Do not copy a partial config over the live file, put secret values in command arguments, or rely on an editor being installed. Back up, validate, write a private temporary file and replace the persisted file deliberately.

The local Docker gates can verify the file/install/config-edit semantics; only an authenticated platform check can prove SSH/SFTP reachability and permissions for a particular workspace.

### Optional public HTTP management/import path

1. Before initial deployment, a deployer who wants HTTP credential import supplies a separate `REMOTE_MANAGEMENT_KEY`. Warn at the input/instructions that this exposes administrative operations on the same public HTTPS domain: configuration writes, credential download and authenticated outbound requests.
2. Authenticate locally using a supported upstream flow for an account the deployer controls, or prepare supported provider API-key configuration. Protect the resulting files. Do not promise that arbitrary OAuth callbacks work through Railway's public proxy port; no extra callback ports or browser-based OAuth automation are part of this template.
3. Upload an existing credential JSON with `POST https://<domain>/v8/management/credentials?name=<safe-name>.json`, `Content-Type: application/json`, a management bearer key, and the file bytes. Multipart field `file` is an equally supported transport, but document one primary recipe. Provider API keys belong in the documented upstream config sections, not in `PROXY_API_KEY`.
4. Verify the imported record through `GET /v8/management/credentials` without printing/downloading its tokens. Keep request bodies, authorization headers and verbose curl traces out of logs/history. README examples should read a protected local file and secret input/environment, not contain a real key or paste token-bearing JSON into a command.
5. If ongoing remote administration is unnecessary, use one authenticated config PATCH setting `management.allow-remote: false` and `management.secret-key: ""`; then check both v8 and legacy management routes return 404. Removing only the seed variable does not disable the persisted secret. Keep the panel disabled.

Later enabling management after a management-disabled first boot requires an explicit edit to `/data/config.yaml` through the documented private command channel, followed by reload/restart as verified for the pinned image. The README must provide the protected editing script, not suggest that changing the seed variable enables it. This private-access procedure is not a second automatic configuration reconciler. Public OAuth callback support is not implied by SSH or credential-file import.

### Rotation semantics

- Client key rotation: with authorized management access, `PUT /v8/management/config/access/api-keys` with the raw JSON array of desired keys. An overlap array can permit controlled client migration; remove the old key explicitly. Otherwise edit the persisted file through authorized container access. A changed Railway seed variable alone does nothing.
- Management rotation: `PUT /v8/management/config/management/secret-key` with a raw JSON string containing a new distinct key, then verify the new key and rejection of the old one. Upstream stores its hash; do not read that hash as a recoverable password.
- Provider credential refresh/addition: upstream owns files beneath `/data/auths`; bootstrap must leave them alone. A synthetic disk update or fake upload proves persistence only, never provider OAuth validity, a real refresh, account entitlement or inference.
- Once rotated, the seed values displayed in Railway may be stale. Label them as bootstrap inputs; remove stale values or maintain a separately secured record deliberately. Removing them does not erase persisted keys. Do not delete the volume/config to rotate secrets.

## 5. Exact hosted-template composer recipe

This is a recipe for a future real platform template, not a claim that one currently exists. D2 records no Git remote/Railway CLI; a reachable GitHub source and authorized Railway workspace are external prerequisites. Do not infer publication from the checkout directory name or invent its public repository URL.

1. Publish the reviewed source only through separately authorized repository work. In Railway workspace **Templates → New Template**, add exactly one GitHub-source service named `cliproxyapi`. Set Source Repo to the actual published URL for this repository and its reviewed release branch; a nondefault branch uses the documented `/tree/<branch>` form. Do not select upstream's unwrapped Docker image instead.
2. Apply the following service settings. Root Dockerfile autodetection is the build mechanism; none depend on legacy configuration files.

| Composer/service setting | Exact value/meaning |
| --- | --- |
| Source root | Repository root `/` |
| Build | Root `Dockerfile`; no custom build command or secret build arguments |
| Start command override | Empty; use image entrypoint |
| Pre-deploy command | Empty; the volume is not mounted then |
| Service/replicas | One `cliproxyapi` service, one replica |
| Attached volume | One volume, mount path `/data` |
| Public networking | HTTP enabled, generated Railway HTTPS domain, target port `8317`; no public TCP/OAuth callback proxy |
| Healthcheck path | `/healthz` |
| Healthcheck timeout | `300` seconds; release probe, not continuous monitoring |
| Restart | On Failure, retry limit `10`; confirm these fields are represented in the actual composer/service settings at publication, not inferred from a repository file |
| `PORT` variable | Literal `8317` |
| `PROXY_API_KEY` variable | Required/generated `${{secret(64, "abcdef0123456789")}}`; description: client-to-proxy key, first-boot seed, store securely |
| `REMOTE_MANAGEMENT_KEY` variable | Optional and empty by default; description must state remote-administration exposure and first-boot-only behavior. For intentional opt-in, use an independently evaluated `${{secret(64, "abcdef0123456789")}}` or equally strong independent input |
| Forbidden/default-absent variables | No `MANAGEMENT_PASSWORD`, alternate-store/Home selector, provider credential, `PUBLIC_URL`, manufactured volume metadata or cross-service URL reference |

3. Before **Create Template**, confirm the mount is attached, networking is enabled and no exported real key/config is embedded in the snapshot. Do not mistake a required variable prompt for a generated secret. The empty management variable must stay optional.
4. Create the template and capture only its actual platform-returned share URL. Validate a scratch deployment from that URL using only documented inputs; verify the settings above, generated variables, public HTTPS and the same-volume redeploy contract. Test a second independent instantiation for different generated keys without recording their values.
5. Intentionally share/publish only after verification and owner authorization. If claiming marketplace availability, complete that separate publication step. Only then add the real link/button and accurate status to the README. Until then, label this repository **deployable source with manual/composer instructions; hosted Railway template not published**.

The manual new-service recipe uses the same table: create the service, attach `/data`, set variables, public target and healthcheck before releasing it. Retrieve the actual generated domain from Networking and the seed key securely from Variables; use `https://<domain>/v1`. Do not add a fictitious `backend` service, literal unresolved Railway expressions to YAML, or a full URL where Railway supplies a hostname.

**Unknown-until platform access:** exact persistence of the composer fields, generated-domain/secret expansion, actual volume mount representation, deploy-from-URL behavior, HTTPS/redeploy behavior and marketplace status. The trigger is an authorized disposable Railway workspace with published source. Static inspection/local Docker tests cannot close these items; retain explicit blockers if that access is unavailable.

## 6. Migration and recovery

- The ledger reports an empty initial checkout: there is no repository implementation or data format to migrate. Do not introduce compatibility shims or claim migration was performed.
- For an existing upstream deployment, stop writes; take a protected backup of config and the entire auth directory including KV/sidecar state. Copy them to `/data/config.yaml` and `/data/auths` on the single volume, explicitly migrate config to v8 if needed, set the exact auth/KV/listener paths, and remove/rotate unsafe example keys. Then start the wrapper. Do not copy data into an image layer or mount over the upstream binary.
- The wrapper's validator need not support legacy config aliases: the documented migration is deliberate and precedes startup. Upstream's documented v8 management write can perform its legacy-to-v8 conversion before moving the data; an offline edit must be validated on the pinned version.
- Existing valid state wins over seed variables. No automatically generated new config may take ownership of orphaned old credential files. Restore the matching config backup rather than deleting auth state to get past a bootstrap failure.
- Upstream image upgrades require a new explicit pin, backed-up state and the same fresh/reuse gates. Do not downgrade against potentially migrated state without checking compatibility; restore a matching backup if a rollback is necessary.
- Railway volume deletion, replacing the service with a new volume, and deleting config/auth data are destructive operations, not redeploy/rotation instructions. Document backup/restore and the one-volume/no-replica downtime tradeoff.

## 7. Testable acceptance criteria and local Docker gates

These refine, not replace or weaken, goal AC 1–3. Every gate must use the final deployment image after the last implementation edit. No real provider tokens, account login, cloud resources, browser or inference request are needed.

| Gate | Goal AC | Required observable result |
| --- | --- | --- |
| L1 — Build and artifact | 1, 3 | `make check`, `make build` pass; image uses the reviewed pin, bootstrap entrypoint and cleared inherited CMD. No real/default provider credential or seed secret exists in source, context or image layers. Use disposable nonsecret markers when checking exclusions. |
| L2 — Fresh volume and nondefault port | 1–3 | Start with a new named volume, `PORT=18080` and a fake strong client key. Config/auth paths and permissions match the contract. An HTTP client outside the container reaches `/healthz` on the published target; GET/HEAD return 200 without auth, including `Host: healthcheck.railway.app`. `/v1/models` rejects missing/wrong keys and accepts the configured key without any provider account. `/v8/management/config`, legacy `/v0/management/config` and `/management.html` return 404 by default. No secret appears in captured startup/request/error logs. |
| L3 — Missing/unusable/incomplete state fails closed | 2, 3 | Separate cases: no mount, ordinary `/data` directory without a mount, forged `RAILWAY_VOLUME_MOUNT_PATH=/data` without a mount, wrong metadata path, read-only mount, malformed/empty existing config, config/auth symlink escaping the mount, and config absent with populated auth state. Each exits nonzero before accepting traffic, leaves existing state intact and prints no secret/source excerpt. |
| L4 — Secret/port safety | 1, 3 | Fresh boot rejects missing/empty/example client key, short/control-character key, unresolved template expression, identical management/client seed, overlong management seed, nonnumeric/out-of-range `PORT`, prohibited `MANAGEMENT_PASSWORD` and alternate-store/Home selectors. A valid key containing YAML-significant printable characters round-trips exactly and authenticates. Missing seed variables with an already valid config succeed. |
| L5 — Real persistence across recreation | 2 | After upstream's first-start server-ID/hash writes settle, record config/auth state. Add a fake credential, change its fake token to simulate refresh, and add another file in the actual auth path. Stop/remove the container, recreate from the image with the same volume and changed seed variables, then repeat recreation. Config bytes, server ID and fixture bytes remain as recorded, and existing client auth still works. Verify persisted KV storage exists and survives as a usable store; do not compare a live database byte-for-byte while it is being written. |
| L6 — Persisted config validation | 1–3 | Existing config with a changed seed remains authoritative; existing config with empty/example client keys, wrong auth/KV location, loopback-only host, TLS enabled for the plaintext target, or `server.port` unequal to `PORT` fails without modification. Do not silently restore defaults. |
| L7 — Opt-in import and management writes | 2, 3 | On a fresh management-enabled fixture, client key cannot authorize management and management key cannot authorize the proxy. Unauthenticated/wrong management requests fail; valid distinct management key succeeds. Upload fake JSON using the documented v8 credentials endpoint; mutate a harmless config field through v8 management. Recreate against the same volume and verify imported file plus management edit survive. Keep failed management attempts below the upstream ban threshold per client/fixture. |
| L8 — Rotation and revocation | 2, 3 | Rotate client and management keys using the documented v8 APIs; new keys succeed and removed keys fail before and after recreation, despite stale seed variables. Explicitly disable remote management/clear its secret and confirm both API generations return 404 after recreation. The disabled panel remains 404. |
| L9 — Termination and repeatability | 1, 2 | Upstream becomes the exec'd serving process; `docker stop` terminates within the selected short test deadline without SIGKILL. A subsequent fresh container reuses state successfully. Tests clean up only their own containers/networks/volumes and may be run repeatedly without touching a user's deployment. |
| L10 — Instructions/source contract | 1, 3 | README supplies every table value, import/rotation distinctions, protected editing procedure, backup/downtime warning, local commands and actual publication status. There is no dependency on legacy config, fake Deploy URL, default key, extra service or real-provider verification. Independent review checks the instructions against the executable gates. |

Test mechanics:

- Use unique disposable Docker names; serialize serving fixtures. Publish test ports explicitly on `127.0.0.1` with Docker-assigned host ports, not all host interfaces or fixed shared ports.
- Bound readiness/exit waits and each HTTP request; failures show status and redacted diagnostics, not credential files. Compare private fixture bytes in-process rather than dumping them into test logs.
- Prefer an internal Docker test network with no provider egress, embedded model catalogs and disabled/future-expiry fake credentials. Establish the exact harmless fixture shape from the spike before writing L5/L7; do not make real refresh calls to see whether a fake token works.
- Freeze baseline hashes only after expected upstream startup writes and after any intentional management mutation. Do not misclassify initial bcrypt hashing or server-ID creation as an overwrite bug. Compare bytes across recreation when no upstream write is expected; check legitimate mutations semantically as well.
- Missing-volume and invalid-state cases run the same entrypoint as production, not a mocked alternate startup. A manually written token update is labeled simulated refresh; the upload test separately proves the upstream write path.
- Keep runtime containers memory-bounded and one at a time. If any build/check is expected to exceed 2 GiB, use the machine-wide heavy gate with the required async/no-timeout invocation. No browser launch belongs in these gates.
- Proposed final local command: `make verify`. It is only the wrapper's syntax/build/targeted Docker checks, not all upstream tests. A passing local command proves local contracts only.

### External acceptance, not silently counted as local success

| Gate | Evidence required | Current status/trigger |
| --- | --- | --- |
| P1 — New Railway service/template import | Scratch deployment from the actual created template, inspected source/volume/variables/health/network settings, HTTPS health/proxy auth checks | **Unknown-until:** authorized Railway workspace plus accessible published repository and actual template URL. |
| P2 — Railway persistence and generated values | Same-volume redeploy preserves a fake uploaded credential/config mutation; two independent template instantiations have different generated secrets; no literal interpolation remains | **Unknown-until:** P1 and a disposable second deployment. Local restart cannot prove this. |
| P3 — Publication/link | Actual returned share URL and intentional sharing/publication; marketplace listing evidence only if claimed | **Unknown-until:** owner-authorized platform creation/publication. No placeholder link in its absence. |
| P4 — Private post-bootstrap editing route | Documented `railway ssh`/SCP route above plus protected persistent-config editing procedure; operational proof only when access exists | **Recipe established by current platform docs. Unknown-until authenticated access:** registered-key authorization, volume reachability and permissions in the target service. Test the script's filesystem effects locally; do not claim a live SSH transfer occurred. |

No real-provider OAuth/refresh/inference acceptance criterion is added. Such verification requires real credentials and is unnecessary for the storage/deployment goal; its absence must not be disguised as proven provider functionality.

## 8. Spike reconciliation and implementation order

Reconcile these assumptions when the parallel spike arrives; do not silently implement through a contradiction:

1. **Image identity/ABI:** digest, architecture, root UID, Debian/package availability, binary/config paths and lack of inherited ENTRYPOINT. Contradiction changes Dockerfile/bootstrap packaging; record the reason, then rerun the artifact gate.
2. **v8/health contract:** `/healthz` GET/HEAD and Railway Host behavior, `-config`, `-local-model`, nondefault listener port, proxy auth without providers and management-off 404s. Contradiction changes the exact recipe/tests, not just documentation labels.
3. **Expected startup writes:** persisted server ID, management bcrypt mutation, auth/KV paths and permissions. Establish the stable baseline for byte-preservation tests and distinguish bootstrap from upstream writes.
4. **Credential fixture/import:** accepted fake JSON, actual `/v8/management/credentials` behavior and a no-egress setup that avoids background refresh attempts. A failed fake upload requires a valid harmless fixture, not removal of the upload gate.
5. **Root-owned/runtime-only volume:** local mountinfo visibility, writable checks, fresh named volume and bind-mount reuse. Local mount success does not establish Railway's mount topology; retain P1/P2 as external if inaccessible.
6. **Termination:** whether upstream exits cleanly on SIGTERM within the test deadline and whether it writes state at shutdown. Do not add a supervisor unless observed behavior requires one and review accepts the change.

Recommended sequence:

1. Parent reconciles the spike and obtains independent review of these decisions; record accepted choices and external blockers in the goal ledger.
2. Implement the thin image/helper and targeted fake-credential Docker gates together. No cloud/credential/browser action is needed.
3. Write README/manual/composer instructions against those exact files, including the documented private SSH/SFTP procedure and its small protected file/config-edit scripts. Run the final narrow local gates after the last edit; resolve consumer-visible failures rather than weaken assertions.
4. Independent whole-change review covers state-loss, fail-closed behavior, secret leakage, seed/rotation clarity and the source-versus-published-template distinction. Triage findings and rerun affected gates after fixes.
5. Record local proof and each external blocker honestly. Commit only through the parent's approved workflow; this design task does not commit or publish.
