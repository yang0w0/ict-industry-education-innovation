默认只读，不启动服务或子进程，不发网络请求，不改旧报告。`--out` 只能指定 `li31/c` 内的新文件，已存在文件会拒绝覆盖。

```powershell
python -B workspace/li31\c\audit-tools\audit_native8_passed.py native8192c
python -B workspace/li31\c\audit-tools\audit_8192c_lifecycle.py
python -B workspace/li31\c\audit-tools\audit_legacy.py
python -B workspace/li31\c\audit-tools\audit_heldout35.py
```

原始清单 SHA、同目录完整基底及 delta、文件和、输入流/批次/过滤 ID 集合、原生收据与完整来源均复算。核验的是当时全量读取物证，不额外重读已清理的数据库。源码版本按 SHA 查当前文件或保留源；D22 必须用 `b/source-versions/d22/manifest.json` 指向的 `.py.txt`，不能把 D37 当成旧执行源码。

`audit_native8_passed.py native8192` 必须失败。此正向验收器不以完整前缀读取追认 failed/aborted 组。`cli-verification.json` 保存四次成功复核及此负例；它们不增加唯一单元测试分母。

缺测及阶段范围的补充证据见 `B-native4096-missing-audit.json`、`B-native8192c-maintenance-loader-audit.json` 和各语义组独审。文件和、峰值和布局均非原子观测，不能推为严格瞬时上界或必然同存。
