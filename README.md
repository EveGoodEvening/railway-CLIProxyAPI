# CLIProxyAPI on Railway

English · [简体中文](README.zh-CN.md)

[![Deploy on Railway](https://railway.com/button.svg)](https://railway.com/deploy/qJGoZh?referralCode=0zxsdD&utm_medium=integration&utm_source=template&utm_campaign=generic)

Deploy an OpenAI-compatible model proxy on Railway with one service, one persistent volume, and a Web management panel. The image uses CLIProxyAPI **v8.1.11** and Management Center **v1.29.3**.

In the template, keep the generated `ADMIN_KEY` or replace it with your own. If the template does not yet list `ADMIN_KEY`, use manual deployment below.

## Manual deployment

In your Railway project, create a service from **GitHub** and select this repository and the intended branch. Do not select the upstream Docker image directly; it does not include this repository's startup and authentication safeguards. Generate an Admin Key with `openssl rand -hex 32`, then configure the service before the first **Deploy**:

| Railway setting | Value |
| --- | --- |
| Service / Replicas | `cliproxyapi` / `1` |
| Build | Set Root Directory to `/` to use the root `Dockerfile` automatically. Leave Build Command blank. |
| Start Command / Pre-deploy Command | Leave both blank. |
| Volume | Choose Attach Volume and set Mount Path to `/data`. |
| Variables | Set `PORT=8317` and `ADMIN_KEY` to the key you generated. No client key required. |
| Public Networking | Enable HTTP only. Choose Generate Domain and set Target Port to `8317`. Do not expose TCP Proxy or OAuth callback ports. |
| Healthcheck | Set Path to `/healthz` and Timeout to `300` seconds. |
| Restart Policy | On Failure, with Max Retries set to `10`. |

`ADMIN_KEY` is for the initial dashboard login only (32–72 printable ASCII characters without spaces). After initialization, rotate it [in the dashboard](docs/credentials.md#change-the-admin-key), not in Railway Variables. Config and credentials live on `/data`; redeploying with the same volume causes brief downtime.

## Connect a client

1. Copy the generated domain from **Networking** and the `ADMIN_KEY` value from **Variables**. Open `https://<domain>/management.html` and sign in with that key.
2. In **Config Panel → Common → Client API Keys (`access.api-keys`)**, add or generate a separate client key. Save and confirm the change.
3. Configure an upstream provider in **AI Providers**, or [import OAuth credentials](docs/credentials.md#import-oauth-credentials). Fresh deployments have no provider credentials.
4. In your OpenAI-compatible client, set **Base URL** to `https://<domain>/v1` and **API Key** to the key from step 2. Do not use the Admin Key or the upstream provider key.

The proxy denies anonymous requests even before you create the first client key or after you remove the last one. `GET /v1/models` returns `401` without a valid client key; `GET /healthz` returns `200` when the service is listening, not when a provider is ready.

## More guides

- [Railway deployment reference](docs/railway.md): troubleshoot startup, check access, create a Railway template, and verify the image locally.
- [Provider credentials and keys](docs/credentials.md): rotate the Admin Key, import accounts, or update config over SSH.
- [Backup and recovery](docs/recovery.md): take volume snapshots, restore or migrate data, change the listening port, and upgrade.
