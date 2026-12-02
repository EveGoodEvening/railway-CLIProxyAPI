# CLIProxyAPI on Railway

这是可部署的 Railway 服务源码，基于官方 CLIProxyAPI **v8.1.11** 镜像并锁定 digest。**尚未创建、发布或实测 Railway 托管模板**；没有一键部署链接。部署只包含一个服务和一个持久卷。公网仅用于代理 API，管理 API 与面板始终关闭。

## Railway Dashboard / Template Composer

手动部署：在 Railway 项目从 GitHub 创建服务，连接本仓库的实际已发布地址和目标分支；在首次部署前配置以下项目。不要直接选择上游 Docker 镜像（它没有本仓库的启动检查）。

| 设置 | 值 |
| --- | --- |
| Service / Replicas | `cliproxyapi` / `1` |
| Source / Root Directory | 本仓库的 GitHub 源码及已审核分支 / `/` |
| Build | 自动识别根目录 `Dockerfile`；不填自定义 Build Command，不传入秘密构建参数 |
| Start Command / Pre-deploy Command | 均留空，使用镜像入口；预部署阶段不会挂载卷 |
| Volume | 为该服务 Attach Volume，Mount Path `/data`；不要挂到 `/CLIProxyAPI` |
| Public Networking | 启用 HTTP，Generate Domain，Target Port `8317`；不启用公网 TCP Proxy 或 OAuth 回调端口 |
| Healthcheck Path / Timeout | `/healthz` / `300` 秒 |
| Restart Policy / Max Retries | `On Failure` / `10` |
| Variables → `PORT` | `8317`（必须和 `server.port`、Target Port 相同） |
| Variables → `PROXY_API_KEY` | 首次启动必填。手动部署用密码管理器或 `openssl rand -hex 32` 生成；Composer 填 `${{secret(64, "abcdef0123456789")}}`，描述为首次启动用的客户端代理密钥。不要把模板表达式原样填进手动部署的变量。 |

不要设置 `MANAGEMENT_PASSWORD`、`REMOTE_MANAGEMENT_KEY`、`HOME_JWT`、`PGSTORE_DSN`、`GITSTORE_GIT_URL`、`OBJECTSTORE_ENDPOINT` 或上游支持的小写别名。不要手填 `RAILWAY_VOLUME_MOUNT_PATH`、`RAILWAY_PUBLIC_DOMAIN`，也不需要 `PUBLIC_URL` 或跨服务引用。运行时不读取 `/CLIProxyAPI/.env`。不要在仓库、构建参数、命令行参数或日志里放密钥或 OAuth 文件。

[模板编辑器](https://docs.railway.com/templates/create)：在授权工作区打开 **Templates → New Template**，添加上述唯一的 GitHub 服务。Source Repo 填实际发布的地址，非默认分支使用 `/tree/<branch>`。在 **Variables** 和 **Settings** 应用上表；右键服务 **Attach Volume**。确认模板实际表示了所有设置（特别是 HTTP 目标端口、健康超时及重试），且仅包含密钥生成表达式、不含真实密钥或导出的状态，然后 **Create Template**。只分享 Railway 返回的真实 URL；Marketplace 发布另行操作。

分享前用该 URL 新装，核查设置、实际生成的 HTTPS 域名和探针、代理授权、授权 SSH 及同卷重新部署后状态；再新装一次，确认生成的代理密钥不同（不记录密钥值）。这些都需要发布的 GitHub 源件和授权 Railway 工作区；本地 Docker 不验证这些平台行为。

## 使用代理 / 状态

在 **Networking** 获取生成的域名；客户端 Base URL 为 `https://<domain>/v1`，使用代理密钥，不是供应商凭据。Railway 终止 HTTPS，转发到容器内明文 HTTP。`GET` / `HEAD /healthz` 无需认证，是发布探针，不是持续监控或供应商就绪检查。`/v1/models` 无密钥/错误密钥应返回 `401`，正确密钥应返回 `200`；未导入可用供应商凭据时不能推理。`/v8/management/config`、`/v0/management/config`、`/management.html` 均应返回 `404`。

AI Studio 的 `/v1/ws` 也要求客户端密钥；无密钥应返回 `401`。

以下 Bash 示例只输出状态码；关闭 shell tracing，不使用 `curl -v`。`domain` 填实际域名（无协议或路径）。

```bash
curl --silent --show-error --output /dev/null --write-out '%{http_code}\n' "https://$domain/healthz"
proxy_status() {
  curl --silent --show-error --output /dev/null --write-out '%{http_code}\n' \
    "$@" "https://$domain/v1/models"
}
proxy_status
read -r -s -p 'Proxy key: ' proxy_key; printf '\n'
printf 'Authorization: Bearer %s\n' "$proxy_key" | proxy_status --header @-
unset proxy_key
```

卷里有 `/data/config.yaml`（`0600`）与整个 `/data/auths/`（`0700`），含 OAuth 文件、`kv.db` 和其它状态。首次有真实可写卷且没有配置/旧凭据时，才用 `PROXY_API_KEY` 初始化；推荐 64 位十六进制，至少 32 个无空格的可打印 ASCII 字符，不能是示例值。后续只读取卷上配置；修改或移除 **Variables** 里的种子不会轮换已保存密钥。上游首次启动会保存 `server.server-id`。卷不会在 build / pre-deploy 挂载；同卷部署不可重叠，重新部署有短暂停机。缺卷、只读卷、内存文件系统、嵌套挂载或非法配置启动失败；找出原因/恢复同一套状态，不要删卷或删配置绕过检查。

## 通过私有 Railway SSH 导入凭据

只导入你有权使用、通过上游支持的本地登录流程产生的 CLIProxyAPI 认证 JSON。提供商 API key 按 [上游 v8 配置](https://github.com/router-for-me/CLIProxyAPI/blob/v8.1.11/config.example.yaml) 私下写入配置，不是 `PROXY_API_KEY`。本部署不提供公网管理、HTTP 凭据上传、额外回调端口或浏览器 OAuth 自动化。

安装并登录 Railway CLI，按 [Railway SSH 指南](https://docs.railway.com/cli/ssh) 注册自己的公钥。确认 `project`、`environment` 与域名指向同一目标实例；也可以把 `ssh_target` 中的域名换成该服务的 **Service Instance ID**（不是 Service ID）。以下示例用 OpenSSH 9+ 的 SFTP 模式 `scp`。只向确认过的 Railway SSH 主机传输，不关闭主机校验。Bash 中先设置 `project`、`environment`、`domain`，关闭 `set -x`，然后：

```bash
set +x
umask 077
rail=(railway ssh --project "$project" --environment "$environment" --service cliproxyapi)
ssh_target="$domain@ssh.railway.com"
```

先留存恢复点（见下节），然后在卷上创建私有、唯一、**不以 `.json` 结尾**的暂存文件。OAuth 登录的工作目录、认证输出和备份始终放在仓库外的私有目录，不要把 JSON 拷进 checkout（即使被忽略）。以下示例从仓库外的路径读取；远端 `account.json` 应选不会和现有账户冲突的名字。每条命令成功后再继续。

```bash
credential="$HOME/.local/share/cliproxyapi-private/account.json"
chmod 600 "$credential" || exit 1
stage=$("${rail[@]}" -- mktemp /data/auths/.incoming-XXXXXXXX) || exit 1
scp -p "$credential" "$ssh_target:$stage" || exit 1
"${rail[@]}" -- python3 - "${stage##*/}" account.json <<'IMPORT_CREDENTIAL'
import json, os, re, stat, sys
from pathlib import Path

stage, final = sys.argv[1:]
if not re.fullmatch(r'\.incoming-[A-Za-z0-9_-]+', stage) or not re.fullmatch(r'[A-Za-z0-9_-]+\.json', final):
    sys.exit('Invalid staging or destination name')
base = Path('/data/auths')
source = base / stage
try:
    if not stat.S_ISDIR(base.lstat().st_mode) or not stat.S_ISREG(source.lstat().st_mode):
        sys.exit('Expected regular credential staging file in the auth directory')
    with source.open('rb') as file:
        os.fchmod(file.fileno(), 0o600)
        if not isinstance(json.load(file), dict):
            sys.exit('Credential must be a JSON object')
        os.fsync(file.fileno())
    os.link(source, base / final)  # Atomic, fails if the destination exists.
    source.unlink()
    fd = os.open(base, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
except FileExistsError:
    sys.exit('Destination exists; no credential was overwritten')
except (OSError, ValueError, RecursionError):
    sys.exit('Credential import failed; inspect private staging without printing contents')
IMPORT_CREDENTIAL
```

不要用覆盖同名文件作为默认流程。遇到失败，检查目标及暂存状态，只清理本次的 `.incoming-*` 文件，不输出内容。通过私有 SSH 检查文件存在、权限和类型，必要时使用同卷 **Redeploy** 让该版本重新加载凭据。用上面的代理认证检查确认重启成功；如需要验证实际供应商可用性，另用授权的真实账户测试，不能用文件存在或 HTTP 200 替代。

## 私下更新配置和轮换客户端密钥

先备份，选择维护窗口。同一时间只允许一个操作者；不要在部署切换时传输。下列操作只改持久配置，不开启管理接口。保留 `server.server-id`，以及以下部署约束：`config-version: 8`、`server.host: ""`、`server.tls.enable: false`、`oauth.auth-dir: /data/auths`、`oauth.providers.aistudio.ws-auth: true`、启用 `server.kv-store` 且路径为 `/data/auths/kv.db`；管理的 `allow-remote` 为 `false`、`secret-key` 为空串、`disable-control-panel` 为 `true`。只使用 v8 字段，无显式 YAML 标签、别名、合并键、重复键或这些字段的旧拼法（包括根级 `ws-auth`）。旧卷配置如果还没有 `oauth.providers.aistudio.ws-auth: true`，必须在下节的私有维护部署中补上，再启动新版。

1. 在仓库外建本地私有目录，例如 `work=$(mktemp -d /tmp/cliproxy-config-XXXXXXXX)`，用 `scp -p "$ssh_target:/data/config.yaml" "$work/config.yaml"` 取回配置。用安全编辑器（禁用不受保护的交换文件/备份）编辑此副本；确认 `chmod 600 "$work/config.yaml"`。不把密钥放在命令参数。一般轮换可先同时保留新旧密钥、迁移客户端，再执行一轮移除旧密钥；从快照恢复时不要保留已撤销的密钥。建议新密钥同样用随机 64 位十六进制。配置校验允许已持久化的较短密钥，但仍须非空、可打印、无空白且非示例。
2. 在**可信的本地 Linux Docker** 上，从与目标相同的仓库版本执行 `make build`，用该镜像（默认 `cliproxyapi-railway:local`）做私有预检。设置 `candidate_port` 为候选 `server.port` 的十进制值（通常 `8317`），运行下列 Bash。它用同一固定版本的上游程序解析候选原始字节并验证 `/healthz` 能启动；封闭网络、不发布端口、只读候选，临时容器不接入真实卷、OAuth 文件或环境秘密。预检只报告固定诊断，不验证真实供应商可用性，也不关闭实际部署日志。如果预检失败，停止，不上传候选。

```bash
preflight_config() (
  set +x
  local image=$1 candidate=$2 port=$3 digest
  digest=$(sha256sum < "$candidate") || exit 1
  digest=${digest%% *}
  docker run --rm --pull never --network none --log-driver none --read-only \
    --memory 512m --cap-drop ALL --security-opt no-new-privileges \
    --tmpfs /data:mode=0700 --tmpfs /tmp:mode=1777 \
    --mount "type=bind,src=$candidate,dst=/candidate.yaml,readonly" \
    --env "PORT=$port" "$image" preflight "$digest" >&2 || exit 1
  printf '%s\n' "$digest"
)
checked_sha256=$(preflight_config cliproxyapi-railway:local "$work/config.yaml" "$candidate_port") || exit 1
```

3. 用 `"${rail[@]}" -- mkdir -m 700 /data/.config-edit` 独占暂存目录（若已存在，查明来源，不覆盖他人暂存）。用 `scp -p "$work/config.yaml" "$ssh_target:/data/.config-edit/config.yaml"` 上传已预检候选文件。成功后运行：

```bash
"${rail[@]}" -- env "PORT=$candidate_port" python3 - "$checked_sha256" <<'INSTALL_CONFIG'
import hashlib, os, subprocess, sys
from pathlib import Path

base = Path('/data')
staging = base / '.config-edit'
candidate = staging / 'config.yaml'
try:
    check = subprocess.run(['python3', '/usr/local/lib/cliproxy/bootstrap.py', 'check-config'])
    if check.returncode:
        sys.exit('Candidate rejected; live config unchanged')
    with candidate.open('rb') as file:
        if hashlib.file_digest(file, 'sha256').hexdigest() != sys.argv[1]:
            sys.exit('Candidate changed since isolated preflight; live config unchanged')
        os.fsync(file.fileno())
    candidate.replace(base / 'config.yaml')  # Both paths are on the same volume.
    staging.rmdir()
    fd = os.open(base, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
except OSError:
    sys.exit('Config installation failed; check the staged and live paths privately before retrying')
INSTALL_CONFIG
```

4. 原子替换完成就可能触发**运行中实例的热加载**（如客户端密钥），并不是等到 Redeploy 才生效；不要用这一点来切换监听端口，端口变更按下节冷切换。用同一卷重新部署，验证 `/healthz`、新密钥 `200`、彻底移除的旧密钥 `401`、三条管理/面板路径 `404`。确认供应商状态仍在；将过期种子从 Railway Variables 移除或依秘密管理策略保留，切勿把它当作生效密钥。清理本次私有暂存与本地副本；失败时保留受保护的恢复材料。

## 私有维护部署与端口冷切换

1. 安排停机；暂停客户端和自动部署触发。记录域名及 Target Port，删除 **Public Networking** 的所有 Railway 生成域名、自定义域名和 TCP Proxy，关闭任何经其他服务代理到此服务的公网入口；从外部确认无路由。Railway [立即应用网络设置](https://docs.railway.com/deployments/staged-changes#caveats)，不会和 Variables 一起暂存。暂停私网客户端访问。**Deployments → … → Remove** 移除当前 deployment（不是 service/volume），等实例退出。
2. 保留同一 Dockerfile 源与 `/data` 卷；在 Settings 临时把 **Start Command** 设为 `/bin/sleep infinity`，清空 **Healthcheck Path**（维护容器不提供 HTTP）。审核 **Details** 后 **Deploy** 并等该实例运行。[Dockerfile 的 Start Command 会覆盖 ENTRYPOINT](https://docs.railway.com/deployments/start-command#configure-the-start-command)，所以不会运行 bootstrap、配置监视、OAuth 写入或打开 KV。确认 PID 1 是 `/bin/sleep infinity` 且 `/data` 真正挂载（例如 SSH 执行 `cat /proc/1/cmdline`、`mountpoint /data`）；否则不要操作文件。
3. 从该服务命令面板选择 **Copy Service Instance ID**，不是 **Copy Service ID**；设置 `ssh_target="$service_instance_id@ssh.railway.com"`。用上文 `rail` 和 [SSH/SFTP](https://docs.railway.com/cli/ssh#connect-to-a-service-without-a-public-domain) 操作这个正在运行的维护容器。需要从已有安装冷迁移时，确认新卷为空且源已停写，用 `scp -rp` 将匹配的完整 `auths/`（含隐藏文件和 KV）复制到 `/data/`，保持目录 `0700`、私有文件 `0600` 且无符号链接；用匹配的备份配置作为本地副本（不从空卷下载），迁移为上述 v8 字段再预检、安装。若旧凭据在而匹配配置丢失，先找备份，不要重新初始化。
4. 换端口时，在**维护实例**中按上节将候选 `server.port` 和 `candidate_port` 设成新端口，预检、替换 `/data/config.yaml`；安装脚本的 `env PORT=…` 只为本次候选校验，不修改部署变量。把新 `PORT` 暂存到 Railway Variables。确认卷和端口再移除维护 deployment；清掉 Start Command override（恢复镜像入口），恢复 `/healthz` 和 `300` 秒 Timeout，将运行设置连同 `PORT` 按 **Details → Deploy** 应用。在公网仍关闭时验证新监听端口及授权。
5. 只有私有检查成功后才在 **Public Networking** 重建需要的 HTTP 域名并明确设 **Target Port** 为已验证的实际监听端口（可能需通知客户端新域名；不会恢复 TCP Proxy）。网络修改立即生效；从关闭路由至这一步是预期停机，即使配置了 Healthcheck。同端口恢复/迁移也用上述顺序，`PORT` 取自最终卷配置。稳定使用 `8317` 最简单。

私有检查可在另一个终端保持以下回环隧道，设置 `candidate_port` 为真实监听端口，`18880` 为本地空闲端口：

```bash
ssh -o ExitOnForwardFailure=yes -N -L "127.0.0.1:18880:127.0.0.1:$candidate_port" "$ssh_target"
```

通过 `http://127.0.0.1:18880` 验证；只输出状态码，不把密钥放在终端参数、环境或日志中：

```bash
set +x
private_status() {
  local path=$1
  shift
  curl --noproxy '*' --silent --show-error --output /dev/null --write-out '%{http_code}\n' \
    "$@" "http://127.0.0.1:18880$path"
}
private_status /healthz
private_status /v1/models
private_status /v1/ws
for path in /v8/management/config /v0/management/config /management.html; do
  private_status "$path"
done
read -r -s -p 'New proxy key: ' proxy_key; printf '\n'
printf 'Authorization: Bearer %s\n' "$proxy_key" | private_status /v1/models --header @-
unset proxy_key
read -r -s -p 'Revoked proxy key: ' proxy_key; printf '\n'
printf 'Authorization: Bearer %s\n' "$proxy_key" | private_status /v1/models --header @-
unset proxy_key
```

预期依次为 `200`、`401`、`401`、三个 `404`、新密钥 `200`、旧密钥 `401`。对恢复出来的每个已撤销密钥重复最后一次私有检查；若任一步不符，不恢复公网。

## 备份、恢复与升级

- 在维护窗口暂停客户端流量及自动部署，停止服务写入（**Deployments → … → Remove** 移除运行的 deployment，不移除 service 或 volume；等实例退出）。在附卷服务的 **Backups** 创建手动快照；如果需要挂载中的实例，用上节私有 `sleep` 部署代替代理。确认成功后再恢复部署。若环境不能在停写状态创建快照，不把运行中快照当作已验证的静止备份。备份整卷：`config.yaml` 与整个 `auths/`（含 KV/sidecar）必须同一时点。可另存停写时的 `kv.db` SHA-256 匹配恢复副本。把快照和任何离线副本视作秘密，限制访问，切勿只保留几个 `.json`。
- [Railway 恢复](https://docs.railway.com/volumes/backups)：**应用快照之前**，按上节 1–3 关闭全部公网路由并先部署私有维护实例。保留 Start Command override 和关闭的 Healthcheck；然后在同一项目和环境 **Backups → Restore** 选快照，通过 **Details** 确认暂存的是挂至 `/data` 的替代卷，应用后仍只启动维护进程，再 **Deploy**。旧卷保留但解除挂载；保持所有路由关闭。确认实际挂载的是恢复卷，检查恢复配置的 `server.port`、`server-id` 和完整 `auths/`，将 Railway `PORT` 与恢复端口对齐（如还需更改端口，先明确写入候选）。用上节的私有预检/安装流程替换快照密钥，移除所有已撤销的密钥，未完成时不要启动代理。
- 趁恢复卷无写入、尚未启动代理，使用 SFTP 将 `/data/auths/kv.db` 下载至仓库外的私有本地目录（例如 `scp -p "$ssh_target:/data/auths/kv.db" "$work/kv.db"`）。用与上游一致的 [bbolt v1.5.0 工具](https://github.com/etcd-io/bbolt/tree/v1.5.0/cmd/bbolt) 检查副本：`bbolt check "$work/kv.db" >/dev/null 2>&1` 必须成功，且 `bbolt buckets "$work/kv.db" | grep -Fxq cpa_kv` 必须找到应用 bucket。安装工具可用 `go install go.etcd.io/bbolt/cmd/bbolt@v1.5.0`（Go 1.25+）。如有备份时的静止副本校验值，比较恢复副本以确认内容匹配；不要仅因为文件存在就判定恢复成功。清理该敏感副本。
- 按上节 4 返回正常部署，但保持公网关闭。除隧道中的健康、权限（包括旧密钥 `401`）和凭据检查，还要确认运行实例实际打开了正确的 KV：执行 `ssh "$ssh_target" 'flock -n -E 42 9 9</data/auths/kv.db'`，只读打开现有文件，预期退出码 `42`（已由代理持锁；没有其他写者）；并检查启动日志没有 `local kv store open failed`。`/healthz` 不验证 KV；文件锁也不能代替停写时的 bbolt 内容检查。确认以上全部通过才执行上节 5；保留旧卷到完成私有检查及公网复验。失败则保持所有路由关闭，回私有维护实例检查，不删除旧卷或初始化空状态。
- 升级需备份、更新明确的上游 tag 与 digest，并重跑本地验证。不要用旧版本读可能已迁移的数据；必要时用与旧版本匹配的备份恢复。Railway deployment rollback 本身不是卷数据回滚。

## 本地验证

需要 Python 3.11+、Make 和支持 BuildKit 的 Linux Docker Engine（本地 daemon；源码目录须在非 tmpfs 文件系统上，用于 bind mount 测试）。KV 测试另需 Go 1.25+（首次下载固定的 bbolt v1.5.0 依赖）。`make check` 检查语法，`make build` 构建，`make test` 对最终镜像运行窄范围 Docker 测试；`make verify` 依次运行三项。只用合成凭据。部署镜像测试只向主机 loopback 发布随机端口；管理写入和候选预检在独立、无外网、无端口发布的容器中执行。测试验证直接 HTTP、启动失败路径、私下导入/轮换、上游 v8 写入及同卷重建后的 bbolt 逻辑记录，不验证真实 OAuth 刷新、推理、Railway SSH 或线上部署。
