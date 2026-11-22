# 候选审阅与复现

入口：[IMPLEMENTATION.md](IMPLEMENTATION.md)。候选补丁：[candidate.patch](candidate.patch)；身份：[source-identity.json](source-identity.json)；完整索引：[evidence-index.json](evidence-index.json)。

源树见WORKSPACE.txt，由本聊天独立managed worktree承载。补丁基准是本目录baseline/中的冻结DG22＋P物化文件，不是裸Git HEAD。默认frozen，新模式须显式online_epochs。没有提交、推送或部署。

```powershell
$deliveryRoot = 'workspace/routecache-opt-20261103-01a19fb2\c32-online-epochs-candidate-20261106'
$candidateSource = Get-Content -LiteralPath "$deliveryRoot\WORKSPACE.txt"
python -B "$deliveryRoot\run_go_check.py" build-all build -p=2 ./...
python -B "$deliveryRoot\run_go_check.py" unit-all test -p=2 -parallel=4 -timeout=180s ./...
python -B "$deliveryRoot\run_go_check.py" structure run -p=2 ./tools/structurecheck -root $candidateSource
python -B "$deliveryRoot\run_go_check.py" resources-repeat test -p=2 ./internal/routing -run '^TestOnlineResource' -bench '^BenchmarkOnlineResource' -benchmem -benchtime=100ms -count=3 -cpu=4 -v
python -B "$deliveryRoot\replay\run_replay.py" --source $candidateSource
python -B "$deliveryRoot\replay\render_replay.py"
python -B "$deliveryRoot\verify_frozen_inputs.py"
python -B "$deliveryRoot\finalize_delivery.py"
```

race命令（本次已真实失败，日志保留）：

```powershell
python -B "$deliveryRoot\run_go_check.py" --race race-routing test -race -p=2 -parallel=4 -run 'DecodeGuard|OnlineEpoch' -count=1 -timeout=120s ./internal/routing
```

共享Go cache/tmp仅在本交付scratch，模块离线readonly，运行脚本不发压。全量单测含单测自有HTTP fixture，不运行AIPerf或实验服务。回放输入可用prepare_events.py从原日志重新提取；如重新生成receipt，需刷新索引，不覆盖历史实验。

资源JSON为本次三轮基准原始记录；复跑resources-repeat会单独写新日志，不自动改写原resource回执，避免混淆。构建后的配置检查只解析脱敏配置并返回，不装配/监听服务。

性能方案：[PERFORMANCE-PREREGISTRATION.md](replay/PERFORMANCE-PREREGISTRATION.md)。当前NOT_RUN，新增计费/预扣0。race覆盖缺口与缓存清理策略拒绝见入口报告。是否执行由用户另行决定。

后续仅准入审查的可复制提示：`NEXT-STEP-PROMPT.md`。它不授权发压或预扣。
