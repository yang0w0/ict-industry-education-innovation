# 给合并合同v01的M11差量

原6481605f…与20项计划f9c1fde…原字节不改。本附件将M11最终决定交总协调统一合并新版本，不能由本审查直接开始实施。

1. 维持现行完整frame A，签普通/overlap、当前live正常与显式资源失败、prefix完整latejoin的分别oracle；只暂缓fragment B/巨帧透明与全链内存等具体新增保证，不一概缩小直播范围。
2. 已有默认S_max64、N_live64、journal1MiB、global fanout64MiB、subscriber64KiB、网络逐帧deadline5000ms有契约/转传依据；N_owner、实际运行配置值、总Join/任意Write、峰值内存仍未知。提案subscriber128KiB不能默默替换当前64KiB。
3. 强Close/pumpJoin后释放是目标；891正常DONE可定位该顺序，错误/断连finish早释放和reader归池早于外层Close存在静态冲突，不冒称已经符合。有效Close一次不等于Close API只被调用一次。
4. Cancel唤醒queue/Read不保证任意sink Write及时返回，network deadline也不是总体Join SLA；CloseInBackground无同步完成通知不可作barrier。
5. 明确JSON整答和tool-only未被SSE20覆盖。HTTP200、可见parts、完整源材料、server写完与客户端R不同，不把它们互推成整答/训练/交付成功。
6. M11已有选点generation字段，不一概UNKNOWN；需绑定到actual attempt，registry epoch及跨request唯一序号由原M4 owner补证，不能用最终request fields覆盖重试前身份。
7. 合并M01:29的marker丢失firstness规则需与M02:V16的W/F未知分开：仅丢写出候选不必丢已知reader O；真正首次身份丢失才unknown。
8. 保留24原正确HIT与45cold设计，不因headers/观察改winner，不用未来O倒灌；旧24全部O UNKNOWN，没有本轮保住24的实测。新scope及M4六额外断言仍NOT_RUN。
