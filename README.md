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

先留存恢复点（见下节），然后在卷上创建私有、唯一、**不以 `.json` 结尾**的暂存文件。以下命令应逐条成功后再继续；`account.json` 应选不会和现有账户冲突的名字。

```bash
chmod 600 ./account.json
stage=$("${rail[@]}" -- mktemp /data/auths/.incoming-XXXXXXXX) || exit 1
scp -p ./account.json "$ssh_target:$stage" || exit 1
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

先备份，选择维护窗口。同一时间只允许一个操作者；不要在部署切换时传输。下列操作只改持久配置，不开启管理接口。保留 `server.server-id`，以及以下部署约束：`config-version: 8`、`server.host: ""`、`server.tls.enable: false`、`oauth.auth-dir: /data/auths`、启用 `server.kv-store` 且路径为 `/data/auths/kv.db`；管理的 `allow-remote` 为 `false`、`secret-key` 为空串、`disable-control-panel` 为 `true`。只使用 v8 字段，无别名、合并键、重复键或这些字段的旧拼法。

1. `work=$(mktemp -d)` 创建本地私有目录，在该目录用 `scp -p "$ssh_target:/data/config.yaml" "$work/config.yaml"` 取回配置。用安全编辑器（禁用不受保护的交换文件/备份）编辑此副本；确认 `chmod 600 "$work/config.yaml"`。不把密钥放在命令参数。轮换时编辑 `access.api-keys`，可先同时保留新旧密钥、迁移客户端，再执行一轮移除旧密钥；建议新密钥同样用随机 64 位十六进制。配置校验允许已持久化的较短密钥，但仍须非空、可打印、无空白且非示例。
2. 用 `"${rail[@]}" -- mkdir -m 700 /data/.config-edit` 独占暂存目录（若已存在，查明来源，不覆盖他人暂存）。用 `scp -p "$work/config.yaml" "$ssh_target:/data/.config-edit/config.yaml"` 上传候选文件。成功后运行：

```bash
"${rail[@]}" -- python3 - <<'INSTALL_CONFIG'
import os, subprocess, sys
from pathlib import Path

base = Path('/data')
staging = base / '.config-edit'
candidate = staging / 'config.yaml'
try:
    check = subprocess.run(['python3', '/usr/local/lib/cliproxy/bootstrap.py', 'check-config'])
    if check.returncode:
        sys.exit('Candidate rejected; live config unchanged')
    with candidate.open('rb') as file:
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

3. 用同一卷重新部署，验证 `/healthz`、新密钥 `200`、彻底移除的旧密钥 `401`、三条管理/面板路径 `404`。确认供应商状态仍在；将过期种子从 Railway Variables 移除或依秘密管理策略保留，切勿把它当作生效密钥。清理本次私有暂存与本地副本；失败时保留受保护的恢复材料。校验器只检查部署约束，不验证完整供应商配置或提供商凭据；操作人员直接编辑运行中的文件可能触发上游热加载，不应绕开此流程。

如确需换端口，安排停机，将 `server.port`、Railway `PORT`、HTTP Target Port 作为一次协调变更完成。用 `"${rail[@]}" -- env PORT=<新端口> python3 -`（将 `<新端口>` 替换为十进制数字）执行同一安装脚本，以新端口验证候选，再应用已暂存的 Railway 设置并验证。稳定使用 `8317` 最简单。

## 备份、恢复与升级

- 在维护窗口暂停客户端流量及自动部署，停止服务写入（**Deployments → … → Remove** 移除运行的 deployment，不移除 service 或 volume；等实例退出）。在附卷服务的 **Backups** 创建手动快照；确认成功后再恢复部署。若环境不能在停写状态创建快照，不把运行中快照当作已验证的静止备份。备份整卷：`config.yaml` 与整个 `auths/`（含 KV/sidecar）必须同一时点。把快照和任何离线副本视作秘密，限制访问，切勿只保留几个 `.json`。
- [Railway 恢复](https://docs.railway.com/volumes/backups)：在同一项目和环境的 **Backups** 按日期选择 **Restore**，用项目 canvas 顶部 **Details** 审核 staged changes。Railway 会暂存挂到 `/data` 的替代卷，旧卷保留但解除挂载。检查无误才 **Deploy**；保留旧卷直到 HTTPS 健康、恢复时的客户端密钥、管理关闭、私有 SSH 中凭据/KV 和 `server-id` 均验证。若恢复了已撤销的密钥，在重新开放访问前再次轮换。
- 对已有上游安装：停写后备份配置和整个凭据/KV 树，离线迁移为上述 v8 部署字段，把匹配的文件和私有权限一起放到新 `/data` 卷，再接入服务。若旧凭据在而配置丢失，先找匹配的配置备份，不要重新初始化。删除、清空或替换卷不是普通重启。
- 升级需备份、更新明确的上游 tag 与 digest，并重跑本地验证。不要用旧版本读可能已迁移的数据；必要时用与旧版本匹配的备份恢复。Railway deployment rollback 本身不是卷数据回滚。

## 本地验证

需要 Python 3.11+、Make 和支持 BuildKit 的 Linux Docker Engine（本地 daemon；源码目录须在非 tmpfs 文件系统上，用于 bind mount 测试）。`make check` 检查语法，`make build` 构建，`make test` 对最终镜像运行窄范围 Docker 测试；`make verify` 依次运行三项。只用合成凭据。部署镜像测试只向主机 loopback 发布随机端口；管理写入测试仅在单独的无外网、无端口发布 fixture 中开启本地管理。测试验证直接 HTTP、启动失败路径、私下导入/轮换、上游 v8 写入及同卷重建，不验证真实 OAuth 刷新、推理、Railway SSH 或线上部署。
