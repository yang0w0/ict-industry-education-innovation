RouteCache 复测基线：89594e77068d8f1a3480d8ffe5c8dc80a85b4e2b

已按要求撤回本轮未发布改动，当前工作区干净，分支 publish/l3-truth-long-grid-20261116。
源码目录：local-input/ch15-main

选择依据：11月16日已发布且绑定源码的完整L3长测基线。历史固定真值Mock的C32 TTFT P99为399.51ms；C64 TTFT P99降低49.64%、全请求平均TPOT降低57.73%。这些是历史Mock证据，不证明所有负载或实机上的绝对最优。本次没有重新压测，由用户重测找问题。

gateway：Linux amd64；gateway.exe：Windows amd64。
core-source.tar.gz：本次构建解析到的生产源码，SHA和构建命令见build-receipt.json。
config.l3-complete.example.yaml：该Git版本原始配置样例；填入本轮真实服务地址、模型和凭据后使用。样例参数不等于历史长测冻结配置。
不要将V5/V6新增的tail_race、服务独立并发等字段直接移入此旧版配置。
启动前按现有配置执行：gateway -config <实际配置路径> -check-config（Windows使用gateway.exe）。
历史长测的配置与指标索引见historical-results.md，以及工作区docs/experiments/current-results-20261116/README.md。

当前改动的备份：
Git分支：backup/l3-current-20261117-121905
Git提交：00e51837dff71aed086f35c12823ef36762387d0
完整文件与V6测试/二进制备份：workspace/routecache-backup-before-rollback-20261117-121905\current-worktree-and-v6.zip
该压缩包包含1817个文件，已逐文件SHA256及ZIP CRC核验；既有V1-V6外部证据目录均保留。
工作区干净时，恢复本轮全部改动：
git -C "local-input/ch15-main" switch backup/l3-current-20261117-121905

本次验证：Linux/Windows二进制构建通过；go build -p 1 ./...通过；工作区与89594e7一致。
本次未部署服务器。
