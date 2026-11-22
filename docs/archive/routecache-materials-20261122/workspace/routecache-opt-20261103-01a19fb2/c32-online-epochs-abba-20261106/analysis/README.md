# 四网关臂后处理准备

状态：PREPARED_NOT_RUN；当前不读取本轮新性能数据、不构造指标。四臂映射和后处理/裁决输入契约在analysis-plan.json，已与runner负责人对齐；A1/B1/B2/A2全部是gateway G，不能套旧D/direct标签或硬编码旧P二进制给B。

若准入通过并实际产生四臂闭合数据，再按明确arm_label/profile与A/B二进制SHA适配原报表读取；gzip原位识别，保留全部原生字段、请求与后台工作，不复制庞大原始日志。七项裁决指标必须来自当前配对A/B，完整性先于数值。共同输入只作诊断；旧frozen A没有新accepted字段时标UNKNOWN，不推断为拒绝或缺失失败。

若存储或race准入不通过，停止在本准备状态，不为不存在的四臂创建metrics.json或verdict.json。裁决v2及合成边界验证仍是可审阅交付，旧预注册与B24不变。
