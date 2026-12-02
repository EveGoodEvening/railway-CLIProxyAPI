# CLIProxyAPI on Railway

English · [简体中文](README.zh-CN.md)

[![Deploy on Railway](https://railway.com/button.svg)](https://railway.com/deploy/qJGoZh?referralCode=0zxsdD&utm_medium=integration&utm_source=template&utm_campaign=generic)

Deploy an OpenAI-compatible model proxy on Railway with one service and one persistent volume. Only the proxy API and health check are public; the management API and dashboard are disabled. The [Dockerfile](Dockerfile) pins upstream CLIProxyAPI **v8.1.11** by digest.

Use the button above to deploy from the Railway template, then skip to [Connect a client](#connect-a-client). To deploy manually from GitHub, follow the steps below.

## Manual deployment

In your Railway project, create a service from **GitHub** and select this repository and the intended branch. Do not select the upstream Docker image directly; it does not include this repository's startup checks. Generate a client key with a password manager or `openssl rand -hex 32`, then configure the service before the first **Deploy**:

| Railway setting | Value |
| --- | --- |
| Service / Replicas | `cliproxyapi` / `1` |
| Build | Set Root Directory to `/` to use the root `Dockerfile` automatically. Leave Build Command blank. |
| Start Command / Pre-deploy Command | Leave both blank. |
| Volume | Choose Attach Volume and set Mount Path to `/data`. |
| Variables | Set `PORT=8317` and `PROXY_API_KEY` to the key you generated. |
| Public Networking | Enable HTTP only. Choose Generate Domain and set Target Port to `8317`. Do not expose TCP Proxy or OAuth callback ports. |
| Healthcheck | Set Path to `/healthz` and Timeout to `300` seconds. |
| Restart Policy | On Failure, with Max Retries set to `10`. |

`PROXY_API_KEY` seeds the configuration on first startup only. After that, configuration and credentials live on `/data`; changing Railway variables does not rotate existing keys. Redeploying with the same volume causes brief downtime.

## Connect a client

1. Copy the generated domain from **Networking**. `https://<domain>/healthz` should return `200`, indicating that the proxy is running.
2. Before calling a model, use private SSH to [import OAuth credentials](docs/credentials.md#import-oauth-credentials) or [configure a provider API key](docs/credentials.md#update-config-and-rotate-keys). New deployments have no provider credentials.
3. In an OpenAI-compatible client, set **Base URL** to `https://<domain>/v1` and **API Key** to the client key (initially the value of `PROXY_API_KEY`), not the provider key.

`GET /v1/models` should return `401` without a key and `200` with a valid client key. This checks proxy authorization, not whether a provider can serve inference.

## More guides

- [Railway deployment reference](docs/railway.md): troubleshoot startup, check access, create a Railway template, and verify the image locally.
- [Provider credentials and client keys](docs/credentials.md): add accounts, edit configuration, or rotate keys over SSH.
- [Backup and recovery](docs/recovery.md): take volume snapshots, restore or migrate data, change the listening port, and upgrade.
