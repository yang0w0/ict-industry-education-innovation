# M11逐20项离线裁定

接受仅表示原则/产品oracle可签，不是用例通过；20项全部NOT_RUN。基础9项与新增合并稿SHA见INPUT-VERIFIED/MERGED-VERIFIED。每项完整来源SHA/行号与M4额外断言映射在同名JSON；源证据S01–S26见SOURCE-EVIDENCE/EXCERPTS。

| ID | 裁定 | 公开反例（未执行） | 处置 |
|---|---|---|---|
| V01 | 需澄清 | role-only→content:[""]→message.content JSON整答：891旧parts规则把非空数组算visible，JSON整答却不是SSE delta事件。 | 保留second-choice/parts/转义兼容；tool-only/JSON另标范围；不得将HTTP200或可见事件当可复用整答。 |
| V02 | 需澄清 | CR\|LF和中文UTF8三个字节分三片；同一JSON分两条data。 | 冻结E按哪组owned字节计、至少一个空格规则与旧TrimSpace观察实现差异；独立CR仍不扩支持。 |
| V03 | 接受 | data:{"choices":[{"delta":{"content":"A"}}]} 后再data:{}，双JSON连接后整体无效。 | 原字节透传；坏事件后合法事件若无首次性遮蔽才可成为first；仍需未来验证。 |
| V04 | 需澄清 | 首事件E+1且含A，下一小事件B：不能将B回填为精确first O。 | E/J/depth是合并提案未落地；具体编码bytes/分隔符/额外backing与首次后溢出规则待签。 |
| V05 | 接受 | 跨B的同一片还含有效usage/timings，后面DONE：不能连尾计量一起跳过，也不能缓存半份。 | 这是接受的目标契约；891 collector overflow后立即return，不能说已有该能力。 |
| V06 | 需澄清 | 一条合法data行远超Cb/E/B，随后小事件：ReadBytes和live pending可先分配整行/帧。 | 普通流功能与内存证明分验；不暂缓所有普通/直播，单列超大帧和全量cap证明。 |
| V07 | 接受 | 正文前缀已可写而下一chunk被gate；分隔符若尚未到，允许W先于O，R仍未派发。 | 完整事件才定O；保留buffered-only Peek语义，不把首行ttft_ms当合格正文。 |
| V08 | 需澄清 | D=0，headers=10ms、正文边界=20ms、MISS=50ms（纯设计时刻）：C前sink看不到origin。 | 891 observer在finishPending之后；新的pump安装点与owner接口待实现，既有111不证明此调度。 |
| V09 | 需澄清 | lookup未决且Q满；下游Write也阻塞，Cancel唤醒queue却不能证明Write返回。 | 分开queue唤醒、Read abort、真实Write deadline与Join；不许诺有限总退出时间。 |
| V10 | 接受 | 同一headers领先：非lookupPriority modular可原样C=origin；staged/legacy仍可等合法HIT。 | 保护24原反控设计与各自原mode；历史24无O，不能称891新方案已实测保住24。 |
| V11 | 需澄清 | HIT分别在Do前、headers后、Read阻塞与Q满时到；只保留事实O，final原因cache_selected。 | Cancel需非drain的abort解除读阻塞，再pumpJoin/实际Close；lookupJoin与readerJoin分栏，Close调用次数不等于有效收尾次数。 |
| V12 | 冲突 | complete_replay Write失败→handleClientGone→finish→releaseSchedulerSlot；响应Close在外层defer，reader也先defer归池。live leader断开另一个subscriber仍存活。 | 不改代码：登记静态顺序冲突；Cancel不承诺打断任意Write，leader取消不等于producer取消。 |
| V13 | 需澄清 | DONE后HTTP trailer永不结束；或已发200后读错，日志502不能变更线上的200；JSON整答本来无DONE。 | 保留原终止空行；明确protocol、wire status、delivery status、Close有效一次与实际join；非正常分支顺序另见V12。 |
| V14 | 需澄清 | 有效timings后再来包含timings但schema无效的事件，当前只存最后contains payload；新提案last-valid不同。 | 首有效/末有效与最终完整性需分开，尾元数据边界止于哪一terminal待签，不能从O造TPOT。 |
| V15 | 需澄清 | backend_id相同但generation g1→g2；最终fields只留后一次选点，不能回填前一次attempt；45历史cold均无有效TTFT。 | 在Do入口复制选点快照的backend/model/generation；registry epoch和跨request唯一序号由M4/协调定义，未知禁止反馈。 |
| V16 | 需澄清 | 先Write事件前缀、marker256槽耗尽、随后ReadSlice buffer复用：W可UNKNOWN，业务仍应按序。 | marker丢失仅丢W/F映射不必自动抹掉独立已知O；若同时丢首次事件身份才firstness UNKNOWN，合并稿需细分。 |
| V17 | 接受 | 只有服务端Flush，无客户端probe；或重启/独立Mock墙钟与网关elapsed混合。 | R=null；F不当R，不做跨域差，不用P/commit刷新O年龄；节点生成时刻UNKNOWN。 |
| V18 | 冲突 | 合法巨帧跨多Read；现pending先Write再校限，完整帧可能先被复制发布；prefix不完整时新latejoin不能从中间接入。 | 给出A明确oracle与配置cap条件；fragment journal B仅暂缓该新协议/巨帧场景，不把整个live标未解决；新训练聚合scope另裁。 |
| V19 | 未覆盖 | 完整JSON已在resp.Body，客户端短写/错误；M11当前只记error后仍可能按完整源2xx作缓存准入；一个live subscriber失败而其他成功。 | 成功HTTP200、W/F或收到部分正文都不作整答/成功交付证明。区分源material资格、server写完、R、M4 final，不能新增未授权的全局cache策略。 |
| V20 | 需澄清 | origin小流先DONE且lookup仍pending：资源可闭，队列须独立owned；cache胜出丢弃，MISS再交付。 | J128KiB/depth64/CPU账仍提案；selection锁内禁止Close/Join/阻塞回调。总Join时限与lookup/reader barrier分开定义。 |
