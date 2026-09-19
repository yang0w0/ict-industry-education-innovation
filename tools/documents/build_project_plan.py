from pathlib import Path
import os
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor


ROOT = Path(
    os.environ.get("MAAS_GATEWAY_PROJECT_ROOT", Path(__file__).resolve().parents[2])
).resolve()
if not ROOT.is_absolute():
    raise ValueError("MAAS_GATEWAY_PROJECT_ROOT must resolve to an absolute path")
OUT = ROOT / "docs" / "deliverables"
OUT.mkdir(parents=True, exist_ok=True)
OUT_FILE = OUT / "competition-plan-v1.0.docx"

NAVY = "17365D"
BLUE = "2F5F98"
LIGHT_BLUE = "EAF2F8"
PALE_BLUE = "F5F8FC"
GRAY = "666666"
LIGHT_GRAY = "F3F4F6"
BORDER = "D9D9D9"
WHITE = "FFFFFF"
BLACK = "000000"


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=110, start=130, bottom=110, end=130):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for name, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{name}"))
        if node is None:
            node = OxmlElement(f"w:{name}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_cell_border(cell, color=BORDER, size="6"):
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.first_child_found_in("w:tcBorders")
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        tag = f"w:{edge}"
        node = borders.find(qn(tag))
        if node is None:
            node = OxmlElement(tag)
            borders.append(node)
        node.set(qn("w:val"), "single")
        node.set(qn("w:sz"), size)
        node.set(qn("w:color"), color)


def set_repeat_table_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def prevent_row_split(row):
    tr_pr = row._tr.get_or_add_trPr()
    cant_split = OxmlElement("w:cantSplit")
    tr_pr.append(cant_split)


def set_run_font(run, east_asia="微软雅黑", latin="Aptos"):
    run.font.name = latin
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), east_asia)
    run._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), latin)
    run._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), latin)


def add_field(paragraph, instruction):
    run = paragraph.add_run()
    fld_char1 = OxmlElement("w:fldChar")
    fld_char1.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = instruction
    fld_char2 = OxmlElement("w:fldChar")
    fld_char2.set(qn("w:fldCharType"), "end")
    run._r.append(fld_char1)
    run._r.append(instr)
    run._r.append(fld_char2)


doc = Document()
section = doc.sections[0]
section.page_width = Cm(21)
section.page_height = Cm(29.7)
section.top_margin = Cm(2.2)
section.bottom_margin = Cm(2.0)
section.left_margin = Cm(2.4)
section.right_margin = Cm(2.2)

styles = doc.styles
normal = styles["Normal"]
normal.font.size = Pt(10.5)
normal.font.color.rgb = RGBColor.from_string(BLACK)
normal.paragraph_format.line_spacing = 1.45
normal.paragraph_format.space_after = Pt(6)
normal.paragraph_format.widow_control = True
normal_rpr = normal._element.get_or_add_rPr()
normal_rfonts = normal_rpr.rFonts
if normal_rfonts is None:
    normal_rfonts = OxmlElement("w:rFonts")
    normal_rpr.append(normal_rfonts)
normal_rfonts.set(qn("w:eastAsia"), "微软雅黑")
normal_rfonts.set(qn("w:ascii"), "Aptos")
normal_rfonts.set(qn("w:hAnsi"), "Aptos")

title_style = styles["Title"]
title_style.font.name = "Aptos Display"
title_style.font.size = Pt(25)
title_style.font.bold = True
title_style.font.color.rgb = RGBColor.from_string(BLACK)
title_style._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
title_style.paragraph_format.space_after = Pt(18)
title_ppr = title_style._element.get_or_add_pPr()
title_border = title_ppr.find(qn("w:pBdr"))
if title_border is not None:
    title_ppr.remove(title_border)

for style_name, size, before, after in (
    ("Heading 1", 16, 16, 8),
    ("Heading 2", 13, 12, 6),
    ("Heading 3", 11, 9, 4),
):
    style = styles[style_name]
    style.font.name = "Aptos Display"
    style.font.size = Pt(size)
    style.font.bold = True
    style.font.color.rgb = RGBColor.from_string(BLACK)
    style_rpr = style._element.get_or_add_rPr()
    style_rfonts = style_rpr.rFonts
    if style_rfonts is None:
        style_rfonts = OxmlElement("w:rFonts")
        style_rpr.append(style_rfonts)
    style_rfonts.set(qn("w:eastAsia"), "微软雅黑")
    style.paragraph_format.space_before = Pt(before)
    style.paragraph_format.space_after = Pt(after)
    style.paragraph_format.keep_with_next = True

for s in doc.sections:
    footer = s.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(5)
    r = p.add_run("赛题七校赛高质量建设与决赛衔接实施方案  |  ")
    set_run_font(r)
    r.font.size = Pt(8.5)
    r.font.color.rgb = RGBColor.from_string(GRAY)
    add_field(p, "PAGE")


def add_p(text="", bold_lead=None, align=None, keep=False, style=None):
    p = doc.add_paragraph(style=style)
    if align is not None:
        p.alignment = align
    if keep:
        p.paragraph_format.keep_with_next = True
    if bold_lead and text.startswith(bold_lead):
        r1 = p.add_run(bold_lead)
        r1.bold = True
        set_run_font(r1)
        r2 = p.add_run(text[len(bold_lead):])
        set_run_font(r2)
    else:
        r = p.add_run(text)
        set_run_font(r)
    return p


def add_bullets(items, level=0):
    for item in items:
        p = doc.add_paragraph(style="List Bullet" if level == 0 else "List Bullet 2")
        p.paragraph_format.space_after = Pt(3)
        for i, part in enumerate(item if isinstance(item, tuple) else (item,)):
            r = p.add_run(part)
            set_run_font(r)
            if i == 0 and isinstance(item, tuple):
                r.bold = True


def add_numbered(items):
    for index, item in enumerate(items, 1):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.left_indent = Cm(0.6)
        p.paragraph_format.first_line_indent = Cm(-0.6)
        r = p.add_run(f"{index}. {item}")
        set_run_font(r)


def add_table(headers, rows, widths=None, font_size=9.0):
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    table.style = "Table Grid"
    header = table.rows[0]
    set_repeat_table_header(header)
    for j, text in enumerate(headers):
        cell = header.cells[j]
        set_cell_shading(cell, NAVY)
        set_cell_border(cell)
        set_cell_margins(cell)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(str(text))
        set_run_font(r)
        r.bold = True
        r.font.size = Pt(font_size)
        r.font.color.rgb = RGBColor.from_string(WHITE)
        if widths:
            cell.width = Cm(widths[j])
    for i, row in enumerate(rows):
        cells = table.add_row().cells
        prevent_row_split(table.rows[-1])
        for j, text in enumerate(row):
            cell = cells[j]
            if i % 2 == 1:
                set_cell_shading(cell, PALE_BLUE)
            set_cell_border(cell)
            set_cell_margins(cell)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if len(str(text)) < 18 and j == 0 else WD_ALIGN_PARAGRAPH.LEFT
            r = p.add_run(str(text))
            set_run_font(r)
            r.font.size = Pt(font_size)
            if widths:
                cell.width = Cm(widths[j])
    doc.add_paragraph().paragraph_format.space_after = Pt(1)
    return table


def add_heading(text, level=1):
    p = doc.add_heading(text, level=level)
    p.paragraph_format.keep_with_next = True
    return p


def add_code_block(lines):
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    cell = table.cell(0, 0)
    set_cell_shading(cell, LIGHT_GRAY)
    set_cell_border(cell, "C8CDD3")
    set_cell_margins(cell, 150, 180, 150, 180)
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.15
    for i, line in enumerate(lines):
        if i:
            p.add_run().add_break()
        r = p.add_run(line)
        r.font.name = "Consolas"
        r._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "等线")
        r.font.size = Pt(8.8)
    doc.add_paragraph().paragraph_format.space_after = Pt(1)


# Cover page
p = doc.add_paragraph()
p.paragraph_format.space_before = Pt(55)
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("中国电子杯第三届高校 ICT 产教融合创新大赛")
set_run_font(r)
r.font.size = Pt(13)
r.font.bold = True
r.font.color.rgb = RGBColor.from_string(BLUE)

p = doc.add_paragraph(style="Title")
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(28)
r = p.add_run("赛题七校赛高质量建设与\n决赛衔接实施方案")
set_run_font(r)

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("MaaS 平台的智能路由与多级缓存引擎设计")
set_run_font(r)
r.font.size = Pt(14)
r.font.color.rgb = RGBColor.from_string(GRAY)

p = doc.add_paragraph()
p.paragraph_format.space_before = Pt(50)
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("团队立项  开发实施  测试验证  决赛升级")
set_run_font(r)
r.font.size = Pt(11)

p = doc.add_paragraph()
p.paragraph_format.space_before = Pt(95)
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("版本 1.0    2026 年 9 月")
set_run_font(r)
r.font.size = Pt(10)
r.font.color.rgb = RGBColor.from_string(GRAY)

doc.add_page_break()

add_heading("文档结论与使用方式", 1)
add_p("本项目应从校赛阶段直接建设为可接入真实大模型的智能 MaaS 网关。校赛使用三个可配置的 Mock 后端完成算法、缓存、故障隔离和性能仿真，同时至少完成一次小规模真实模型兼容性验证；决赛阶段只替换后端地址、接入指定 Qwen 或 DeepSeek 模型并调优参数，不重写网关主体。")
add_p("高质量校赛版本的判定标准是：系统可以一键部署、接口真实可调用、调度和缓存均有完整实现、故障场景可复现、指标可以观测、Baseline 与优化组测试方法一致、所有结论有原始数据支撑。")
add_p("本文作为团队立项和开发总方案使用。题面明确要求、推荐实现和决赛预留分别标注，避免把可选技术误认为硬性要求，也避免为堆叠技术而损害系统完成度。")

add_heading("1 软件与设备清单", 1)
add_p("本节放在文档最前，便于团队先完成开发环境准备。题面列举的技术会全部纳入项目视野，但实际主链路只采用一套稳定组合；其余技术以兼容适配、替代压测或技术对比的方式使用。")

add_heading("1.1 开发电脑需要安装的软件", 2)
add_table(
    ["分类", "软件或组件", "用途", "采用方式"],
    [
        ["基础开发", "Git", "版本管理、分支协作、提交记录", "正式采用"],
        ["基础开发", "Visual Studio Code", "Go、Python、YAML、Docker 开发与调试", "正式采用"],
        ["容器环境", "Docker Desktop 与 WSL 2", "统一启动网关、Redis、Kafka、Qdrant、监控和 Mock 服务", "正式采用"],
        ["网关语言", "Go 1.24 或稳定版", "实现高并发 OpenAI 兼容网关和调度核心", "正式采用"],
        ["AI 与测试", "Python 3.11", "Embedding、Mock 后端、Locust 和数据分析", "正式采用"],
        ["接口调试", "Bruno 或 Postman", "保存并演示 API 请求集合", "二选一，推荐 Bruno"],
        ["文档演示", "Microsoft Word 与 PowerPoint", "设计报告、测试报告和决赛答辩", "正式采用"],
        ["录制剪辑", "OBS Studio 与剪映或同类工具", "录制 3 至 5 分钟演示视频", "正式采用"],
    ],
    [2.2, 3.6, 6.1, 3.0],
)

add_heading("1.2 服务端与中间件", 2)
add_table(
    ["组件", "项目职责", "校赛", "决赛"],
    [
        ["Go Gin 或 Fiber", "网关 API、流式转发、限流、路由与管理接口", "完整实现", "原样使用并调优"],
        ["Redis", "L2 精确缓存、共享状态、分布式限流、配置版本", "完整使用", "原样使用"],
        ["Qdrant", "Embedding 向量存储与语义缓存检索", "完整使用", "按准确性调阈值"],
        ["Kafka", "异步写入访问事件、缓存反馈和审计日志，避免阻塞请求主链路", "轻量接入，可配置关闭", "规模允许时启用"],
        ["Prometheus", "抓取 QPS、TTFT、TPOT、命中率和节点指标", "完整使用", "原样使用"],
        ["Grafana", "性能监控大盘和答辩展示", "完整使用", "补充 GPU 与真实模型面板"],
        ["Qwen 与 DeepSeek", "题面指定方向的真实开源模型", "小模型完成兼容验证", "接入指定规格模型"],
        ["vLLM", "首选真实模型推理服务，OpenAI API 与 Prefix Cache", "条件允许时验证", "首选接入"],
        ["TensorRT LLM", "题面明确列举的基线推理服务之一", "接口适配与配置预留", "按现场环境接入"],
        ["SGLang", "可选模型运行时和 Radix Prefix Cache 对照", "非主依赖", "若现场允许可评估"],
    ],
    [3.0, 7.0, 3.0, 3.0],
)

add_heading("1.3 压测与分析工具", 2)
add_table(
    ["工具", "用途", "具体安排"],
    [
        ["Locust", "主压测工具", "编排 50% 重复请求与 50% 随机请求，支持流式响应和自定义指标"],
        ["wrk2", "固定请求率与尾延迟复核", "用于验证网关基础 HTTP 转发能力和 P99 延迟稳定性"],
        ["JMeter", "题面示例工具与截图材料", "建立一份等价测试计划，用于交叉验证和报告截图"],
        ["Python pandas 与 matplotlib", "结果统计和出图", "统一读取原始 CSV，生成 Baseline 与优化组对比图"],
    ],
    [3.0, 4.2, 8.7],
)

add_heading("1.4 推荐设备配置", 2)
add_table(
    ["阶段", "最低配置", "推荐配置", "GPU 需求"],
    [
        ["日常开发", "4 核 CPU、16 GB 内存、20 GB 可用空间", "8 核 CPU、32 GB 内存、50 GB 可用空间", "不需要"],
        ["校赛仿真", "同日常开发", "32 GB 内存，可稳定运行全部容器", "不需要"],
        ["真实模型联调", "云端 API 或 12 GB 以上显存", "24 GB 以上显存运行小型或量化 Qwen", "短租即可"],
        ["决赛性能验证", "服从组委会环境", "指定 PPU 或 GPU 服务器和规定模型", "由比赛条件决定"],
    ],
    [2.6, 5.0, 5.0, 3.3],
)
add_p("服务器决策：校赛前期无需租用 GPU 服务器。完成 V1 功能闭环后，再短租一台 GPU 服务器进行一到两次真实 vLLM 联调，确认流式接口、TTFT、TPOT 和 Prefix Cache 指标链路。正式决赛数据应以组委会指定环境为准。", bold_lead="服务器决策：")

add_heading("2 赛题原文要求与项目响应", 1)
add_p("命题要求围绕 MaaS 网关层优化展开。目标不是训练模型，而是在多个模型实例前设计具备推理全链路感知能力的智能交通指挥系统，降低首字延迟和每 Token 时延，提升吞吐与算力利用效率。")
add_table(
    ["题面要求", "校赛项目响应", "决赛衔接"],
    [
        ["根据显存水位和当前并发动态分配请求", "实现节点指标采集与多指标评分调度", "接入真实 GPU 或 PPU 指标并重标定权重"],
        ["重复 System Prompt 或高频问答缓存", "实现精确缓存、语义缓存和前缀亲和路由", "联动 vLLM 或 SGLang 的真实 Prefix Cache"],
        ["支持多模型动态接入", "配置驱动的后端注册、健康检查和能力标签", "更换配置接入 Qwen 或 DeepSeek 多副本"],
        ["语义智能流量分发", "Embedding 分类、请求长度估计和模型能力匹配", "根据真实 workload 更新策略"],
        ["独立部署的网关代码", "Docker Compose 一键启动、完整 README 和配置样例", "生成现场部署覆盖配置"],
        ["仿真验证", "慢节点、故障节点、负载突增、缓存命中和恢复场景", "保留同一测试脚本验证真实环境"],
    ],
    [4.4, 6.1, 5.2],
)

add_heading("3 校赛需要制作的完整成果", 1)
add_p("校赛作品不是三个 Mock 服务本身，而是一套完整的智能网关产品。Mock 服务只是用于在没有大规模算力时产生可控、可复现的实验环境。")
add_table(
    ["成果分类", "需要完成的内容", "质量要求"],
    [
        ["核心系统", "OpenAI 兼容网关、后端池、智能调度、多级缓存、限流熔断", "可运行、可配置、可测试，不使用伪代码代替"],
        ["仿真集群", "至少三个可配置 Mock 后端，支持延迟、并发、错误和前缀命中模拟", "场景可通过配置和接口复现"],
        ["真实兼容", "至少一次 Qwen 小模型或远程 OpenAI 兼容服务联调", "证明决赛替换后端无需改造主链路"],
        ["可视化", "Grafana 监控大盘和轻量管理控制台", "能解释路由原因、节点状态和缓存层级"],
        ["验证体系", "Locust 主压测、wrk2 复核、JMeter 等价测试计划", "保留请求集、配置、CSV、图表和截图"],
        ["部署工程", "Dockerfile、docker-compose.yml、初始化配置和一键脚本", "在干净电脑按 README 可启动"],
        ["提交材料", "设计报告、测试报告、源码 ZIP、演示视频", "内容与实际代码、指标和截图一致"],
    ],
    [3.0, 8.0, 4.7],
)

doc.add_page_break()
add_heading("4 总体技术架构", 1)
add_code_block([
    "调用方 / Locust / JMeter / wrk2",
    "              |  OpenAI compatible HTTP and SSE",
    "              v",
    "+-----------------------------------------------------------+",
    "| Go Smart Gateway                                          |",
    "| API接入 -> 鉴权限流 -> L1/L2/L3缓存 -> 调度 -> 流式转发   |",
    "|             |                 |             |             |",
    "|          Kafka事件        Redis/Qdrant    Prometheus       |",
    "+------------------------------+----------------------------+",
    "                               |",
    "                  +------------+------------+",
    "                  v            v            v",
    "               Mock A       Mock B       Mock C",
    "                  或           或           或",
    "               vLLM A       vLLM B       vLLM C",
    "                               |",
    "                         Qwen / DeepSeek",
    "",
    "管理控制台读取网关管理API     Grafana读取Prometheus指标",
])
add_p("部署上采用模块化单仓库和容器化服务。请求主链路保持短而稳定，Kafka 只承载异步事件，不参与同步路由决策；Kafka 不可用时网关仍能完成模型调用。Redis、Qdrant 和监控组件均可配置关闭，以便在资源有限的现场降级运行。")

add_heading("5 功能模块分类与实现要求", 1)
add_heading("5.1 API 接入与协议兼容", 2)
add_bullets([
    ("OpenAI 兼容接口：", "实现 POST /v1/chat/completions，兼容 model、messages、temperature、max_tokens、stream 等主要字段。"),
    ("流式响应：", "支持 Server Sent Events，记录首个有效 Token 的时间，客户端断开后取消后端请求。"),
    ("管理接口：", "提供节点查询、健康状态、缓存统计、路由解释和配置版本接口。"),
    ("协议预留：", "主链路使用 HTTP，内部节点状态采集可预留 gRPC 接口，响应题面对 HTTP/gRPC 的知识要求。"),
])

add_heading("5.2 后端模型管理", 2)
add_bullets([
    "从 config.yaml 加载任意数量的后端，不把三个节点写死在代码中。",
    "维护模型名称、运行时类型、上下文长度、权重、并发上限和能力标签。",
    "主动健康检查与被动失败统计结合；节点恢复后先进入半开状态，再逐步恢复流量。",
    "真实模型适配器统一兼容 vLLM、SGLang、TensorRT LLM 暴露的 OpenAI 风格接口。",
])

add_heading("5.3 智能调度", 2)
add_p("调度器首先排除熔断、超时和能力不匹配的节点，再依据预计排队时间、活跃并发占比、EWMA 延迟、错误率、显存压力、请求长度与前缀亲和收益计算综合代价。选择代价最低的节点，并保留选择原因用于控制台展示。")
add_table(
    ["调度信号", "校赛获取方式", "决赛获取方式", "作用"],
    [
        ["活跃并发与排队长度", "网关本地计数和 Mock 状态", "网关计数与推理服务指标", "避免拥挤节点"],
        ["TTFT 与 TPOT 历史", "网关直接测量", "网关直接测量", "识别慢节点和退化"],
        ["GPU 或 PPU 压力", "Mock 可配置模拟", "DCGM 或现场可用指标", "反映算力与显存余量"],
        ["前缀亲和", "Mock 前缀表和命中加速", "真实 Prefix Cache 反馈或一致性哈希", "减少重复 prefill"],
        ["请求复杂度", "输入 Token 与 max_tokens 估计", "Tokenizer 精确估计", "区分长上下文和长输出"],
    ],
    [3.2, 4.6, 4.8, 3.7],
)
add_p("建议保留四种可切换策略用于对照实验：轮询、最少连接、加权最少负载、请求特征感知综合评分。这样既有 Baseline，也能证明创新算法的增益来自何处。")

add_heading("5.4 多级缓存与前缀优化", 2)
add_table(
    ["层级", "技术", "键与策略", "目标"],
    [
        ["L1", "进程内 LRU", "规范化请求哈希，短 TTL，容量上限", "微秒级热点命中"],
        ["L2", "Redis", "跨网关共享精确结果，TTL 与版本号", "减少重复模型调用"],
        ["L3", "Qdrant 与 BGE Embedding", "模型名、租户、系统提示词域、相似度阈值", "安全复用高频相似问答"],
        ["推理层", "Prefix Cache 与亲和路由", "System Prompt 和消息前缀指纹", "减少真实模型 prefill 与 TTFT"],
    ],
    [2.2, 3.8, 6.2, 4.0],
)
add_p("缓存正确性必须优先于命中率。temperature 非确定性请求、带个人数据请求、工具调用、实时信息和明确声明 no-cache 的请求默认不进入语义缓存。缓存键需要包含模型、关键生成参数和提示词版本，防止跨模型或跨配置错误复用。")

add_heading("5.5 稳定性与安全", 2)
add_bullets([
    "基于令牌桶的 API 限流和租户配额；Redis 可用于分布式计数。",
    "连接超时、首字超时、流式空闲超时分别配置，避免一个阈值覆盖所有阶段。",
    "只在未开始向客户端输出时安全重试；流式输出后不进行无条件重试。",
    "连续失败触发熔断，半开探测成功后渐进恢复流量。",
    "日志脱敏，不记录 API Key 和完整个人提示词；配置文件提供脱敏示例。",
])

add_heading("6 可视化需要制作的内容", 1)
add_p("可视化不是比赛规定的独立产品，但它能同时支撑演示效果、性能证据和故障诊断。建议制作两套界面，职责不同。")
add_table(
    ["界面", "实现方式", "主要内容", "优先级"],
    [
        ["Grafana 性能大盘", "Prometheus 加 Grafana", "QPS、TTFT、TPOT、P99、命中率、错误率、节点负载、熔断次数", "必须优先完成"],
        ["网关管理控制台", "轻量 HTML CSS JavaScript，调用 Go 管理 API", "节点卡片、路由原因、缓存层级、最近请求、故障注入开关", "高质量校赛加分项"],
        ["API 调试集合", "Bruno 或 Postman", "普通、流式、缓存命中、故障和限流请求", "演示保障"],
    ],
    [3.0, 4.5, 7.0, 2.8],
)
add_p("管理控制台不需要做成复杂聊天 App。最有价值的页面是实时请求时间线：显示请求摘要、选择的模型节点、选择原因、是否命中缓存、TTFT 和最终状态。评委由此可以看到算法确实在工作，而不是只看到最终回答。")

add_heading("7 Mock 仿真集群设计", 1)
add_p("默认提供三个 Mock 实例是为了以最低成本覆盖正常、拥塞和故障三类状态；数量从配置读取，可扩展到任意实例。每个 Mock 都实现与真实推理服务相近的 OpenAI 接口和 SSE 流式响应。")
add_table(
    ["默认节点", "初始状态", "可注入行为", "验证目标"],
    [
        ["Mock A", "低延迟正常节点", "并发上限、逐步升压", "正常流量分配"],
        ["Mock B", "较高延迟节点", "排队增长、首字抖动", "慢节点降权"],
        ["Mock C", "不稳定节点", "超时、HTTP 500、连接中断", "熔断、转移与恢复"],
    ],
    [2.6, 3.6, 5.5, 5.4],
)
add_p("Mock 处理时间应与输入长度、输出长度和当前并发相关，并在前缀命中时降低 prefill 延迟。这样仿真数据具有因果结构，可以支撑理论分析，而不是简单随机 sleep。")

add_heading("8 校赛测试方案", 1)
add_heading("8.1 必须保留的对照组", 2)
add_table(
    ["组别", "配置", "目的"],
    [
        ["B0 直连 Baseline", "客户端直接调用后端，不经过网关", "对应题面定义的基线"],
        ["B1 普通网关", "仅转发或轮询，关闭缓存和智能调度", "测量纯网关开销"],
        ["E1 智能路由", "启用综合评分，关闭结果缓存", "隔离调度收益"],
        ["E2 多级缓存", "启用精确和语义缓存", "隔离缓存收益与命中率"],
        ["E3 完整优化", "调度、前缀亲和、缓存和熔断全部开启", "展示最终效果"],
    ],
    [3.0, 7.7, 6.4],
)

add_heading("8.2 测试场景", 2)
add_numbered([
    "固定低并发测试，测量网关自身增加的中位数延迟。",
    "并发阶梯测试，从 10、30、50 增长到 100，比较吞吐和 P99。",
    "50% 重复请求与 50% 随机新请求，持续 10 分钟，对齐决赛流量模型。",
    "长 System Prompt 与多轮上下文测试，验证前缀亲和与 TTFT 改善。",
    "慢节点注入，验证调度权重下降、P99 恢复时间和请求转移。",
    "节点故障与恢复，验证熔断、半开探测和恢复后渐进引流。",
    "Redis、Qdrant 或 Kafka 单点不可用，验证网关可降级而不阻断基本调用。",
])

add_heading("8.3 核心指标与计算口径", 2)
add_table(
    ["指标", "定义", "报告要求"],
    [
        ["TTFT", "请求发出到收到首个有效输出 Token 的时间", "报告 P50、P95、P99"],
        ["TPOT", "首 Token 后生成阶段每个输出 Token 的平均耗时", "报告 P50、P95、P99"],
        ["吞吐量", "单位时间完成请求数与输出 Token 数", "两种口径同时给出"],
        ["缓存命中率", "各层命中数除以可缓存请求数", "L1、L2、L3 分开统计"],
        ["错误率", "超时、5xx、客户端中断等失败比例", "按错误类型拆分"],
        ["优化率", "基线值减优化值，再除以基线值", "降低类指标明确方向"],
    ],
    [2.8, 7.5, 6.8],
)
add_p("公平性要求：同一模型、同一硬件、同一请求集、同一并发和同一测试时长；每组预热后至少运行三次，报告均值与波动范围。完整回答缓存命中会改变推理工作量，必须单独报告命中请求和未命中请求，不用一个综合数字掩盖差异。")

add_heading("9 校赛提交物制作清单", 1)
add_table(
    ["提交物", "题面要求", "高质量版本应包含"],
    [
        ["设计报告", "Word 与 PDF", "重要内容预览、架构、数据流、调度模型、缓存一致性、创新点、决赛升级设计"],
        ["测试报告", "Word 与 PDF", "硬件软件环境、Baseline、场景、原始数据、TTFT、吞吐、命中率、截图和图表"],
        ["源码部署包", "ZIP 完整工程", "核心代码、依赖、Dockerfile、Compose、脚本、config.yaml、测试数据和 README"],
        ["演示视频", "MP4 3 至 5 分钟", "启动、API、并发、慢节点、熔断、缓存、面板和效果对比"],
    ],
    [3.1, 4.0, 10.0],
)

add_heading("10 校赛高质量评分对策", 1)
add_table(
    ["评分方向", "建议证据", "团队动作"],
    [
        ["文档与演示", "结构清楚、数据一致、视频无故障", "每次发布固定版本号，视频与报告使用同一版本"],
        ["架构合理性", "模块边界与请求数据流清楚", "绘制同步主链路和异步观测链路"],
        ["算法先进性", "四种策略对照、综合评分解释、消融实验", "保留每次路由的候选分数与选择原因"],
        ["代码质量", "单元测试、接口测试、注释和目录规范", "CI 执行格式化、静态检查和测试"],
        ["功能完整性", "端到端可运行、流式与非流式均支持", "以验收清单逐项录屏"],
        ["部署能力", "干净环境一键启动", "安排一台未参与开发的电脑复现部署"],
        ["仿真验证", "慢节点、超时、熔断、恢复可重复", "场景参数配置化并保存原始数据"],
        ["理论分析", "排队、缓存和锁粒度对延迟的解释", "将实验结果与理论预期对应"],
    ],
    [3.0, 6.5, 7.6],
)

add_heading("11 校赛到决赛的无缝衔接", 1)
add_p("校赛代码中必须建立稳定的 Backend Adapter 边界。Mock、vLLM、SGLang 和 TensorRT LLM 只负责把统一请求转换为各自协议并上报统一指标；调度器、缓存、监控和压测不依赖具体推理引擎。")
add_table(
    ["部分", "校赛完成状态", "决赛仅需补充"],
    [
        ["网关主链路", "完整", "性能参数和连接池调优"],
        ["动态调度", "在 Mock 指标上完整验证", "接真实 GPU 或 PPU 指标、重新标定权重"],
        ["多级缓存", "完整", "按真实回答准确性调整阈值与 TTL"],
        ["前缀亲和", "指纹和路由完成", "绑定真实 Prefix Cache 行为并测 TTFT"],
        ["监控压测", "完整", "添加真实推理和硬件指标"],
        ["后端模型", "Mock 加小模型兼容测试", "替换为指定 Qwen 或 DeepSeek 多副本"],
        ["提交材料", "设计与仿真数据完整", "加入现场真实数据与匿名答辩 PPT"],
    ],
    [3.2, 7.0, 6.9],
)
add_p("决赛卓越档的题面目标是相较直连 Baseline，P99 TTFT 提升 30%，TPOT 提升 20%。校赛不能保证在未知硬件上提前达到该数值，但可以通过前缀亲和降低 prefill，通过负载感知路由降低排队与资源争用，通过缓存释放算力，为决赛调优准备三条独立路径。")

doc.add_page_break()
add_heading("12 推荐工程目录", 1)
add_code_block([
    "maas-smart-gateway/",
    "  cmd/gateway/                 Go网关启动入口",
    "  internal/api/                OpenAI兼容与管理API",
    "  internal/scheduler/          路由策略与节点评分",
    "  internal/cache/              L1 L2和语义缓存接口",
    "  internal/backend/            Mock vLLM SGLang TensorRT适配器",
    "  internal/resilience/         限流重试熔断",
    "  services/embedding/          Python Embedding服务",
    "  services/mock-model/         Python Mock推理服务",
    "  web/admin/                   轻量管理控制台",
    "  observability/               Prometheus与Grafana配置",
    "  loadtest/                    Locust JMeter wrk2与请求集",
    "  deploy/                      Dockerfile Compose与环境配置",
    "  docs/                        架构图报告素材与实验记录",
    "  tests/                       单元集成故障注入测试",
    "  config.example.yaml          脱敏配置示例",
    "  Makefile                     开发测试与部署统一命令",
    "  README.md                    一键复现说明",
])

add_heading("13 分阶段开发计划", 1)
add_table(
    ["阶段", "主要结果", "完成判据"],
    [
        ["第 1 周 基础闭环", "仓库、Compose、Go 网关、Mock、OpenAI 非流式与流式转发", "一条命令启动并返回流式结果"],
        ["第 2 周 调度可靠性", "节点管理、四种策略、健康检查、熔断、重试、限流", "慢节点和故障节点自动转移"],
        ["第 3 周 缓存", "L1、Redis、Qdrant、Embedding、前缀亲和", "各层独立开关并统计命中"],
        ["第 4 周 观测测试", "Kafka、Prometheus、Grafana、控制台、三种压测工具", "产生第一版完整实验数据"],
        ["第 5 周 真实联调", "vLLM 或兼容真实模型、TTFT 与 TPOT 实测", "更换配置即可切换 Mock 和真实后端"],
        ["第 6 周 交付打磨", "报告、视频、源码包、干净环境复现", "逐项通过校赛验收清单"],
    ],
    [3.2, 8.5, 5.4],
)

add_heading("14 团队分工建议", 1)
add_table(
    ["角色", "主要职责", "必须共同参与"],
    [
        ["网关与调度", "Go API、流式代理、调度器、熔断和限流", "架构与答辩"],
        ["缓存与 AI", "Redis、Qdrant、Embedding、缓存正确性和前缀策略", "实验设计"],
        ["测试与平台", "Mock、Docker、监控、压测、数据分析和管理台", "部署复现与视频"],
        ["文档统筹", "设计报告、测试报告、图表、材料一致性", "理解并能讲清核心代码"],
    ],
    [3.3, 8.3, 5.5],
)

add_heading("15 风险与控制", 1)
add_table(
    ["风险", "表现", "控制措施"],
    [
        ["技术栈堆叠", "组件多但主链路不稳定", "每个组件必须可关闭；先完成 Go 网关、Mock 和 Redis，再增加 Kafka 与语义缓存"],
        ["缓存答错", "相似问题误命中", "场景白名单、相似度阈值、模型和提示词版本隔离、人工准确率样本"],
        ["仿真不可信", "随机延迟无法解释", "延迟由输入长度、输出长度、并发和前缀命中共同决定"],
        ["指标口径错误", "TTFT 与 TPOT 混淆", "统一在网关和压测端实现口径校验"],
        ["决赛重构", "后端协议写死", "Backend Adapter、配置驱动和真实模型冒烟测试前置"],
        ["现场启动失败", "依赖下载或端口冲突", "镜像预拉取、离线包、健康检查和一键诊断脚本"],
    ],
    [3.2, 5.4, 8.5],
)

add_heading("16 校赛发布验收清单", 1)
add_bullets([
    "Docker Compose 在干净环境成功启动全部必需服务。",
    "普通与流式 OpenAI 请求均通过自动化测试。",
    "后端数量可通过 YAML 增删，不修改源码。",
    "轮询、最少连接、加权负载和综合评分可切换。",
    "L1、L2、L3 和前缀亲和可独立开关，并有命中指标。",
    "慢节点、故障、熔断、半开恢复和限流均有可重复演示。",
    "Grafana 大盘和管理控制台的数据与原始日志一致。",
    "Locust 的 50% 重复加 50% 随机十分钟脚本可一键运行。",
    "Baseline 与优化组使用同一请求集并保存原始 CSV。",
    "至少完成一次真实 OpenAI 兼容模型后端联调。",
    "设计报告、测试报告、源码、配置和视频内容相互一致。",
    "README 能指导未参与开发的同学完成部署和演示。",
])

add_heading("17 当前建议的项目决策", 1)
add_numbered([
    "采用 Go 作为高并发网关主语言，Python 承担 Mock、Embedding、Locust 和数据分析。",
    "采用 Docker Compose 作为校赛和决赛的共同部署基线，暂不引入 Kubernetes。",
    "默认三个 Mock 后端但支持任意数量，不把仿真环境写死为最终架构。",
    "Grafana 作为性能证据面板，轻量 HTML 管理台作为算法解释界面。",
    "Redis、Qdrant 和 Prometheus 为正式依赖；Kafka 采用可插拔异步事件链路。",
    "在校赛交付前完成至少一次真实 vLLM 或 OpenAI 兼容模型联调。",
    "所有测试从第一天就采用可复现脚本和统一指标口径，为决赛保留连续数据。",
])

add_heading("附录 A 题面提及技术的覆盖关系", 1)
add_table(
    ["题面技术或工具", "项目处理方式"],
    [
        ["Go、Java、Rust", "正式采用 Go；Java 和 Rust 作为方案对比，不重复实现主网关"],
        ["HTTP、gRPC", "HTTP/SSE 为主协议；gRPC 预留内部指标或注册接口"],
        ["OpenAI API", "作为网关外部与后端适配的统一协议"],
        ["Embedding 与向量检索", "Python BGE Embedding 加 Qdrant 实现语义缓存"],
        ["Transformer", "用于解释 token、prefill、decode、TTFT 和 Prefix Cache 原理"],
        ["Redis、Kafka", "Redis 进入同步能力；Kafka 只进入可降级的异步事件链路"],
        ["Qwen、DeepSeek", "校赛小规模兼容验证，决赛按指定环境正式接入"],
        ["vLLM、TensorRT LLM", "统一 Backend Adapter；vLLM 优先，TensorRT LLM 预留适配"],
        ["JMeter、Locust、wrk2", "Locust 主测，wrk2 尾延迟复核，JMeter 提供等价计划与截图"],
        ["Dockerfile、Compose、Shell", "同时提供 Dockerfile、Compose 和一键 PowerShell或Shell入口"],
    ],
    [5.0, 12.2],
)

add_heading("附录 B 主要依据", 1)
add_p("赛题七 MaaS 平台的智能路由与多级缓存引擎设计，中电金信软件有限公司，中国电子杯第三届高校 ICT 产教融合创新大赛命题文件，2026 年。")
add_p("注：决赛实际模型、硬件、基线口径和现场工具以组委会最终通知为准。当前架构通过配置与适配器隔离这些变化。")

# Global paragraph polish
for paragraph in doc.paragraphs:
    paragraph.paragraph_format.widow_control = True
    for run in paragraph.runs:
        if run.font.size is None:
            set_run_font(run)

# Document metadata
doc.core_properties.title = "赛题七校赛高质量建设与决赛衔接实施方案"
doc.core_properties.subject = "MaaS 平台智能路由与多级缓存引擎"
doc.core_properties.author = "项目团队"
doc.core_properties.keywords = "MaaS, 智能网关, 动态路由, 多级缓存, 校赛, 决赛"

doc.save(OUT_FILE)
print(OUT_FILE)
