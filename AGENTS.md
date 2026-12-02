# AGENTS.md

## Lessons

- CLIProxyAPI v8.1.11 uses `/healthz` and the persisted `server.port`, not injected `PORT`. The v8 client field is `access.api-keys`; root `api-keys` mappings are provider groups, but root lists are legacy client keys. `MANAGEMENT_PASSWORD` can enable remote management independently of YAML.
- Persist v8 config (including upstream-written `server.server-id`) plus the complete `auths/` tree and bbolt KV on one runtime volume. A successful health response does not imply any provider is ready.
- Railway mounts volumes only at runtime, does not overlay image files, and cannot overlap deployments sharing a volume. Snapshot restore stages a replacement volume; deployment rollback is not volume restore. New services need dashboard/composer settings, not legacy `railway.json`; only Railway can issue a real hosted template URL.
- Docker can bind a directory on host `/tmp` as tmpfs and does not publish ports on `--internal` bridges. Use disk-backed bind fixtures for the persistence gate and `--network none` with in-container HTTP for management tests.
- Railway networking changes apply immediately; deploy variables separately. A Dockerfile Start Command override replaces ENTRYPOINT, so a private `/bin/sleep infinity` deployment with health check cleared can expose the mounted volume via SSH/SFTP without starting writers. Use Service Instance ID for SSH/SFTP when no domain exists.
- CLIProxyAPI v8.1.11 maps legacy `ws-auth` to `oauth.providers.aistudio.ws-auth`; require the canonical true value. Upstream performs a write transaction on KV open even for an existing bucket; prove persistence by reading a logical record, not comparing inode or DB metadata.
- CLIProxyAPI v8.1.11 has no validation-only flag and may include raw values in parser diagnostics. Operator preflight starts the pinned binary with a disposable `/data` and no network, redacts the child output, then binds acceptance to the exact candidate bytes before install.
- Deployment tests execute the `IMPORT_CREDENTIAL`, `INSTALL_CONFIG` and `preflight_config` snippets from `docs/credentials.md`; keep the operator commands there as the single source for the guide and tests.
- User-facing docs use English at the default path and a `.zh-CN.md` sibling for Simplified Chinese. Keep language links reciprocal and command blocks that tests extract in sync across editions; `docs/goals/` contains historical project records, not operator guides.
- CLIProxyAPI v8.1.11 unregisters client auth for empty `access.api-keys`, including after hot reload. The image builds the pinned source with a fail-closed access-manager patch so dashboard onboarding never requires a placeholder client key.
- The v1.29.3 dashboard uses `/v8/management` and edits `access.api-keys`. Bundle the checksummed release asset and disable its auto-update by default; `/healthz` alone does not establish that the panel or login works.
