# CLIProxyAPI on Railway

[English](README.md) · 简体中文

[![Deploy on Railway](https://railway.com/button.svg)](https://railway.com/deploy/qJGoZh?referralCode=0zxsdD&utm_medium=integration&utm_source=template&utm_campaign=generic)

在 Railway 上部署一个兼容 OpenAI 的模型代理：一个服务、一个持久卷，自带 Web 管理面板。镜像使用 CLIProxyAPI **v8.1.11** 和管理中心 **v1.29.3**。

从模板部署时，保留自动生成的 `ADMIN_KEY`，也可以改成自己的。如果模板还没有列出 `ADMIN_KEY`，请按下文手动部署。

## 手动部署

在 Railway 项目中从 **GitHub** 创建服务，选择本仓库及目标分支，不要直接选上游 Docker 镜像（它没有本仓库的启动及鉴权保护）。用 `openssl rand -hex 32` 生成一个管理密钥，然后在首次 **Deploy** 前完成设置：

| Railway 设置 | 值 |
| --- | --- |
| Service / Replicas | `cliproxyapi` / `1` |
| Build | Root Directory 填 `/`，自动使用根目录 `Dockerfile`；Build Command 留空 |
| Start Command / Pre-deploy Command | 均留空 |
| Volume | Attach Volume，Mount Path 填 `/data` |
| Variables | `PORT=8317`；`ADMIN_KEY` 填刚生成的管理密钥，不需要填写客户端密钥 |
| Public Networking | 只开 HTTP，Generate Domain，Target Port 填 `8317`；不开放 TCP Proxy 或 OAuth 回调端口 |
| Healthcheck | Path `/healthz`，Timeout `300` 秒 |
| Restart Policy | On Failure，Max Retries `10` |

`ADMIN_KEY` 只用于初始化面板登录密钥，需为 32–72 个无空格的可打印 ASCII 字符。初始化后在[管理面板](docs/credentials.zh-CN.md#更换管理密钥)换密钥，不要改 Railway Variables 来轮换。配置和凭据保存在 `/data`；同卷重新部署会短暂停机。

## 接入客户端

1. 在 **Networking** 找到生成的域名，在 **Variables** 查看 `ADMIN_KEY`，打开 `https://<域名>/management.html` 并用该密钥登录。
2. 打开 **配置面板 → 常用 → 客户端 API 密钥（`access.api-keys`）**，添加或生成一个独立的客户端密钥，保存并确认更改。
3. 在 **AI 提供商** 配置上游，或[导入 OAuth 凭据](docs/credentials.zh-CN.md#导入-oauth-凭据)。新部署不自带供应商凭据。
4. 在 OpenAI 兼容客户端中填写 **Base URL** `https://<域名>/v1`，**API Key** 填第 2 步创建的客户端密钥，不要填管理密钥或上游供应商密钥。

配置首个客户端密钥前、删除最后一个密钥后，代理都拒绝匿名请求。`GET /v1/models` 没有有效客户端密钥时返回 `401`；`GET /healthz` 返回 `200` 只表示服务在监听，不代表供应商已就绪。

## 按需查阅

- [Railway 部署参考](docs/railway.zh-CN.md)：启动失败、访问权限检查、Template Composer 和本地镜像验证。
- [供应商凭据与密钥](docs/credentials.zh-CN.md)：更换管理密钥、导入账户或通过 SSH 更新配置。
- [备份与恢复](docs/recovery.zh-CN.md)：创建卷快照、恢复或迁移数据、更换端口和升级版本。
