# Railway 部署参考

[English](railway.md) · 简体中文

首次部署按 [README 的服务设置表](../README.zh-CN.md#手动部署) 操作。以下说明如何排查启动问题、检查访问权限，以及把同一套设置做成模板。

## 启动与持久卷

- **首次启动**：`/data` 必须是可写持久卷。卷上没有配置和旧凭据时，服务用 `ADMIN_KEY` 启用 Web 管理面板，客户端密钥列表留空。初始管理密钥需为 32–72 个无空格的可打印 ASCII 字符，可保留模板生成的值，或用 `openssl rand -hex 32` 生成。
- **再次部署**：`config.yaml`（`0600`）保存管理密钥的哈希、客户端密钥和 `server.server-id`，`auths/`（`0700`）保存上游 OAuth、`kv.db` 等状态。修改或删除初始变量不会改变已保存的密钥。同卷部署不能重叠，会短暂停机。
- **启动失败**：先核对挂载点 `/data`（不是 `/CLIProxyAPI`）以及 `PORT` 与 `server.port`。缺卷、只读卷、内存文件系统、嵌套挂载或非法配置都会阻止启动。若有旧凭据却缺配置，应[恢复匹配的备份](recovery.zh-CN.md#从快照恢复)，不要删卷或删文件来强制初始化。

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
  local path=$1 key
  read -r -s -p "$2: " key || return 1
  printf '\n' >&2
  printf 'Authorization: Bearer %s\n' "$key" | proxy_status "$path" --header @-
}
proxy_status /healthz           # 200
proxy_status /v1/models         # 401：缺少客户端密钥
proxy_status /v1/ws             # 401：AI Studio WebSocket 也需要密钥
proxy_status /management.html                 # 200：面板登录页
proxy_status /v8/management/config            # 401：缺少管理密钥
check_key /v8/management/config '管理密钥'     # 200：管理鉴权成功
check_key /v1/models '当前客户端密钥'          # 添加客户端密钥后为 200
```

错误密钥应返回 `401`。轮换或恢复后，用每个已撤销的密钥检查对应接口，应返回 `401`。若旧部署保留了关闭管理的设置，面板和管理接口都返回 `404`，须[显式开启](credentials.zh-CN.md#更换管理密钥)。是否能推理要单独调用模型验证。

## 创建 Railway 模板

1. 在有权限的工作区打开 [Templates → New Template](https://docs.railway.com/templates/create)，只添加一个 GitHub 服务。Source Repo 填实际发布的仓库地址；非默认分支使用 `/tree/<branch>`。
2. 在 **Variables** 添加 `ADMIN_KEY`，默认值填 `${{secret(64, "abcdef0123456789")}}`，描述写「初始 Web 管理密钥」，允许部署者填写自己的值。不添加客户端密钥变量。其余按 [README 的服务设置表](../README.zh-CN.md#手动部署)配置，包括 `/data` 持久卷。
3. 更新已发布的模板时，在 **Workspace → Templates** 编辑原模板，把旧的 `PROXY_API_KEY` 替换为 `ADMIN_KEY` 并保存。先发布匹配的仓库版本，再验证托管模板；改仓库文件不会改动 Railway 上的模板变量。
4. 分享前从模板 URL 全新安装，确认能用生成的密钥登录、添加客户端密钥前代理返回 `401`、同卷重部署后密钥仍生效。再用自定义管理密钥全新安装一次并确认登录。不要在模板正文或日志里记录真实密钥。

## 本地验证

在仓库根目录运行 `make verify`：依次执行 `make check`（Python 语法）、`make build`（固定版本的 CLIProxyAPI 源码与面板）、`make test`（镜像部署测试）。需要 Python 3.11+、Make 和支持 BuildKit 的本机 Linux Docker Engine。源码放在非 tmpfs 文件系统上；KV 测试还需要 Go 1.25+，首次会下载固定的 bbolt v1.5.0。

测试只用合成凭据，覆盖首次登录、客户端密钥添加和移除、私有导入与轮换、启动失败，以及配置和 bbolt 逻辑记录的持久化。测试只在主机回环地址发布随机端口；管理和配置预检也在无外网的容器中验证。本地测试不涉及 Railway 部署、SSH、真实 OAuth 刷新或模型推理。
