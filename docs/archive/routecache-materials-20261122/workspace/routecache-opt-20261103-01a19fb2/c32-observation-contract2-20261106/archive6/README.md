# 当前追加授权的精确六份归档工具（尚未执行）

source-plan/authorization属于本次新授权；旧proposal及proposed map保持其历史未授权状态与SHA。prepare只读取schema、授权、固定运行时与旧元数据，不打开六份原文。inspect不处理原文。

实际archive必须由根控制器在OFFLINE最终PASS之后显式触发，且提供已哈希receipt，其offline_validation_passed=true、contract_freeze_sha256及archive_plan_sha256匹配。CLI还绑定source-plan及authorization SHA；不接受目录、候选池或第七份。失败不自动重试，所有剩余原件/目标/失败现场保留。

复用原archive_exact.py未改动Batch/verify/restore核心；新导入命名空间仅添加Locked/CappedWriter同句柄allocation检查。每块写前、写后、flush/fsync、转只读及删除前都检查所有仍持有目标，各64MiB；之前目标保持被检直到整批durable receipt关闭。cap不是NTFS天然上界，超cap即保留当前原件并停止。源码不改旧工具文件。

原引擎继续执行源排他占用/普通单链接/大小/mtime/FileID/SHA，目标CREATE_NEW，压缩完整SHA/长度、完整流式解压SHA/长度，持久恢复映射/原mtime/delete-ready后才按原句柄删除。旧17归档、映射及历史SHA256SUMS在操作前后核对。实际closed geometry与fresh全库存决定后续准入，不以预测替代。

若将来归档完成，旧路径需要恢复后才可直接读取。restore --rank N --execute（同一plan/auth SHA）只向精确原路径CREATE_NEW，禁止覆盖已有原路径，核验完整SHA/长度后恢复原mtime；不承诺原FileID/ACL。
