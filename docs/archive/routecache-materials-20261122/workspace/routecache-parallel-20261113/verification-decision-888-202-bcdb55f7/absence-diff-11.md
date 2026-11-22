# 11项缺失见证精确差异

|行|目标绝对路径|共同/最近父|前后identity|变化字段|旧政策结果|
|---|---|---|---|---|---|
|A01|`local-input/authority`|`C:\`|相同|无|UNCHANGED_PARENT_WITNESS|
|A02|`local-input/RouteCacheWriteProbe-b7e4c0a95d31f2687ac40e1b93d5f726`|`local-input/Temp`|相同|directory_stamp|FAIL_PARENT_WITNESS_CHANGED|
|A03|`workspace/routecache-opt-20261103-01a19fb2\c32-final-execution-r11-20261108`|`workspace/routecache-opt-20261103-01a19fb2`|相同|无|UNCHANGED_PARENT_WITNESS|
|A04|`local-input/20261108`|`C:\`|相同|无|UNCHANGED_PARENT_WITNESS|
|A05|`workspace/routecache-opt-20261103-01a19fb2\c32-final-execution-r13-20261108`|`workspace/routecache-opt-20261103-01a19fb2`|相同|无|UNCHANGED_PARENT_WITNESS|
|A06|`local-input/20261108`|`C:\`|相同|无|UNCHANGED_PARENT_WITNESS|
|A07|`workspace/routecache-opt-20261103-01a19fb2\final888-execution-20261113-02-db7851d3c67f`|`workspace/routecache-opt-20261103-01a19fb2`|相同|无|UNCHANGED_PARENT_WITNESS|
|A08|`workspace/routecache-opt-20261103-01a19fb2\final888-execution-20261113-02-db7851d3c67f\disks`|`workspace/routecache-opt-20261103-01a19fb2`|相同|无|UNCHANGED_PARENT_WITNESS|
|A09|`local-input/20261113-02-db7851d3c67f`|`C:\`|相同|无|UNCHANGED_PARENT_WITNESS|
|A10|`local-input/authority`|`C:\`|相同|无|UNCHANGED_PARENT_WITNESS|
|A11|`local-input/RouteCacheWriteProbe-db7851d3c67f48a7822631d409d26ac4`|`local-input/Temp`|相同|directory_stamp|FAIL_PARENT_WITNESS_CHANGED|

两项变化的共同父与原始值：

```json
{
  "common_changed_parent": "local-input/Temp",
  "common_parent_identity_exact": [
    "6404822515981486216",
    "1688849860452377"
  ]
}
{
  "directory_stamp": {
    "before": [
      134390484280086605,
      134390484280086605,
      48
    ],
    "after": [
      134390484681648662,
      134390484681648662,
      48
    ]
  }
}
```

11条前后目标集合相同，9条父见证完全相同，2条仅directory_stamp变化。记录没有精确子项名称查询/错误码、写入事件、writer PID或变更日志。只能归因到Temp父见证变动，不能归因到某进程、探针创建/删除或本次scanner写入。

既有absence_stable=false和READ_WINDOW_FAIL_RETAINED保持。两时点缺失不等于全窗口持续缺失或零增长；未来新子项协议不能追认本次PASS。
