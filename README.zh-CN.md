# CLIProxyAPI on Railway

[English](README.md) · 简体中文

[![Deploy on Railway](https://railway.com/button.svg)](https://railway.com/deploy/qJGoZh?referralCode=0zxsdD&utm_medium=integration&utm_source=template&utm_campaign=generic)

在 Railway 上部署一个兼容 OpenAI 的模型代理：一个服务、一个持久卷，公网提供代理 API 和健康检查，不开放管理 API 或面板。[Dockerfile](Dockerfile) 按 digest 锁定上游 CLIProxyAPI **v8.1.11**。

点击上方按钮从 Railway 模板部署，完成后跳到[接入客户端](#接入客户端)。也可以按下文从 GitHub 手动部署。

## 手动部署

在 Railway 项目中从 **GitHub** 创建服务，选择本仓库及目标分支，不要直接选上游 Docker 镜像（它没有本仓库的启动检查）。用密码管理器或 `openssl rand -hex 32` 生成一个客户端密钥，然后在首次 **Deploy** 前完成设置：

| Railway 设置 | 值 |
| --- | --- |
| Service / Replicas | `cliproxyapi` / `1` |
| Build | Root Directory 填 `/`，自动使用根目录 `Dockerfile`；Build Command 留空 |
| Start Command / Pre-deploy Command | 均留空 |
| Volume | Attach Volume，Mount Path 填 `/data` |
| Variables | `PORT=8317`；`PROXY_API_KEY` 填刚生成的密钥 |
| Public Networking | 只开 HTTP，Generate Domain，Target Port 填 `8317`；不开放 TCP Proxy 或 OAuth 回调端口 |
| Healthcheck | Path `/healthz`，Timeout `300` 秒 |
| Restart Policy | On Failure，Max Retries `10` |

`PROXY_API_KEY` 只用于首次初始化。之后配置和凭据都保存在 `/data`；修改 Railway 变量不会轮换已有密钥。同卷重新部署会短暂停机。

## 接入客户端

1. 在 **Networking** 复制生成的域名。访问 `https://<域名>/healthz` 应返回 `200`，表示代理已启动。
2. 要实际调用模型，先通过私有 SSH [导入 OAuth 凭据](docs/credentials.zh-CN.md#导入-oauth-凭据)，或[配置供应商 API Key](docs/credentials.zh-CN.md#更新配置与轮换密钥)。新部署不自带供应商凭据。
3. 在 OpenAI 兼容客户端中填写 **Base URL** `https://<域名>/v1`；**API Key** 填客户端密钥（首次为 `PROXY_API_KEY` 的值），不是供应商密钥。

`GET /v1/models` 不带密钥应返回 `401`，带有效客户端密钥应返回 `200`。这验证的是代理授权，不是模型能否推理。

## 按需查阅

- [Railway 部署参考](docs/railway.zh-CN.md)：启动失败、访问权限检查、Template Composer 和本地镜像验证。
- [供应商凭据与客户端密钥](docs/credentials.zh-CN.md)：通过 SSH 添加账户、修改配置或轮换密钥。
- [备份与恢复](docs/recovery.zh-CN.md)：创建卷快照、恢复或迁移数据、更换端口和升级版本。
