# Backup, recovery, and offline maintenance

English · [简体中文](recovery.zh-CN.md)

Treat `/data/config.yaml` and the entire `/data/auths/` directory as one unit. Back up and restore client keys, service identity, OAuth files, and bbolt KV together. **A Railway deployment rollback does not roll back volume data.**

## Create a backup

1. Schedule downtime and pause clients and automatic deployments. Under **Deployments → … → Remove**, remove the running **deployment**, not the service or volume. Wait for the instance to exit so nothing is writing to the volume.
2. Create a manual snapshot under **Backups** for the service with the attached volume. If Railway requires the volume to stay mounted, [start a private maintenance instance](#enter-private-maintenance) without restarting the proxy. If you cannot take a snapshot while writes are stopped, do not treat a live snapshot as a verified offline backup.
3. Verify that the snapshot succeeded before restoring the deployment. An offline copy must likewise include `config.yaml` and the complete `auths/` directory from the same point in time, including hidden files, KV, and related files, not just selected `.json` files. Optionally save the SHA-256 of `auths/kv.db` while writes are stopped for comparison during recovery. Restrict access to snapshots and offline copies as you would for keys.

## Enter private maintenance

Before restoring a snapshot, migrating to a new volume, or changing the port, mount the volume on an instance that **does not start the proxy**. The following steps cause downtime. Railway [applies networking changes immediately](https://docs.railway.com/deployments/staged-changes#caveats), without waiting for staged variable changes to deploy.

1. Pause clients (including private ones) and automatic deployments. Record the domains and Target Port. Remove all generated domains, custom domains, and TCP Proxy entries from **Public Networking**, and close any public routes through other services. Verify from outside that there is no route, then remove the current deployment and wait for it to exit. Keep the service and volume.
2. Keep the Dockerfile source and `/data` mount. Temporarily set **Start Command** to `/bin/sleep infinity` and clear **Healthcheck Path**. Review **Details → Deploy** and wait for the instance to run. The [Start Command overrides ENTRYPOINT](https://docs.railway.com/deployments/start-command#configure-the-start-command), so no bootstrap, config watcher, or KV writer runs.
3. Choose **Copy Service Instance ID** in the service command palette, not the Service ID. Use that ID as `target` to [set up SSH/SFTP](credentials.md#set-up-ssh) [without a public domain](https://docs.railway.com/cli/ssh#connect-to-a-service-without-a-public-domain). Over SSH, run `cat /proc/1/cmdline` to confirm PID 1 is `/bin/sleep infinity`, and `mountpoint /data` to confirm the volume is mounted. Do not touch the files if either check fails.

## Restore from a snapshot

**Enter private maintenance before applying the snapshot.** A snapshot may contain revoked client keys. Do not let the restored proxy start with public access.

1. In the same project and environment, choose [Backups → Restore](https://docs.railway.com/volumes/backups). In **Details**, confirm the replacement volume is staged at `/data`, Start Command is still `/bin/sleep infinity`, and the health check is still blank. Then choose **Deploy**. The old volume is detached but retained; do not delete it or restore any routes yet.
2. Confirm that the restored volume is mounted and check `server.port`, `server.server-id`, and the complete `auths/` directory. Follow the [private config procedure](credentials.md#update-config-and-rotate-keys) to replace the snapshot's client keys and remove all revoked keys. Match Railway `PORT` to the restored port. If you are changing ports, update the candidate config as well.
3. **Check the KV contents before starting the proxy.** Keep writes stopped, retrieve a copy over SFTP, and inspect it locally with [bbolt v1.5.0](https://github.com/etcd-io/bbolt/tree/v1.5.0/cmd/bbolt). If needed, use Go 1.25+ to run `go install go.etcd.io/bbolt/cmd/bbolt@v1.5.0`.

```bash
kv_work=$(mktemp -d /tmp/cliproxy-kv-XXXXXXXX) || exit 1
scp -p "$ssh_target:/data/auths/kv.db" "$kv_work/kv.db" || exit 1
bbolt check "$kv_work/kv.db" >/dev/null 2>&1 || exit 1
bbolt buckets "$kv_work/kv.db" | grep -Fxq cpa_kv || exit 1
```

Both checks must succeed: the database must be structurally intact and contain the application's `cpa_kv` bucket. If you saved an offline checksum at backup time, compare it with the copy. Clean up the sensitive copy, then [start and verify privately](#verify-privately-and-restore-public-access) before restoring domains.

## Migrate to a new volume offline

When writes to the source volume have stopped, the target volume is empty, and the [target instance is in private maintenance](#enter-private-maintenance), use `scp -rp` to copy the complete matching `auths/` directory to the target's `/data/`. Include hidden files and KV, keep directories at `0700` and private files at `0600`, and do not include symlinks.

Use `config.yaml` from the same backup as your local copy. Migrate it to the [required v8 config](credentials.md#required-config), then [run preflight and install it](credentials.md#run-a-local-preflight). If credentials exist but you cannot find the matching config, find a backup rather than reinitializing with `PROXY_API_KEY`. Match `PORT` to the final config, then [verify privately](#verify-privately-and-restore-public-access).

## Change the listening port

Keep `8317` unless you need to change it. To change it, [enter private maintenance](#enter-private-maintenance) first. Do not switch ports while the proxy is listening or any public route remains.

1. Set the candidate's `server.port` and your local `candidate_port` to the new port. Follow the [config procedure](credentials.md#update-config-and-rotate-keys) to run preflight and replace `/data/config.yaml`. The install command's `env PORT=…` applies only to that validation; it does not change Railway Variables.
2. Stage the new `PORT` in Railway Variables, then start and verify as described below. **Change Target Port last**, to match the verified listener.

## Verify privately and restore public access

1. Check the volume and `PORT`, remove the maintenance deployment, and wait for it to exit. Clear the Start Command override to restore the image entrypoint. Restore Healthcheck Path `/healthz` and Timeout `300` seconds. Review **Details → Deploy** and apply the changes along with `PORT`, without adding public routes.
2. Set `candidate_port` to the actual listening port. Open a local SSH loopback tunnel and keep it open. This example assumes local port `18880` is free:

```bash
ssh -o ExitOnForwardFailure=yes -N -L "127.0.0.1:18880:127.0.0.1:$candidate_port" "$ssh_target"
```

3. In another terminal, set `base_url=http://127.0.0.1:18880` and [check access](railway.md#check-access). Expect `200` for the health probe and the valid client key, `401` with no key and with each revoked key, and `404` for management and dashboard routes. Check provider credentials separately; a healthy proxy does not prove provider readiness.
4. After a snapshot restore, also confirm that the running instance opened the correct KV database. Run this read-only lock check over SSH. With no other writer, expect exit code **42** (the proxy holds the lock) and no `local kv store open failed` in startup logs. The lock does not replace the offline bbolt contents check.

```bash
ssh "$ssh_target" 'flock -n -E 42 9 9</data/auths/kv.db'
```

5. Only after all private checks pass, recreate the required HTTP domains under **Public Networking** and set **Target Port** to the verified port. Do not restore TCP Proxy. Notify clients if domains change. Repeat the access checks from outside before retiring the old volume. If public verification fails, remove the routes first, then return to private maintenance to troubleshoot. Do not delete the old volume or initialize empty state.

## Upgrade

Back up the entire volume, update the explicit upstream tag and digest, and rerun [local image verification](railway.md#verify-locally). Do not let an older binary read data that may have been migrated. To downgrade, restore a backup matching the older version.
