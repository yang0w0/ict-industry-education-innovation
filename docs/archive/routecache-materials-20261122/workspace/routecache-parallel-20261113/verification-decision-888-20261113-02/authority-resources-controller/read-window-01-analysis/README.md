# read-window-01离线归因与collector契约

18/18错误对应旧R12的9阶段data/report挂载计划；但当前target/GUID/权限和完整子树计数未被观察。11项缺失见证前后均11条，9条完全相同，2条仅共享Temp父的directory_stamp变化。原资源窗口FAIL保留，写入者UNKNOWN。

|文件|内容|
|---|---|
|MOUNT-MAPPING-18.md / .json|18行来源映射，逐项列旧plan/manifest、原错误索引、C namespace对象、E backing、POINT/provider时间和证明层级|
|MOUNT-IDENTITIES-18.md|18行fileID、EOF及footer完整原值，和上述JSON对应|
|ABSENCE-DIFF-11.md / .json|11行前后原值及精确差异；两个probe共同父identity和stamp原始值|
|COLLECTOR-DESIGN.md|完整计数、typed挂载闭环、防环/越界、alias/物理单位去重、精确子项absence与continuous边界|
|COLLECTOR-CONTRACT.proposed.json|唯一可审新契约；未采用、未实现、未运行|
|NEXT-DECISION.json|单一离线协议决定及M1—M4原件缺项；不申请机器票|
|SOURCE-INDEX.json / SOURCE-READONLY-PROOF.json|原件路径/SHA、各自时点及前后字节不变核验|
|DELIVERY-SHA256.json|本analysis文件的SHA清单|
|NEXT-EXECUTION-PROMPT.txt|接替提示词|

核心SHA256：

```text
原RETURN   e073f4cacbf60b574c6b5bee79213ffae16b1790d0cc8370dfb8bd2d0dab97e4
新契约     afbf6803f4b53675458c0932747ddc263d0012f3b4c38e67ad674670c82d1828
下一决定   9d434992cca75f6071fc5bacd422620f3b7ea378f6f4343735a40f9ab8f093d7
旧R12计划  8ae8da71ea26815bc3ba391be556778557b60f9c3fe4b2d7a74a25f8a836470f
旧manifest 1fd12a9d2777ba0a70c7213b3706f369fbc77b031911abb6ccfe26e9d8961c3f
```

下一决定仅为：是否采用精确新契约或给完整替换，以便下一份离线实现审阅。现有证据无法替代fresh重解析target/实际volume-to-backing/权限闭环、名称级缺失原始结果、完整当前枚举或持续事件覆盖。先定计量与证据语义，再证明新观测不可替代，才向组长提交一个合并的具体实测决定；没有原样复扫或新的可执行测量命令。

本轮只读取已有文件并生成本子目录工件。没有导入/执行collector、查询当前target/进程/卷、运行probe/RAM/HTTP/Go/native，也没有修改生产、原101封存包或read-window-01原件。旧allocation/模拟数不补计，已知路径不白名单；冻结增长/连续门/新quota独立。财务不在本线重复核算。

离线验证：

```powershell
python -B 'workspace/routecache-parallel-20261113\verification-decision-888-20261113-02\authority-resources-controller\read-window-01-analysis\verify_analysis.py'
```

该命令仅核已存字节与18/11/2/9推导，不进行采集。实际输入都带自己的时间和证明边界，不能拼接成同刻实物闭环或追认原FAIL为PASS。
