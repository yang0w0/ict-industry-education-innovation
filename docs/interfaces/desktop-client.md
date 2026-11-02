# 接口文档 · M18 原生桌面验收客户端

## 职责与边界

`desktop/RouteCache.Desktop/` 为 Windows x64 WPF/MVVM 客户端，包含原生控件、图表、输入校验和管理 API 客户端。只通过 M17 服务工作；不在桌面发起模型负载、启动本地开发服务器或引用 WebView。安装器属于 M15，CI 属于 M16。

## 对外接口

API v1、DTO、时间与输入边界见 [桌面 API 合约](../desktop-acceptance/api-contract.md)。M17 认证密钥可由用户输入，本地保护存储；上游模型认证只在接入提交时发往服务端，不作为普通桌面配置持久化。开始使用稳定幂等键；网络恢复只重新订阅或查询旧身份。停止发放与有限排空由服务端控制。

真实模型/Mock 自定义测试的来源、参数、工作单位与当前状态清晰区分；回放是独立入口。标准对照无已批准准入时只读说明，不产生正式通过判定。图表与响应预览有界；无观测显示缺失，不生成假数据。活动任务关闭窗口需明确选择留后台、停止排空或取消关闭。

连接仅在当前目标及令牌验证成功后可用。编辑任一连接字段会立即释放旧 HTTP 客户端并禁用创建；异目标连接失败不会回退到旧服务器。连接页显示实际已验证目标。活动任务及未确认幂等请求期间，连接字段、全部输入/参数、导入/清空/校验及 Mock 预设同时在界面和 ViewModel 锁定；幂等恢复仅指向保存的同一服务器。

SSE 重连前通过有界 `/points?limit=3600&after_sequence=<实际最后点序号>` 恢复观测，并按真实 point.sequence / elapsed_seconds 去重。范围元数据见 M17 API 契约；snapshot_sequence 不作为已恢复点游标。窗口丢失、旧格式无序号、恢复失败或真实时间间隔缺口必须明确标记；原生图表在 gap_before 处断开线段，不插值补造缺失数据。序号超前时只读重新获取无游标保留窗，不创建新任务。

专属 hosted CI 可显式使用 `--ci-ui-scenario <absolute-config.json>`，要求 `GITHUB_ACTIONS=true`、`ROUTECACHE_CI_UI_FIXTURE=routecache-ci-ui-dedicated-v1`，配置 `fixture_id` 一致且服务器为已开放 Mock 的 dedicated loopback 资源。认证只从 `token_file` 私有文件读取，不放命令行。正常启动不进入该分支。配置含 `server_url,token_file,output_dir,session_file?,width,height,render_dpi,phase,mode,expected_task_id?,previous_process_id?`。`mode=full` 执行实际连接、原生配置、Mock 设置、通过网关 Go loadgen 的数据面板/请求正文、停止归账及历史；`mode=restart_history` 用前次同一私有 session_file 验证新进程恢复指定历史身份。

截图为原生 WPF RenderTargetBitmap 的 `native-wpf-app-render`，非 OS 屏幕截图；每图记录真实视口、像素、Actual Window DPI 与 SHA256。`render_dpi` 只是导出目标，不冒称 Windows 系统缩放。`phase=before/after` 仅标记相应实际运行，不能生成虚构前后图；本轮先运行 before，真实图审阅后才决定美化。`scenario-receipt.json` 的 success 仅在实际场景/归账有效性均满足时为 true；失败仍保留已有图和失败记录。该模式不证明键盘与关闭对话框已验收。

CI 配置 width/height 指窗口外框 DIP。CI-only 的自有窗口 max-track hook 允许真实窗口超出 hosted 桌面默认跟踪限制，不修改系统显示设置；每次截图均用 GetWindowRect/GetClientRect 和 WPF 实测尺寸交叉验证。外框达不到请求值（容差 1 DIP）则失败，不以请求值冒充实测。截图报告 outer_width_px/outer_height_px、client_width_px/client_height_px、outer_width_dip/outer_height_dip、window_geometry_verified；现有 viewport_width_dip/height_dip 指实际内容区。PNG 尺寸应为 ceil(viewport × render_dpi / 96)，并非窗口外框尺寸。根视图背景与基础 Window 样式显式指定，RTB 以不透明画布承载实际原生视图，不将透明背景显示为黑色。

自有 hook 不吞掉 WM_GETMINMAXINFO，允许 WPF 读取修改后的跟踪范围更新自身 Measure/Arrange 缓存。native resize 后只使真实 Window/Content 布局失效并重新排版，不单独把 RTB 内容按目标尺寸拉伸。Window 的 WPF 内层 BorderThickness/Padding 显式为零（OS 原生窗框仍保留），建立实际内容区等于 client 的契约。失败 receipt 额外保留 Window 的 Width/Actual/RenderSize、内容 Actual/RenderSize、PresentationSource.RootVisual 的类型/RenderSize，以及内容相对它的真实 offset；未知 offset 为 null，尺寸门禁不放宽。

## 禁止事项

不得绕过网关、把 SSE 分块当 tokenizer token、平均多个 P99、用配置并发代替 HTTP 在途，或把 Mock/回放数据包装为真实模型验收。不得在未授权的当前压测主机执行预览与构建。

## 变更记录

2026-11-02：独立开发树登记 M18，版本 0.2.0 candidate。源码与 CI 定义不构成运行、安装、高 DPI 或真实截图通过证据。

2026-11-02：候选连接身份失效/任务参数锁定与有界图表恢复修复；新增 fake HTTP / ViewModel / 点序列回归源码，待独立 Windows CI 执行，本机不构建、不运行自检或界面。
