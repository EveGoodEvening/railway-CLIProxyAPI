# AGENTS.md

## Lessons

- CLIProxyAPI v8.1.11 uses `/healthz` and the persisted `server.port`, not injected `PORT`. The v8 client field is `access.api-keys`; root `api-keys` mappings are provider groups, but root lists are legacy client keys. `MANAGEMENT_PASSWORD` can enable remote management independently of YAML.
- Persist v8 config (including upstream-written `server.server-id`) plus the complete `auths/` tree and bbolt KV on one runtime volume. A successful health response does not imply any provider is ready.
- Railway mounts volumes only at runtime, does not overlay image files, and cannot overlap deployments sharing a volume. Snapshot restore stages a replacement volume; deployment rollback is not volume restore. New services need dashboard/composer settings, not legacy `railway.json`; only Railway can issue a real hosted template URL.
- Docker can bind a directory on host `/tmp` as tmpfs and does not publish ports on `--internal` bridges. Use disk-backed bind fixtures for the persistence gate and `--network none` with in-container HTTP for management tests.
