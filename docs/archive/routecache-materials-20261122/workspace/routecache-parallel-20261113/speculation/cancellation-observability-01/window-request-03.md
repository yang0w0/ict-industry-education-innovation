# V03 启动修复验证：新票，原02已消费且失败归还

02实际归还原件：`evidence/native-02/WINDOW-RETURN.json`，已发布 SHA256 `9abe275ec64508ffc9c499ae916603017b82856bc92ac8715ab65f7eb6f7dee4`；补充 OS 核查另存 `WINDOW-RETURN-ADDENDUM-v2.json`，SHA `94749093d757f3337025f21cffaf2c02b4072f9c621ea927b7a54e4f40887f1f`。原件和冻结runner不再改写。该轮0/12场景、0/4Go，driver exit1，无Mock，无强杀，PID/后代/本root含gotmp残留为空、39190可绑定。

根因：01之后私有 Go 模块缓存保留只读文件；原copytree(dirs_exist_ok=True)再次覆盖相同目标时失败2103项。没有放宽权限，也没有跳过Go验证。V03仅改启动材料：从既有本线私有种子 `runtime/modcache` 复制到本次新输出 `evidence/native-03/runtime/modcache`，禁止覆盖已存在目标；按文件验证复制SHA、类型、范围与源未变化，拒绝symlink/reparse和越界，保存独立复制manifest；不读/遍历ROUTE原modcache，不chmod种子、不删旧缓存。复制计入同一次票时限并在接近deadline时停止。错误全文存文件，stdout仅有有界摘要。

独立入口：`tools/run_window_v03.py`，SHA256 `6a3ae9275cdb49de412b2330dcb2dd4f63db9a3e43e307623b1feba0157fe40b`。
复制helper：`tools/private_module_cache_v03.py`，SHA256 `2b8427c5a6e5b0d6936e4a1998f6737de2342b145d3b724e1daea6a926199886`。
Go V2 ZIP仍为 `1fda6c263718b385f826f0901731072aefbce4dfcdac22c5a2395738f3aca25c`，539文件map仍为 `1f541f6234f87e1fd3b6022040faf7f222fee4dc8c1550438e7b9adfb2cad020`。没有改Go、V2 ZIP/manifest/map、冻结02票/旧runner或05八臂。

离线仅运行5项小型临时fixture：Windows旧只读覆盖失败被真实复现；同一只读种子两次独立新目标成功；源字节/mode/mtime不变；已有目标不覆写；源/目标越界在扫描前拒绝；重叠/模拟reparse拒绝；过期复制在目标创建前停止。当前没有遍历真实私有modcache、没有Go/native/重IO。证据和最小diff：`analysis/runner-repair-03/OFFLINE-RESULT.json`、`runner-v03.diff`。

请求新的单次≤240秒票，绑定本线程、`evidence/native-03`、V03入口/helper、固定V2源/完整map、request/analyzer SHA；总协调签票经路由与性能组长转发实际唤醒后，执行：

`python -B tools/run_window_v03.py --grant <新03票绝对路径> --out evidence/native-03`

四项原窄Go调用AST逐项相同；仍仅一个私有v7 Mock39190、四场景各三次共12请求，无race/fullGo/AIPerf/Qdrant/真实模型/重试/自延票，不夹带②/①/③、Mock stream03或Root drain01。此前场景并未运行，本次是修复后首次尝试，旧02票不可复用。

RECEIPT.success只代表功能；之后必须严格 `python -B tools/analyze.py --folder evidence/native-03`，不加backend-only标志，核完整FULL_ALIGNMENT/ID/时钟/6取消样本/单位/停止/释放及missing/drop。首次失败保留新编号并立即清场归还。实际核验driver/全部Go/test/Mock及后代、本root/gotmp残留与39190，不能仅靠receipt exit字段或本地RELEASED。归还原件在全部核查完成后一次发布；发布SHA后不可原地改写，后补证据仅做引用该SHA的附件。

该文件只是新票请求，不是授权；离线fixture通过也不是实际Go或平台性能通过。
