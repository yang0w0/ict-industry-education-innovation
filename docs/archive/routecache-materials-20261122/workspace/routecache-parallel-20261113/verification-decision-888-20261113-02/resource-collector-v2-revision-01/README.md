# collector v2 修订01：raw tag与absence路径锚

本版只修两处独立预审问题。原`resource-collector-v2`的25文件及SHA清单`d1aa9bd5753f18b0ee5e735f16c0f85cf3c38747ae156255a5c90649ccd6f25f`保持原件；`BEFORE-REPRODUCTION.json`用原代码复现symlink tag、缺tag及无绑定parent路径均被错误接受。修订全部在本目录，无Windows/target/卷查询、采集、旧scanner或新票。

1. `collector.py::mount_chain`现在要求`raw_tag_before/raw_tag/raw_tag_after`全为实际整数DWORD，当前值必须是`IO_REPARSE_TAG_MOUNT_POINT=0xA0000003`，三个值完全相同。缺失、bool/string、symlink `0xA000000C`、未知或前后变化一律拒绝；`SUPPORTED_VOLUME_MOUNT`字符串与`raw_tag_verified=True`均不能代替原值。常量核对[Microsoft FILE_ID_EXTD_DIR_INFO](https://learn.microsoft.com/windows/win32/api/winbase/ns-winbase-file_id_extd_dir_info)。只读取官方规范作常量参考，未调用其Windows API。
2. `assess_absence`现在另需调用方提供的`scope_bindings`：目标root、declared anchor root、根identity和原33根身份引用，不能只凭record自己的路径声明。record须有绝对盘符路径；声明根到parent逐级canonical路径/前后身份、每条边的名字、父子identity、非跟随完整FOUND查询/返回对象/路径必须闭合。最后parent witness的路径/canonical/identity必须正好结束该链。两个NotFound query各自绑定同一具体parent路径和identity、精确名字与queried_path；缺字段或错链即UNKNOWN。

parent stamp变化仍独立保留`parent_changed=true`，不会抹掉有效合成子项点值，也不证明连续缺失/零增长或写入者。真实原窗口没有这些实际子项/锚链字段，回放仍FAIL/UNKNOWN，不能用补齐的合成记录回填。

|工件|用途|
|---|---|
|collector.py / fixtures.py|两处最小逻辑修复及显式合成路径/查询证明|
|provider.py / main.py|原字节沿用，默认拒绝实际采集|
|test_collector.py / test_revision.py|原18项回归+8项聚焦检查（含多组负例）|
|OFFLINE-TESTS-FINAL.log|26项通过|
|BEFORE-REPRODUCTION.json / AFTER-CONTROLS.json|原包复现及修订后4个tag/4个路径正反控|
|CLI-RESULTS.json|实际CLI结果[0,2,0,0]：默认不采集、execute拒绝、合成、固定历史回放|
|BASELINE-SOURCE.json / SOURCE-READONLY-PROOF.json|旧文件与清单原件SHA及只读核验|
|DELIVERY-SHA256.json|本修订封存清单|

验证：

```powershell
python -B -m unittest test_collector test_revision -v
python -B verify_delivery.py
```

支持的是记录证明的逻辑检查；实际provider仍DISABLED，当前33根资源完整性、M1—M4实物原件、连续门、增长、quota及正式准入均未建立。没有新采集接口实施或可执行实测命令，e94已消费票不能复用。891工作不等待本修订。
