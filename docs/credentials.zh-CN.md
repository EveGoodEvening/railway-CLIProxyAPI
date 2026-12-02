# 供应商凭据与客户端密钥

[English](credentials.md) · 简体中文

**管理密钥**用于登录面板；**客户端密钥**让应用调用代理；**供应商凭据**让代理调用上游模型。三者不要混用。日常在面板里添加密钥和配置供应商，恢复或离线维护时走 SSH。

## 更换管理密钥

登录 `/management.html`，在 **配置面板 → 接入与认证 → 远程管理** 中，将 **管理密钥**（`management.secret-key`）替换为 `openssl rand -hex 32` 生成的新值，只保存并确认这项更改。用新密钥重新登录，并确认旧密钥被拒绝。修改 Railway Variables 不会轮换已初始化的密钥。

如果忘了管理密钥，或旧卷原本关闭了面板，先[进入私有维护部署](recovery.zh-CN.md#进入私有维护部署)，再[编辑并安装私有配置副本](#更新配置与轮换密钥)。设 `management.allow-remote: true`、`management.disable-control-panel: false`、`management.disable-auto-update-panel: true`，把 `management.secret-key` 换成新生成的随机密钥。保留现有客户端密钥、`server.server-id` 和 `/data/auths`，在私网验收登录后再恢复公网。

## 准备 SSH 连接

安装并登录 Railway CLI，按 [Railway SSH 指南](https://docs.railway.com/cli/ssh) 注册公钥。下例使用 Bash 和 OpenSSH 9+ 的 `scp`（SFTP 模式）。保留主机校验，只向已确认的 Railway SSH 主机传输。

先设置 `project`、`environment` 和 `target`。`target` 是生成的域名（不含协议）；没有域名时，使用 **Copy Service Instance ID** 的值，不是 Service ID。确认三者指向同一服务实例，然后在同一个 Bash 会话运行：

```bash
set +x
umask 077
rail=(railway ssh --project "$project" --environment "$environment" --service cliproxyapi)
ssh_target="$target@ssh.railway.com"
```

修改前先[备份整卷](recovery.zh-CN.md#创建备份)。一次只由一名操作者写入，不要在部署切换时传输。登录目录、凭据、配置副本和备份都放在仓库外的私有目录，即使文件已被 Git 忽略也不要拷进来。

## 导入 OAuth 凭据

用上游支持的本地登录流程取得你有权使用的 CLIProxyAPI 认证 JSON。本部署不提供 HTTP 上传、公网 OAuth 回调端口或浏览器登录自动化。

把 `credential` 改为本地文件路径，远端的 `account.json` 改为未使用的账户文件名。先上传到不以 `.json` 结尾的私有暂存文件；只有 JSON 是对象且目标不存在时，才原子安装为正式文件。每条命令成功后再继续。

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

通过 SSH 检查文件类型和权限，不要打印内容。若导入失败，检查目标及暂存状态，只清理本次的 `.incoming-*` 文件，不覆盖同名账户。若服务尚未加载凭据，用同一卷 **Redeploy** 并[检查代理访问](railway.zh-CN.md#检查访问权限)。文件存在或 `/v1/models` 返回 `200` 都不能替代一次实际的模型调用。

## 更新配置与轮换密钥

### 编辑私有副本

在维护窗口操作。以下命令取回运行实例的配置；冷迁移到空卷时，用与 `auths/` 同一份备份里的 `config.yaml` 作为副本，跳过 `scp`。

```bash
work=$(mktemp -d /tmp/cliproxy-config-XXXXXXXX) || exit 1
scp -p "$ssh_target:/data/config.yaml" "$work/config.yaml" || exit 1
```

用安全编辑器修改副本，禁用不受保护的交换文件和备份。保留 `server.server-id` 和[部署要求的字段](#必须保留的配置)，保存后执行 `chmod 600 "$work/config.yaml"`。

- **添加供应商 API Key**：按[上游 v8 配置示例](https://github.com/router-for-me/CLIProxyAPI/blob/v8.1.11/config.example.yaml)填写对应供应商配置，不要写入 `access.api-keys`。
- **轮换客户端密钥**：编辑 `access.api-keys`。常规轮换可先加入新密钥，迁移客户端，再按同一流程移除旧密钥。从快照恢复时，不保留任何已撤销的密钥。建议新密钥用随机 64 位十六进制；已存的较短密钥仍须非空、可打印、无空白且非示例。

### 在本地预检

在可信的本机 Linux Docker 上，从与目标部署相同的仓库版本执行 `make build`。设 `candidate_port` 为候选 `server.port` 的十进制值（默认 `candidate_port=8317`）。以下命令用固定版本的程序启动候选配置并检查 `/healthz`，不接触真实卷或 OAuth 文件，不联网，不发布端口，也不输出上游解析日志。预检不验证供应商可用性，不影响实际部署的日志。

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

### 安装并复验

预检失败就停止，不要上传。成功后创建独占暂存目录；如果目录已存在，查明来源，不要覆盖。下面的安装只接受预检过的那一份文件。

```bash
"${rail[@]}" -- mkdir -m 700 /data/.config-edit || exit 1
scp -p "$work/config.yaml" "$ssh_target:/data/.config-edit/config.yaml" || exit 1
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

- **私有维护实例**：保持公网关闭，返回[维护指南](recovery.zh-CN.md)完成对应操作，不要提前启动代理。
- **运行中的代理**：替换后可能**立即热加载**密钥，并非等到重启才生效。用同一卷 **Redeploy**，确认供应商状态仍在，按[访问检查](railway.zh-CN.md#检查访问权限)验收；启用了管理时也要检查管理密钥。端口变更只走[冷切换流程](recovery.zh-CN.md#更换监听端口)。

验收后清理本次暂存和本地副本；失败时保留受保护的恢复材料。Railway Variables 中的过期种子不控制已保存的密钥，可按秘密管理策略移除。

## 必须保留的配置

| 用途 | v8 配置要求 |
| --- | --- |
| 格式与身份 | `config-version: 8`；保留已有的 `server.server-id` |
| 监听 | `server.host: ""`，`server.port` 等于 Railway `PORT`，`server.tls.enable: false` |
| 持久状态 | `oauth.auth-dir: /data/auths`；启用 `server.kv-store`，路径为 `/data/auths/kv.db` |
| 客户端认证 | `access.api-keys` 可为空（此时代理请求返回 `401`）；保留 `oauth.providers.aistudio.ws-auth: true` |
| 管理与面板 | Web 登录需要 `management.allow-remote: true`、`management.disable-control-panel: false`，以及独立的 `management.secret-key`（32–72 个无空格的可打印 ASCII 字符，或现有 bcrypt 哈希）。保留 `management.disable-auto-update-panel: true` 以使用随镜像附带的面板。旧卷关闭管理的设置不会自动改变。 |

只用 v8 字段，不使用显式 YAML 标签、别名、合并键、重复键或旧字段（如根级 `ws-auth`）。旧卷若缺少 `oauth.providers.aistudio.ws-auth: true`，先在[私有维护部署](recovery.zh-CN.md#进入私有维护部署)中补上，再启动新版代理。
