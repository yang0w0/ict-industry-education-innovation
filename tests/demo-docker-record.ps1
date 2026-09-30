# 全 Docker 演示录制脚本：一次回车走一步，屏幕上只留干净输出。
#
# 定位：这是**演示提词器 + 命令执行器**，不是测试脚本。
#       它不做断言、不产生测试结论、不参与 tests/run-all.ps1 的回归口径。
#
# 用法（从任意目录运行；项目根从脚本自身位置推导）：
#   pwsh -File tests/demo-docker-record.ps1                # 从第 0 幕开始
#   pwsh -File tests/demo-docker-record.ps1 -From 2        # 直接从第 2 幕开始（重录某一段）
#   pwsh -File tests/demo-docker-record.ps1 -SkipBuild     # 镜像已存在，跳过构建
#   pwsh -File tests/demo-docker-record.ps1 -SkipL3        # L3 依赖已起，跳过
#   pwsh -File tests/demo-docker-record.ps1 -Rate 60 -Duration 60s   # 改压测参数
#
# 全 Docker 路线必须先知道的四件事：
#   1. 运行镜像是 alpine，只有 gateway / mock-backend / loadgen / baseline 与 wget，
#      **没有 curl**。所以所有 API 调用从**宿主机**发起，打到已映射的 127.0.0.1:8080。
#      这不是妥协："容器跑服务、宿主机当客户端"正是评审最熟悉的形态。
#   2. gateway 服务用 ${VAR:?} 强制要求 L3 环境变量，必须带
#      --env-file deploy/l3-dev.env，且先起 l3 profile 的三个依赖，
#      否则网关在监听前就拒绝启动。
#   3. 演示密钥默认 sk-docker-demo（ROUTECACHE_API_KEY 未注入时的占位值）。
#   4. 压测跑在容器里（demo profile），打的是容器网络内的 http://gateway:8080，
#      不需要宿主机装 Go。改参数用 `docker compose run` 覆盖 command，不改仓库文件。

[CmdletBinding()]
param(
    [int]$From = 0,
    [switch]$SkipBuild,
    [switch]$SkipL3,
    [int]$Rate = 60,
    [string]$Duration = '60s'
)

$ErrorActionPreference = 'Stop'

# --- 跨设备路径规则：根目录从脚本自身位置推导，不依赖当前工作目录 ---
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$base  = 'http://127.0.0.1:8080'
$key   = if ($env:ROUTECACHE_API_KEY) { $env:ROUTECACHE_API_KEY } else { 'sk-docker-demo' }
$model = 'qwen2.5-14b-instruct'
$compose = @('--env-file', 'deploy/l3-dev.env', '-f', 'deploy/docker-compose.yml')

$authHeader = "Authorization: Bearer $key"
$jsonHeader = 'Content-Type: application/json'
$bodyDir = Join-Path $root 'tmp'

# ---------------------------------------------------------------------------
# 提词器：打印这一步"说什么 / 看什么"，然后等你按回车
# ---------------------------------------------------------------------------
function Step {
    param(
        [string]$No,
        [string]$Title,
        [string[]]$Say,
        [string]$Expect,
        [switch]$NoRecord
    )
    Write-Host ''
    Write-Host '============================================================' -ForegroundColor DarkCyan
    $tag = if ($NoRecord) { ' [这段不录，开录前先做完]' } else { '' }
    Write-Host " 第 $No 步 · $Title$tag" -ForegroundColor Cyan
    if ($Say) {
        Write-Host '   -- 口播 --' -ForegroundColor DarkYellow
        foreach ($s in $Say) { Write-Host "      $s" -ForegroundColor Yellow }
    }
    if ($Expect) { Write-Host "   -- 屏幕应出现 -- $Expect" -ForegroundColor DarkGray }
    if ($NoRecord) {
        Read-Host '   准备就绪后回车继续' | Out-Null
        return $true
    }
    $a = Read-Host '   回车=执行  s=跳过  q=结束'
    if ($a -eq 'q') { Write-Host '演示结束。'; exit 0 }
    return ($a -ne 's')
}

function Head([string]$text) {
    Write-Host ''
    Write-Host "=== $text ===" -ForegroundColor Magenta
}

# ---------------------------------------------------------------------------
# 第 0 幕：起环境
# ---------------------------------------------------------------------------
if ($From -le 0) {
    Head '第 0 幕 · 一键起全栈（Docker）'

    if (-not $SkipL3) {
        if (Step -No '0.1' -Title '起 L3 语义缓存依赖（Qdrant + Embedding + Reranker）' `
            -Say @('决赛要求语义缓存是必选能力，所以容器配置默认是 enforce。',
                   '这三个容器是它的依赖，必须先起来，否则网关会拒绝启动。') `
            -Expect '三个容器 created/started，qdrant healthy' -NoRecord) {
            & docker compose @compose --profile l3 up -d qdrant l3-embedding l3-reranker l3-init
            if ($LASTEXITCODE -ne 0) { throw 'L3 依赖启动失败，检查 Docker 与网络' }
        }
    }

    $buildArgs = @()
    if (-not $SkipBuild) { $buildArgs += '--build' }
    if (Step -No '0.2' -Title '一条命令起网关 + 双 Mock + Redis + Prometheus + Grafana' `
        -Say @('整条链路都在容器里：两个参数完全一致的模拟推理后端，一个真实 Redis，',
               '加 Prometheus 和预装看板的 Grafana。') `
        -Expect '构建日志滚动 → 6 个容器 started') {
        & docker compose @compose up -d @buildArgs
        if ($LASTEXITCODE -ne 0) { throw 'compose 启动失败' }
    }

    if (Step -No '0.3' -Title '看容器状态：全部 healthy' `
        -Say @('网关要等两个后端 healthcheck 通过才会起来，这是有意的依赖顺序。') `
        -Expect 'gateway / mock-a / mock-b / redis / prometheus / grafana 都是 healthy') {
        & docker compose @compose ps
    }

    if (Step -No '0.4' -Title '看网关启动日志：配置路径、监听端口、实例注册' `
        -Say @('这里能看到网关读的是容器内的配置，两个实例已注册。') `
        -Expect 'listen 0.0.0.0:8080 与实例注册信息') {
        & docker compose @compose logs --tail 40 gateway
    }

    if (Step -No '0.5' -Title '预热：先打一条请求，让 Embedding 模型完成首次加载' `
        -Say @('第一条请求会触发 Embedding 服务加载模型，可能要几秒。',
               '正式开录前先打一条，避免视频里出现一次莫名的等待。') `
        -Expect '返回 200；这条不进成片' -NoRecord) {
        $warm = '{"model":"' + $model + '","messages":[{"role":"user","content":"预热"}],"max_tokens":8}'
        & curl.exe -s -o $null -w "预热耗时 %{time_total} s`n" -X POST "$base/v1/chat/completions" -H $authHeader -H $jsonHeader -d $warm
    }
}

# ---------------------------------------------------------------------------
# 第 1 幕：接入过程
# ---------------------------------------------------------------------------
if ($From -le 1) {
    Head '第 1 幕 · 接入过程（业务方视角：只改 base_url）'

    if (Step -No '1.1' -Title '存活与就绪探针' `
        -Say @('业务方接入前先看两个探针：healthz 是网关自己活着，readyz 是已经能接流量。') `
        -Expect 'healthz 返回 ok；readyz 返回 ready') {
        & curl.exe -s "$base/healthz"; Write-Host ''
        & curl.exe -s "$base/readyz"; Write-Host ''
    }

    if (Step -No '1.2' -Title '模型列表：OpenAI 兼容的第一步' `
        -Say @('SDK 初始化时第一件事就是拉模型列表，这个接口必须是 OpenAI 原样。') `
        -Expect 'object=list，模型名 qwen2.5-14b-instruct') {
        & curl.exe -s -H $authHeader "$base/v1/models"; Write-Host ''
    }

    if (Step -No '1.3' -Title '调度视图：两个实例都健康，熔断都闭合' `
        -Say @('这是网关自己看到的后端状态：健康位、熔断器、在途数、EWMA 首字延迟。') `
        -Expect 'mock-a / mock-b 的 healthy=true、breaker=closed') {
        & curl.exe -s -H $authHeader "$base/debug/instances"; Write-Host ''
    }
}

# ---------------------------------------------------------------------------
# 第 2 幕：API 调用流程（本节是全片的重点）
# ---------------------------------------------------------------------------
if ($From -le 2) {
    Head '第 2 幕 · API 调用流程'

    $body = '{"model":"' + $model + '","messages":[{"role":"user","content":"用一句话解释什么是前缀缓存"}],"max_tokens":32,"temperature":0}'

    if (Step -No '2.0' -Title '先把缓存清零，否则第一条就是命中，对比会消失' `
        -Say @('演示前必须复位，不然第一次请求直接命中，看不出加速比。') `
        -Expect '返回 enabled=true 且计数归零') {
        & curl.exe -s -X POST -H $authHeader "$base/debug/cache?action=reset"; Write-Host ''
    }

    if (Step -No '2.1' -Title '同一条请求打两次：第一次 MISS，第二次 HIT' `
        -Say @('注意响应头里的 X-Cache-Status。第一次是 MISS，走真实推理；',
               '第二次是 HIT，直接回放缓存内容。看两个耗时数字。') `
        -Expect '第一次 X-Cache-Status: MISS（约 0.3 秒）；第二次 HIT（约 0.005 秒）') {
        Write-Host ''
        Write-Host '--- 第一次 ---' -ForegroundColor Green
        & curl.exe -s -i -w "`n[耗时] %{time_total} s`n" -X POST "$base/v1/chat/completions" -H $authHeader -H $jsonHeader -d $body
        Write-Host ''
        Write-Host '--- 第二次（同一条请求）---' -ForegroundColor Green
        & curl.exe -s -i -w "`n[耗时] %{time_total} s`n" -X POST "$base/v1/chat/completions" -H $authHeader -H $jsonHeader -d $body
    }

    if (Step -No '2.2' -Title '看分层缓存统计：命中落在哪一层' `
        -Say @('L1 是进程内热缓存，L2 是 Redis 跨副本共享。两层分开统计，不是一笔糊涂账。') `
        -Expect 'lookups / hits 上升，layer_hits 里能看到 L1 与 L2 各自的命中') {
        & curl.exe -s -H $authHeader "$base/debug/cache"; Write-Host ''
    }

    # 流式：用 cmd /c 让 curl 直接写控制台，SSE 才会真的"一块一块"出现。
    # 请求体先落文件，避免 cmd 里的双引号转义。
    $streamBody = '{"model":"' + $model + '","messages":[{"role":"user","content":"分三点说明网关如何降低首字延迟"}],"max_tokens":64,"temperature":0,"stream":true}'
    $streamFile = Join-Path $bodyDir 'demo-stream-body.json'
    [System.IO.File]::WriteAllText($streamFile, $streamBody, [System.Text.UTF8Encoding]::new($false))

    if (Step -No '2.3' -Title '流式请求：SSE 逐块透传' `
        -Say @('流式是网关最容易做假的地方：整包缓冲也能看起来像流式。',
               '这里能看到 data: 事件一块一块往外吐，说明是真的边生成边转发。') `
        -Expect '连续的 data: {...} 事件逐条出现，最后以 [DONE] 结束') {
        & cmd /c "curl.exe -N -s -i -X POST $base/v1/chat/completions -H ""$authHeader"" -H ""Content-Type: application/json"" -d @tmp/demo-stream-body.json"
    }

    if (Step -No '2.4' -Title '安全门控：temperature 大于 0 时不进缓存' `
        -Say @('缓存不是无条件的。调用方显式要求随机性时，网关直接绕过缓存，',
               '响应头会写 BYPASS 而不是 MISS——这两个状态分开，是为了让压测报告能解释清楚。') `
        -Expect 'X-Cache-Status: BYPASS') {
        $randBody = '{"model":"' + $model + '","messages":[{"role":"user","content":"随机说一个数字"}],"max_tokens":16,"temperature":0.9}'
        & curl.exe -s -i -w "`n[耗时] %{time_total} s`n" -X POST "$base/v1/chat/completions" -H $authHeader -H $jsonHeader -d $randBody
    }

    if (Step -No '2.5' -Title '官方 OpenAI SDK 契约测试：证明业务方零改造' `
        -Say @('前面都是我们自己发的 curl。这一条用官方 SDK 直连网关跑 13 项契约，',
               '业务代码一行都不用改，只把 base_url 指过来。') `
        -Expect '13/13 全部 PASS；若有依赖第三个后端的用例失败，这段不进成片') {
        $env:GATEWAY_BASE = $base
        $env:GATEWAY_KEY = $key
        $env:GATEWAY_MODEL = $model
        & python tests/contract_openai_sdk.py
    }

    if (Step -No '2.6' -Title '租户级限流：超限返回 429 并带 Retry-After' `
        -Say @('连打 8 次，配额是每秒 3 次。前几次放行，后面直接拒绝，',
               '并且告诉客户端多久之后重试。') `
        -Expect '前几位 200，后面 429 且响应头有 Retry-After') {
        1..8 | ForEach-Object {
            $code = & curl.exe -s -o $null -w '%{http_code}' -X POST "$base/v1/chat/completions" -H $authHeader -H $jsonHeader -H 'X-Tenant-Id: limit-demo' -d $body
            Write-Host "  第 $_ 次 -> HTTP $code"
        }
    }
}

# ---------------------------------------------------------------------------
# 第 3 幕：并发下的响应
# ---------------------------------------------------------------------------
if ($From -le 3) {
    Head '第 3 幕 · 并发请求下的响应'

    if (Step -No '3.1' -Title "开环 $Rate req/s、50% 重复请求，压 60 秒" `
        -Say @('压测器跑在容器里，用开环定速派发：不等响应返回就按计划发下一发。',
               '这个口径很关键——闭环定并发下，命中会秒回、客户端立刻补位，',
               '后端总负载根本没降，缓存的收益会被完全抹平。',
               '这轮是一半重复请求、一半新请求，正是决赛的流量口径。') `
        -Expect "实时滚动的 TTFT / TPOT / 命中率；结束时给出 P99 与失败数为 0") {
        & docker compose @compose --profile demo run --rm demo-loadgen /app/loadgen `
            -url http://gateway:8080 -key $key -label docker-demo -concurrency 64 `
            -duration $Duration -warmup 8s -repeat-ratio 0.5 -dataset-size 100 `
            -max-tokens 48 -system-prompt-repeats 30 -tenant benchmark -rps $Rate `
            -csv /tmp/demo.csv
    }

    if (Step -No '3.2' -Title '压测后立刻看缓存总账' `
        -Say @('命中 HIT、合并 MERGED、未命中 MISS 是三件事，分开统计，',
               '不能混成一个"命中率"。') `
        -Expect 'lookups 大幅上升，hits 与 hit_rate 同步可见') {
        & curl.exe -s -H $authHeader "$base/debug/cache"; Write-Host ''
    }
}

# ---------------------------------------------------------------------------
# 第 4 幕：可视化
# ---------------------------------------------------------------------------
if ($From -le 4) {
    Head '第 4 幕 · 可视化监控面板'

    if (Step -No '4.1' -Title '打开 Grafana（http://127.0.0.1:3000，匿名只读）' `
        -Say @('看板是 compose 预装的，不用手工导入。',
               '把浏览器拖到右边，左边再跑一轮压测，就能看到指标跟着流量走。') `
        -Expect 'RouteCache 看板加载出图，QPS / P99 / 命中率面板有数据') {
        Start-Process 'http://127.0.0.1:3000'
    }

    if (Step -No '4.2' -Title '再压一轮，让看板动起来（建议压满 3 分钟）' `
        -Say @('静态截图没有说服力，评委要看的是曲线随负载起伏。',
               '这段建议用 3 分钟压测，画面左右分屏：左边压测输出，右边 Grafana。') `
        -Expect 'QPS 抬头、P99 曲线变化、缓存命中率面板同步上升') {
        & docker compose @compose --profile demo run --rm demo-loadgen /app/loadgen `
            -url http://gateway:8080 -key $key -label grafana-demo -concurrency 64 `
            -duration 180s -warmup 8s -repeat-ratio 0.5 -dataset-size 100 `
            -max-tokens 48 -system-prompt-repeats 30 -tenant benchmark -rps $Rate `
            -csv /tmp/demo-grafana.csv
    }

    if (Step -No '4.3' -Title '收尾：清理环境' `
        -Say @('演示结束，把容器停掉。') `
        -Expect '容器停止（加 -v 会连数据卷一起删）') {
        & docker compose @compose down
    }
}

Write-Host ''
Write-Host '演示流程走完。' -ForegroundColor Cyan
