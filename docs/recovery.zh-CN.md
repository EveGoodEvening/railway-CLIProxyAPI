# 备份、恢复与离线维护

[English](recovery.md) · 简体中文

`/data/config.yaml` 和整个 `/data/auths/` 是一套状态：客户端密钥、服务 ID、OAuth 文件和 bbolt KV 必须一起备份、一起恢复。**Railway 的 deployment rollback 不会回滚卷数据。**

## 创建备份

1. 安排停机，暂停客户端和自动部署。在 **Deployments → … → Remove** 移除运行中的 **deployment**，不是 service 或 volume；等实例退出，确保卷已停写。
2. 在附卷服务的 **Backups** 创建手动快照。如果平台要求卷仍挂载，先[启动私有维护实例](#进入私有维护部署)，不要重启代理来创建快照。如果不能在停写时创建快照，不要把运行中快照当作已验证的静止备份。
3. 确认快照成功后再恢复部署。离线副本也要包含同一时点的 `config.yaml` 和整个 `auths/`（含隐藏文件、KV 和附属文件），不能只拷几个 `.json`。可另存停写时 `auths/kv.db` 的 SHA-256，供恢复时比对。快照和离线副本均按密钥限制访问。

## 进入私有维护部署

恢复快照、冷迁移或换端口时，先让卷挂在一个**不启动代理**的实例上。以下操作会停机；Railway [立即应用网络设置](https://docs.railway.com/deployments/staged-changes#caveats)，不会等到部署变量时再切换路由。

1. 暂停客户端（包括私网）和自动部署。记录域名及 Target Port，移除 **Public Networking** 中的所有生成域名、自定义域名和 TCP Proxy，关闭经其他服务代理进来的公网入口。从外部确认无路由，再移除当前 deployment 并等它退出。保留服务与卷。
2. 保留 Dockerfile 来源和 `/data` 挂载。将 **Start Command** 临时设为 `/bin/sleep infinity`，清空 **Healthcheck Path**。核对 **Details → Deploy** 并等实例运行。这里的 [Start Command 会覆盖 ENTRYPOINT](https://docs.railway.com/deployments/start-command#configure-the-start-command)，不运行 bootstrap、配置监视器或 KV 写入进程。
3. 从服务命令面板选 **Copy Service Instance ID**（不是 Service ID）。用这个 ID 作为 `target` [准备 SSH/SFTP 连接](credentials.zh-CN.md#准备-ssh-连接)，[无需公网域名](https://docs.railway.com/cli/ssh#connect-to-a-service-without-a-public-domain)。通过 SSH 用 `cat /proc/1/cmdline` 确认 PID 1 为 `/bin/sleep infinity`，用 `mountpoint /data` 确认卷已挂载；任一不符就不要操作文件。

## 从快照恢复

**先进入上述私有维护部署，再应用快照。** 快照可能含已经撤销的客户端密钥，不能让恢复后的代理先对外启动。

1. 在同一项目和环境选择 [Backups → Restore](https://docs.railway.com/volumes/backups)。在 **Details** 确认暂存的是挂至 `/data` 的替代卷，Start Command 仍为 `/bin/sleep infinity`，Healthcheck 仍为空，再 **Deploy**。旧卷会解除挂载但保留；不要删除它，不要恢复路由。
2. 确认实际挂载的是恢复卷，检查 `server.port`、`server.server-id` 和完整 `auths/`。按[私有配置流程](credentials.zh-CN.md#更新配置与轮换密钥)替换快照中的客户端密钥，移除所有已撤销密钥；使 Railway `PORT` 与恢复端口一致。若要换端口，同时修改候选配置。
3. **启动代理前检查 KV 内容。** 保持卷停写，通过 SFTP 取副本，在本地用 [bbolt v1.5.0](https://github.com/etcd-io/bbolt/tree/v1.5.0/cmd/bbolt) 检查。若未安装工具，可用 Go 1.25+ 执行 `go install go.etcd.io/bbolt/cmd/bbolt@v1.5.0`。

```bash
kv_work=$(mktemp -d /tmp/cliproxy-kv-XXXXXXXX) || exit 1
scp -p "$ssh_target:/data/auths/kv.db" "$kv_work/kv.db" || exit 1
bbolt check "$kv_work/kv.db" >/dev/null 2>&1 || exit 1
bbolt buckets "$kv_work/kv.db" | grep -Fxq cpa_kv || exit 1
```

两项检查都必须成功：数据库结构完好，且含应用的 `cpa_kv` bucket。有备份时的静止校验值则与副本比对；清理敏感副本。然后[在私网启动并验收](#私网验收与恢复公网)，不要直接恢复域名。

## 冷迁移到新卷

在源卷停写、目标卷为空且[目标实例处于私有维护状态](#进入私有维护部署)时，用 `scp -rp` 将匹配的完整 `auths/` 复制到目标 `/data/`。包含隐藏文件和 KV，目录保持 `0700`、私有文件 `0600`，且无符号链接。

用同一备份的 `config.yaml` 作为本地副本，按 [v8 配置要求](credentials.zh-CN.md#必须保留的配置)迁移、[预检并安装](credentials.zh-CN.md#在本地预检)。若有旧凭据却找不到匹配配置，先找备份，不要用 `PROXY_API_KEY` 重新初始化。按最终配置对齐 `PORT` 后[在私网验收](#私网验收与恢复公网)。

## 更换监听端口

不需要换端口时保持 `8317`。确需更改时，先[进入私有维护部署](#进入私有维护部署)，不要在代理仍监听或公网仍有路由时热切换。

1. 将候选 `server.port` 和本地 `candidate_port` 都设为新端口，按[配置流程](credentials.zh-CN.md#更新配置与轮换密钥)预检并替换 `/data/config.yaml`。安装命令的 `env PORT=…` 只对本次校验有效，不修改 Railway Variables。
2. 在 Railway Variables 暂存新的 `PORT`，然后按下节启动和验证。**Target Port 最后改**，与已验证的监听端口相同。

## 私网验收与恢复公网

1. 核对卷与 `PORT` 后移除维护 deployment，等它退出。清除 Start Command override（恢复镜像入口），恢复 Healthcheck `/healthz`、Timeout `300` 秒。审核 **Details → Deploy**，连同 `PORT` 一起应用，仍不添加公网路由。
2. 设 `candidate_port` 为实际监听端口。在本地开一条 SSH 回环隧道并保持连接（示例假定本地 `18880` 空闲）：

```bash
ssh -o ExitOnForwardFailure=yes -N -L "127.0.0.1:18880:127.0.0.1:$candidate_port" "$ssh_target"
```

3. 另开终端，设 `base_url=http://127.0.0.1:18880`，执行[访问权限检查](railway.zh-CN.md#检查访问权限)。确认健康探针 `200`、有效客户端密钥 `200`、无密钥和每个已撤销密钥 `401`、管理和面板 `404`。核对供应商凭据；健康响应不是供应商就绪证明。
4. 快照恢复后还需确认运行实例实际打开了正确的 KV。通过 SSH 执行下面的只读锁探测：在没有其他写者时，退出码应为 **42**（代理持锁），且启动日志没有 `local kv store open failed`。持锁不能替代启动前的 bbolt 内容检查。

```bash
ssh "$ssh_target" 'flock -n -E 42 9 9</data/auths/kv.db'
```

5. 只有私有检查全部通过，才在 **Public Networking** 重建需要的 HTTP 域名，将 **Target Port** 设为已验证的端口，不恢复 TCP Proxy。域名变化时通知客户端。从外部再做一次访问检查，通过后再处置旧卷；若公网复验失败，先撤下路由，再回私有维护部署排查，不删除旧卷或初始化空状态。

## 升级版本

先备份整卷，再更新明确的上游 tag 和 digest，重新运行[本地镜像验证](railway.zh-CN.md#本地验证)。不要让旧版程序读取可能已迁移的数据；需要降级时，恢复与旧版本匹配的备份。
