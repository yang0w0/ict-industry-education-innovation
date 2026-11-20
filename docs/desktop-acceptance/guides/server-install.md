# RouteCache 验收服务端安装及模型接入

版本 0.2.0，Linux x64 候选包；来源为独立开发 checkout 与 `source-provenance.json`。构建、安装、模型接入及界面验收尚未在本机执行。当前压测机器禁止运行以下安装、构建和测试命令。

## 运行前提与包内容

在独立的 Ubuntu 22.04/24.04 x64 systemd 主机使用。安装需要 root、Bash、systemd、GNU coreutils/tar/find、OpenSSL、curl 和系统 CA 证书；这些是操作系统组件。包内四个 Go 静态程序为 `gateway`、`loadgen`、`mock-backend`、`acceptance-manager`，不依赖 Go/Python/Node/.NET SDK。Python 仅用于开发机/CI 验证，不是评委运行依赖。不下载模型、不安装 GPU 驱动，不连接既有向量库。

服务和数据目录：程序 `/opt/routecache-acceptance/releases/<version>`，当前版本软链接 `current`；配置及随机密钥 `/etc/routecache-acceptance`；任务和历史 `/var/lib/routecache-acceptance`。独立系统账号 `routecache-acceptance`。安装器拒绝接管同名的未知目录、账号、端口或服务。服务端管理口默认 `127.0.0.1:18781`，网关 Mock 口 `127.0.0.1:18782`、Mock 子进程口 `127.0.0.1:18783`；真实模式独立网关口 `127.0.0.1:18780`。端口冲突时报错，不停止占用者。

## 安装与健康

从可信交付通道获得包及独立的 SHA256 清单，先验证压缩包，再解压。包内清单只能证明包内一致性，不能代替可信外部摘要。

```bash
sha256sum -c server-SHA256SUMS
tar -xzf routecache-server-0.2.0-linux-x64.tar.gz
cd routecache-server-0.2.0-linux-x64
sudo bash ./install.sh                 # 默认 offline：管理服务可用，真实/Mock 请求与模型探测均关闭
# 或在全新独立主机明确选择：
sudo bash ./install.sh --mode mock     # 独立 Mock 网关；任务开始后才启动所属 Mock 子进程
# 真实模型使用另一套独立安装：
# sudo bash ./install.sh --mode real
sudo routecache-ctl health
sudo routecache-ctl status
sudo routecache-ctl token              # 显式读取管理令牌，不要写入普通日志或截图
```

选择模式后升级保持原模式；不能用 `--upgrade --mode real` 偷换已有 Mock 资源。切换部署模式需要单独审阅并配置新的独立环境。Mock 模式内部网关认证密钥自动生成，无外部模型认证要求。默认 offline 状态下显示待配置而非模型就绪。

模型未接入不影响管理服务安装健康；真实模型接入成功必须另行验证通过网关的有效流式内容。Mock 程序、网关及管理服务身份和配置必须一并记录，不能将合成后端结果标为真实模型。

真机安装用 `server.allow_empty_models: true` 和 `models: []` 启动。注册前 `/healthz` 返回服务存活，`/readyz` 返回 503。填写真实上游信息后，管理层注册实际路由并经网关验证。管理服务的退出等待为 660 秒，覆盖本产品配置的请求与排空上限。外部强杀仍按未知任务保留租约。

## Windows 客户端的双机连接

本版本管理服务本身只监听回环；未自带已经部署的公网 TLS 入口。最少配置路径是已有 SSH 服务加 Windows OpenSSH 客户端：

```powershell
ssh -N -L 18781:127.0.0.1:18781 <账号>@<服务端主机>
```

客户端填写 `http://127.0.0.1:18781`，输入服务端管理员交付的管理令牌。保持隧道开启。该回环地址通过 SSH 加密隧道到服务器；不要把管理服务裸露为公网 HTTP。若已有 HTTPS 反向代理，可显式配置代理到服务端回环地址，保留 `Authorization`、SSE 长连接及重连头，并验证证书。反向代理和 SSH 服务的安装不包含在本包内，当前未验证它们的实际部署。

## 真实模型发现、手动选择与验证

仅在**另行配置的独占模型资源**上使用 real 模式。管理员要确认上游资源不承担现有正式任务；安装目录独立不能证明上游/GPU 资源独占。共享环境在可靠协调器接入前保持禁止启动。

主接入方式是服务器本地权重与所属推理进程，按[本地模型指南](local-models.md)配置允许目录和引擎，再由桌面扫描、登记、加载并验证网关流式输出。服务器路径不使用 Windows 客户端目录；安装/卸载不删除客户权重。

已有 HTTP 模型可使用折叠的可选接入入口：填写 Base URL 和必要凭据，先发现模型，再选择模型 ID。发现接口不支持或失败时，可直接填写明确模型 ID 继续验证；发现失败不等同服务不可用。非回环远程连接使用 HTTPS。提交后服务端保存凭据、注册网关路由，并**通过网关**验证有效流式内容；成功后选择模型并开始自定义测试。凭据不从服务端回传、不进入进程命令行、普通日志或报告，桌面只在提交时发送并清空上游密钥输入。认证信息的服务端文件仅服务账号可读。

当前可选 HTTP connector 存在已知鉴权接口缺口：既有 M3 不复制业务 Authorization，通用 connector 的认证链尚未闭合，经网关探测可能返回 401，必须拒绝就绪。服务器本地所属无 key 引擎使用独立 loopback endpoint，已另行完成真实验证；这不能作为外部 API/Key 接入成功的证据。修复该可选路径需要单独收口上游适配契约，本候选不修改冻结网关模块。

创建、发现和验证均受同一个资源所有权门禁。已有任务、残留中断租约或未配置独占资源时返回明确冲突，不能绕过网关直接测试后称为网关性能。网关运行时模型注册通常只在进程内生效；管理层的持久化连接数据需在重启后重新注册和验证，实际重启恢复仍列入待验收项。

## 启停、升级与卸载

```bash
sudo routecache-ctl config
sudo routecache-ctl start
# 先在客户端停止任务并等待排空；以下操作拒绝运行中/未核清任务：
sudo routecache-ctl stop
sudo routecache-ctl upgrade /absolute/path/to/extracted/new-package
sudo routecache-ctl uninstall
```

升级保留管理令牌、网关配置、已接入凭据和任务历史，程序放入新的版本目录后切换 `current`。服务启动失败时尝试恢复上一版本二进制，配置与数据不回滚或删除。同版本升级仅允许包内内容摘要完全相同；发布新内容必须提升版本号。

卸载只删除安装器记录且未被用户修改的服务文件和程序；默认保留配置、任务数据及服务账号。修改过的程序文件保留并输出路径。不递归删除用户目录，不删除未知内容。中断租约 `${lease_path}.json` 存在时先核实原进程、请求账本和数据；不能直接删锁文件冒充任务已完成。

## 交付与验证状态

实际包携 `release-manifest.json`，外部 `*-packages.json` 记录版本、平台、字节数、SHA256；从真实产物计算。源码包携包含新增文件的 `SOURCE-DIFF.patch` 和 `SOURCE-MANIFEST.json`。候选 `807c100` 的隔离 [CI 41408065756](https://github.com/ch15-55/ai-semantic-cache-gateway/actions/runs/41408065756) 已通过构建、Mock/排空、重启历史、同版本升级卸载和原生 WPF 场景；后续候选需重新运行。真实本地模型与 L3 分别由独立 CI 验证，不从 Mock 成功推断。
