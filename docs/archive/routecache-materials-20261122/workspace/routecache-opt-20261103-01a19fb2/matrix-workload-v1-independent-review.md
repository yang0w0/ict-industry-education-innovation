已独立接受纯6000条母序列与真实C1前600条输入，不代表HTTP或性能验收。

母序列双生成字节一致，NEW/REPEAT3000:3000；四运算与四REPEAT意图各750；600/2400/4800/6000各冻结前缀均50/50。6000个规范化prompt/session均唯一，无四prime字面复用。NEW1,000,000..1,002,999的运算事实、答案和文本均与旧32768 NEW人口无交集；独立四运算oracle逐项核对，未用Mock正文证明算术正确。

每个REPEAT意图从原8192自然措辞无放回抽750，与冻结seed2026110304一致；没有parser/score/hit筛选。S4原第10个“几条数据记录”措辞仍有43条，未为命中率移除。UUID仅在session/label，不进正文。

真实C1的600条requests/labels字节等于母序列前缀；长度单位是Unicode codepoint和UTF8 byte，Qwen token长度保持null。payload固定DeepSeek33BV3/T0/max512/streamtrue，生成仍Mock20..80工作单位，不是Qwen实测或32K输入。四个独立反例（错误答案、UUID噪声、模型标签漂移、旧事实碰撞）均被拒。

60秒实际发出/完成分母必须完整报告；不能trim/refill/循环来制造实际50/50。该随机矩阵不是formal holdout；既有65536短筛与官方10分钟缺口保持独立。
