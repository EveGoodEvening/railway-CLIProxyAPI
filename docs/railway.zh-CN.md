# Railway 部署参考

[English](railway.md) · 简体中文

首次部署按 [README 的服务设置表](../README.zh-CN.md#手动部署) 操作。以下说明如何排查启动问题、检查访问权限，以及把同一套设置做成模板。

## 启动与持久卷

- **首次启动**：`/data` 必须是可写持久卷。卷上没有配置和旧凭据时，服务才用 `PROXY_API_KEY` 创建 `/data/config.yaml`。种子至少需要 32 个无空白的可打印 ASCII 字符，不能是示例值；推荐 `openssl rand -hex 32`。
- **再次部署**：生效的是卷上的配置，不是 Variables 里的种子。`config.yaml`（`0600`）保存客户端密钥和上游生成的 `server.server-id`；`auths/`（`0700`）保存 OAuth 文件、`kv.db` 及其他状态。同卷部署不能重叠，会短暂停机。
- **启动失败**：先核对挂载点 `/data`（不是 `/CLIProxyAPI`）以及 `PORT` 与 `server.port`。缺卷、只读卷、内存文件系统、嵌套挂载或非法配置都会阻止启动。卷在 build 和 pre-deploy 阶段不可用。若有旧凭据却缺配置，应[恢复匹配的备份](recovery.zh-CN.md#从快照恢复)，不要删卷或删文件来强制初始化。

不要设置 `MANAGEMENT_PASSWORD`、`REMOTE_MANAGEMENT_KEY`，也不要指定其他存储后端：`HOME_JWT`、`PGSTORE_DSN`、`GITSTORE_GIT_URL`、`OBJECTSTORE_ENDPOINT`（包括上游支持的小写别名）。启动检查不接受 `/CLIProxyAPI/.env`。

`RAILWAY_VOLUME_MOUNT_PATH` 和 `RAILWAY_PUBLIC_DOMAIN` 由平台提供，不要手填；不需要 `PUBLIC_URL` 或跨服务引用。不要把密钥或 OAuth 文件放进仓库、构建参数、命令行参数或日志。

## 检查访问权限

Railway 终止公网 HTTPS，再以 HTTP 转发给容器。`GET` 或 `HEAD /healthz` 无需密钥；`200` 说明代理在监听，不代表供应商能推理。这是部署探针，不是持续监控。

在本地 Bash 中选择**一个**检查地址：

- 公网部署：设 `domain` 为 **Networking** 显示的域名（不含协议或路径），再设 `base_url="https://$domain"`。
- 私有维护：先[建立回环隧道](recovery.zh-CN.md#私网验收与恢复公网)，再设 `base_url=http://127.0.0.1:18880`。不要为了检查而开放公网。

以下命令只显示状态码；输入密钥时不回显，不要开启 `set -x` 或 `curl -v`。

```bash
set +x
proxy_status() {
  local path=$1
  shift
  curl -q --noproxy 127.0.0.1 -sS -o /dev/null -w '%{http_code}\n' "$@" "$base_url$path"
}
check_key() {
  local key
  read -r -s -p "$1: " key || return 1
  printf '\n' >&2
  printf 'Authorization: Bearer %s\n' "$key" | proxy_status /v1/models --header @-
}
proxy_status /healthz           # 200
proxy_status /v1/models         # 401：缺少客户端密钥
proxy_status /v1/ws             # 401：AI Studio WebSocket 也需要密钥
for path in /v8/management/config /v0/management/config /management.html; do
  proxy_status "$path"          # 三项都是 404
done
check_key '当前客户端密钥'       # 200
```

错误密钥应返回 `401`。轮换或恢复后，对**每个已撤销的密钥**再运行一次 `check_key '已撤销的客户端密钥'`，都应得到 `401`。要确认供应商可用，还需用有权使用的账户实际调用模型。

## 创建 Railway 模板

1. 在有权限的工作区打开 [Templates → New Template](https://docs.railway.com/templates/create)，只添加一个 GitHub 服务。Source Repo 填实际发布的仓库地址；非默认分支使用 `/tree/<branch>`。
2. 按 [服务设置表](../README.zh-CN.md#手动部署) 填写 **Variables** 和 **Settings**，右键服务 → **Attach Volume**。唯一不同的是 `PROXY_API_KEY`：值填 `${{secret(64, "abcdef0123456789")}}`，描述写「首次启动的客户端代理密钥」。手动部署不要照抄此表达式。
3. 核对 HTTP Target Port、健康检查超时、重试次数和卷挂载。模板中只留密钥生成表达式，不放真实密钥或导出的状态，再点 **Create Template**。
4. 分享前用 Railway 返回的 URL 全新安装：核对设置、生成的 HTTPS 域名、探针、代理授权、私有 SSH，以及同卷重新部署后的状态。再新装一次，确认两次的代理密钥不同，不记录密钥值。只分享 Railway 返回的真实 URL；Marketplace 发布是独立步骤。

## 本地验证

在仓库根目录运行 `make verify`：依次执行 `make check`（Python 语法）、`make build`（固定版本镜像）、`make test`（镜像部署测试）。需要 Python 3.11+、Make 和支持 BuildKit 的本机 Linux Docker Engine。源码放在非 tmpfs 文件系统上；KV 测试还需要 Go 1.25+，首次会下载固定的 bbolt v1.5.0。

测试只用合成凭据，覆盖 HTTP、启动失败、私有导入与轮换，以及同卷重建后的配置和 bbolt 逻辑记录。代理测试只在主机回环地址发布随机端口；管理写入和配置预检在无外网、无端口发布的容器内执行。本地通过不等于验证了 Railway 部署、SSH、真实 OAuth 刷新或模型推理。
