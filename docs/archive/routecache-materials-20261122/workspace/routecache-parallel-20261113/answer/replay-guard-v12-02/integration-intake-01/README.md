# 唯一891整合摄入包（未合并，未进入默认版）

canonical/source.zip 是02定向通过的原字节源包：891文件，SHA2ad1e77f4defb4d18b8f7365885acf3c5ae457fb45b1d826d0bbbdfef17709d0。它是唯一候选身份。外层transport ZIP只是容器，不能当新的源码SHA；INTAKE-MANIFEST.json有9文件完整前后SHA/bytes/职责，6改3增、882原文件字节不变。maps/before888与after891定义全量镜像。未改冻结888、活动代码/库/配置、旧gateway/mock二进制。

应用与回退仅允许本包workspaces内的独立副本，必须显式给出已核INTAKE-MANIFEST SHA。不是Git合并或上线入口，不能指向活动库。只读verify拒绝未知镜像；apply必须完整888，rollback必须完整891，任何extra/missing/drift拒绝且不写；payload本身也核SHA。9文件原子替换后复核完整镜像，失败恢复原9文件并复核，异常保留。只删除回退中原不存在的3个新增文件，不递归删除目录。

```powershell
python -B apply_intake.py materialize --manifest-sha256 <核准manifestSHA> --baseline-zip <原888源包绝对路径> --target <本包/workspaces/isolated891>
python -B apply_intake.py apply --manifest-sha256 <同SHA> --target <同独立目标>
python -B apply_intake.py verify --manifest-sha256 <同SHA> --target <同独立目标>
python -B apply_intake.py rollback --manifest-sha256 <同SHA> --target <同独立目标>
```

qa/ROUNDTRIP-RESULT.json 已实证正向891和回退888全部字节相等，8反控拒绝；没有Go/网络/服务。**源码回退会恢复888已知完整回放绕行，不能称同等正确性或运行安全退路。** 是否部署/回滚运行配置及进入默认版是独立决策，不由本入口自动执行。

证据分层：evidence/failed01保留19top/53叶7失败及API未运行，旧零时间夹具；passed02保留31top/111叶、精确新增10top/54叶全通过、有效时间/guard拒绝/过期控制、实际归还、422进程实例与UNKNOWN177/采样RSS限制、计数后处理断言校正；gate-revision保留旧02原字节及20纯Python正反控。原始NEEDS_CLEANUP及后验cleanup校正保留，历史通过不覆盖891未测项。SDK/历史888 E2E及race均明确历史身份。

后续均NOT_RUN：VALIDATION-PLAN-01与两份REQUEST给出单次scope/输入/现工具链SHA/依赖/含启动清理墙钟/CPU/RSS/磁盘/日志/停止门与归还。一次新的891原run-all提供fullGo/vet，不再重复独立全套。新Gateway和默认规划新Mock只可在获准窗构建后记录实际SHA，现在均null；旧d055不能标891。Mock28ea复用需要完整构建输入相等证明，目前不提出复用。E2E旧CGO0普通测试及race探测不是实际race；新定向CGO1/ASCII GCC计划独立，含已修TestSemanticProfileIdentityResetAndCancellation，不冒充全程序race，旧race exit1/fixture补验/RedisSKIP照旧。

E2E集成控制器由总协调安排，当前controller path/SHA未绑定，因此计划不可执行。没有联系其他线或更改验证线活动runner。04漏斗沿用组长03；08/25/26仅后续。matrix02仍绑888且NOT_RUN，891先资格再重绑，不搬888指标。所有重任务必须独立新票，已消费02票不可重用。

归档类型须分开：evidence中的历史SHA、旧源码片段和synthetic-fixtures下名为source.zip的合成测试字节不是候选；后者只是20个纯Python反控原件。唯一候选是canonical/source.zip及2ad…，transport容器SHA不用于源码比较。应用前核外部已审核的manifestSHA，容器核SEAL和FILES-SHA256，避免自引用。pack_intake.py固定顺序/时间戳/模式，可重装相同字节；封存文件漂移时拒绝静默重封。
