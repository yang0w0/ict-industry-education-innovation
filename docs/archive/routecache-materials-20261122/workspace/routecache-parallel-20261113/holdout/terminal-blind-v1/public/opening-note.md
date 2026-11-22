# 开考前附加绑定说明

开考需绑定 FINAL-SEAL.json 以及它引用的原 SEAL.json、ISOLATION-ADDENDUM.json 和 private/structural-mapping.jsonl。可在任意工作目录执行本bundle的 verify_addendum.py，只读复算原数据及结构映射。附加映射从原封存请求推导实际数值抽象消息模板族，并对非对称三边框运算保留长/宽角色；没有改写输入、GT或按结果筛题。

原 mapping.jsonl 的 template_family 为生成/分类谱系标签，不意味着不同分类一定属于不同结构模板。seed、同文对照、参数变化和同样句式的等价重排可能共享结构族；应使用附加映射核对模板族整体均在terminal_holdout，而非拿分类名冒充模板独立性。80是规范原题组件数，不是80个独立语言模板族。

继承负例oracle会连同GT计算旧题干文本；该旧文本被丢弃，未插入任何新请求。PROVENANCE-NOTE.json 对原provenance措辞作此澄清；原封存字节保留。

这些均为离线完整性/分组检查，不是候选结果。新盲集仍未开考；真正最终候选及完整配置、运行计划、依赖和独占窗口必须另行冻结。旧v7/v3原生对照票不能用于本新集。
