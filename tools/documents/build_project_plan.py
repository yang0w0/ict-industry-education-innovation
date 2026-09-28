from pathlib import Path
import hashlib
import json
import os
import zipfile
import xml.etree.ElementTree as ET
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
OUT_FILE = OUT / "competition-plan-v1.3.docx"
SYNC_MANIFEST = OUT / "competition-plan-v1.3.sync.json"

# 这些文件共同描述方案中已实现的缓存行为。变更其中任一文件后，必须重新
# 生成 DOCX 和同步清单；CI 用该清单阻止只更新其中一处的提交。
SYNC_INPUTS = (
    Path("README.md"),
    Path("docs/architecture/2026-09-22-competition-plan-alignment.md"),
    Path("docs/interfaces/cache.md"),
    Path("docs/interfaces/config.md"),
    Path("docs/interfaces/gateway.md"),
    Path("docs/interfaces/api.md"),
    Path("docs/interfaces/tooling.md"),
    Path("tools/documents/build_project_plan.py"),
)

NAVY = "17365D"
BLUE = "2F5F98"
LIGHT_BLUE = "EAF2F8"
PALE_BLUE = "F5F8FC"
GRAY = "666666"
LIGHT_GRAY = "F3F4F6"
BORDER = "D9D9D9"
WHITE = "FFFFFF"
BLACK = "000000"


def sha256_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def document_text_sha256(path):
    """Hash visible Word text, including tables, headers, and footers."""
    namespace = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    with zipfile.ZipFile(path) as archive:
        parts = ["word/document.xml"] + sorted(
            name
            for name in archive.namelist()
            if name.startswith(("word/header", "word/footer", "word/footnotes", "word/endnotes"))
            and name.endswith(".xml")
        )
        documents = [ET.fromstring(archive.read(part)) for part in parts]
    paragraphs = []
    for document in documents:
        for paragraph in document.findall(".//w:p", namespace):
            text = "".join(node.text or "" for node in paragraph.findall(".//w:t", namespace))
            paragraphs.append(" ".join(text.split()))
    return hashlib.sha256("\n".join(paragraphs).encode("utf-8")).hexdigest()


def write_sync_manifest():
    tracked_sources = {}
    for relative_path in SYNC_INPUTS:
        absolute_path = ROOT / relative_path
        if not absolute_path.is_file():
            raise FileNotFoundError(f"同步输入不存在: {relative_path}")
        tracked_sources[relative_path.as_posix()] = sha256_file(absolute_path)

    payload = {
        "schema_version": 1,
        "generator": "tools/documents/build_project_plan.py",
        "document": "docs/deliverables/competition-plan-v1.3.docx",
        "document_text_sha256": document_text_sha256(OUT_FILE),
        "tracked_sources": tracked_sources,
    }
    SYNC_MANIFEST.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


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
    return run


doc = Document()
section = doc.sections[0]
section.page_width = Cm(21)
section.page_height = Cm(29.7)
section.top_margin = Cm(2.2)
section.bottom_margin = Cm(2.3)
section.left_margin = Cm(2.4)
section.right_margin = Cm(2.2)
section.footer_distance = Cm(0.8)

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
    r = p.add_run("RouteCache Gateway 项目说明与比赛实施方案  |  ")
    set_run_font(r)
    r.font.size = Pt(8.5)
    r.font.color.rgb = RGBColor.from_string(GRAY)
    page_run = add_field(p, "PAGE")
    set_run_font(page_run)
    page_run.font.size = Pt(8.5)
    page_run.font.color.rgb = RGBColor.from_string(GRAY)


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
r = p.add_run("RouteCache Gateway\n项目说明与比赛实施方案")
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
r = p.add_run("赛题对齐  系统设计  使用验证  决赛衔接")
set_run_font(r)
r.font.size = Pt(11)

p = doc.add_paragraph()
p.paragraph_format.space_before = Pt(95)
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("版本 1.3    2026 年 9 月")
set_run_font(r)
r.font.size = Pt(10)
r.font.color.rgb = RGBColor.from_string(GRAY)

doc.add_page_break()

add_heading("项目结论与阅读说明", 1)
add_p("RouteCache Gateway 是部署在业务调用方与大模型推理服务之间的独立网关。调用方只需把 OpenAI SDK 的 base_url 指向网关，即可获得多实例健康管理、负载感知调度、L1/L2 精确结果缓存、前缀亲和、限流熔断和可观测能力，无需修改业务请求格式。")
add_p("本项目已经形成可运行闭环：OpenAI 兼容接入、运行时模型拓扑管理、两阶段动态调度、精确缓存、跨副本防击穿、前缀亲和、Prometheus/Grafana 和固定轨迹压测均有实现与测试。校赛使用 Mock 后端验证慢节点、故障、缓存和亲和的因果关系；决赛接入组委会指定的 Qwen 或 DeepSeek 多副本后重新标定权重并生成正式性能数据。")
add_p("本方案把内容分为四种状态：已实现且可答辩、交付前必须留存的实测证据、决赛环境才能完成的验证、非必要扩展。缓存一致性已实现版本化命名空间、cache_revision 版本源、跨副本 L1 失效、旧请求写回拦截和显式回滚；真实 Redis 双副本专项测试须在可用环境执行并留存输出。ECHO-32 L3 语义缓存是最终交付必选能力，必须完成真实服务和独立语义数据集验收；Kafka、Kubernetes、请求迁移和独立 Web 管理台仍属于非必要扩展。")

add_heading("重要内容预览", 1)
add_table(
    ["评委首先需要知道", "本项目的回答", "可核验证据"],
    [
        ["解决什么问题", "传统轮询不了解实例负载、上下文容量和重复前缀，容易造成排队和重复 prefill", "同轨迹轮询与动态调度对照"],
        ["核心方法", "硬过滤后按 GPU、并发、TTFT、队列、上下文和负载门控亲和计算成本", "路由候选分数、剔除原因和响应头"],
        ["缓存如何正确", "L1/L2 只缓存确定性精确结果；前缀 KV 由推理引擎管理，网关只保持实例亲和", "HIT、MISS、BYPASS、MERGED 与层级指标"],
        ["缓存如何一致", "采用版本化命名空间、cache_revision、TTL、Redis Pub/Sub 与版本围栏的有界最终一致性", "版本切换、跨副本失效、并发旧写回和回滚测试"],
        ["学生如何完成", "Go 网关加 Mock、Redis、Prometheus 和 Grafana；Docker Compose 一键启动", "README、配置、脚本和演示录像"],
    ],
    [4.1, 8.8, 4.9],
)
add_table(
    ["评委首先需要知道", "本项目的回答", "可核验证据"],
    [
        ["当前最大风险", "Mock 容量参数已统一，但仿真曲线不能替代决赛真机成绩", "保存参数快照与原始 CSV"],
        ["一致性证据", "配置、热更新、跨副本 L1 失效和旧写回拦截已形成闭环；真实 Redis 双副本输出待留存", "一致性实现状态表、专项测试与运行输出"],
        ["决赛如何迁移", "保留网关、测试轨迹和指标口径，只替换真实后端并重新标定", "Qwen 或 DeepSeek 多副本现场数据"],
    ],
    [4.1, 8.8, 4.9],
)
add_p("阅读本方案后，应能回答六个问题：请求怎样流过网关、为什么选择某个实例、哪些请求能够缓存、模型或知识更新后怎样避免读到旧答案、怎样公平验证收益、哪些内容明确不做。第 2 节逐条对齐题面，第 4 至 8 节解释设计与实验，第 9 至 19 节用于制作比赛材料和组织团队执行。")

add_heading("1 软件与设备清单", 1)
add_p("开发环境以能复现当前仓库为准。题面列举的是知识背景和工具示例，不代表每一种技术都必须安装或实现。团队只维护一套主工具链，避免同一任务重复建设。")

add_heading("1.1 开发电脑需要安装的软件", 2)
add_table(
    ["分类", "软件或组件", "用途", "采用方式"],
    [
        ["基础开发", "Git", "版本管理、分支协作、提交记录", "正式采用"],
        ["基础开发", "Visual Studio Code", "Go、Python、YAML、Docker 开发与调试", "正式采用"],
        ["容器环境", "Docker Desktop 或兼容 Compose 环境", "统一启动网关、Redis、Prometheus、Grafana 和 Mock 服务", "正式采用"],
        ["网关语言", "Go 1.27", "实现高并发 OpenAI 兼容网关和调度核心", "正式采用"],
        ["契约测试", "Python 3.11", "运行 OpenAI SDK 契约测试和并发缓存测试", "正式采用"],
        ["接口调试", "curl 或任一 API 客户端", "演示普通、流式、缓存、限流和故障请求", "按团队习惯选一种"],
        ["文档演示", "Microsoft Word 与 PowerPoint", "设计报告、测试报告和决赛答辩", "正式采用"],
        ["录制剪辑", "OBS Studio 与剪映或同类工具", "录制 3 至 5 分钟演示视频", "正式采用"],
    ],
    [2.2, 3.6, 6.1, 3.0],
)

add_heading("1.2 服务端与中间件", 2)
add_table(
    ["组件", "项目职责", "校赛", "决赛"],
    [
        ["Go 标准 HTTP 栈", "网关 API、SSE 转发、限流、路由与管理接口", "已实现", "原样使用并调优"],
        ["Redis", "L2 精确缓存、跨副本防击穿和亲和目录共享", "已实现且可选启用", "多副本时使用"],
        ["Qdrant 或等价向量索引", "最终必选 ECHO-32 的候选检索层", "最终必选，真实服务验收未完成", "先 shadow 验收 precision、误命中率、查询 P95 与净收益，再以 enforce 正式交付"],
        ["Kafka", "异步事件候选依赖", "未纳入校赛主链路", "仅在不影响主链路时评估"],
        ["Prometheus", "抓取 QPS、TTFT、TPOT、命中率和节点指标", "完整使用", "原样使用"],
        ["Grafana", "性能监控大盘和答辩展示", "完整使用", "补充 GPU 与真实模型面板"],
        ["Qwen 与 DeepSeek", "题面指定方向的真实开源模型", "待完成一次小规模兼容验证", "接入组委会指定规格"],
        ["vLLM", "首选真实模型推理服务，提供 OpenAI API 和 Prefix Cache", "待完成冒烟验证", "首选接入"],
        ["TensorRT LLM", "可通过 OpenAI 兼容端点接入", "未做专项验证", "仅按现场环境接入"],
        ["SGLang", "可通过 OpenAI 兼容端点接入", "未做专项验证", "不作为决赛必需项"],
    ],
    [3.0, 7.0, 3.0, 3.0],
)

add_heading("1.3 压测与分析工具", 2)
add_table(
    ["工具", "用途", "具体安排"],
    [
        ["自研 loadgen", "正式性能数据", "固定轨迹、开环派发、逐请求 TTFT 与 TPOT、原始 CSV 可复算"],
        ["Locust", "满足题面工具示例和复现实验", "仓库已提供脚本；用于配置截图和交叉检查，不替代固定轨迹主测"],
        ["JMeter 或 wrk2", "可选交叉验证", "题面只写“如”，不是强制全部使用；有余力时任选一种"],
        ["表格或绘图工具", "报告图表", "读取同一份 CSV 生成 Baseline 与优化组对比图，不手工抄数"],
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
        ["重复 System Prompt 或高频问答缓存", "L1/L2 精确结果缓存与前缀亲和路由；不安全或非确定性请求绕过", "联动真实 Prefix Cache 并量化 TTFT 收益"],
        ["设计多级缓存一致性机制", "采用版本化命名空间、cache_revision、TTL、共享 L2、Redis Pub/Sub 和版本围栏；旧请求写回被拒绝", "在真实多副本网关上留存版本切换、失效传播和回滚输出"],
        ["支持多模型动态接入", "运行时注册、更新、摘除与声明式热加载；健康检查和能力边界完整", "更换配置接入 Qwen 或 DeepSeek 多副本"],
        ["基于语义的智能流量分发", "使用模型名、上下文长度、能力边界和规范化消息前缀等 AI 请求特征参与选点，不擅自替换调用方指定模型", "在真实 workload 上校准权重；跨强弱模型的质量路由另行评测"],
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
        ["可视化", "Grafana 监控大盘、管理 JSON 接口和脱敏路由解释日志", "能解释节点状态、缓存层级与路由原因"],
        ["验证体系", "固定轨迹 loadgen 主测，Locust 提供题面要求的配置与截图", "保留同一请求轨迹、配置、CSV、图表和截图"],
        ["部署工程", "Dockerfile、docker-compose.yml、初始化配置和一键脚本", "在干净电脑按 README 可启动"],
        ["提交材料", "设计报告、测试报告、源码 ZIP、演示视频", "内容与实际代码、指标和截图一致"],
    ],
    [3.0, 8.0, 4.7],
)

doc.add_page_break()
add_heading("3.1 当前状态与必须补齐项", 2)
add_table(
    ["状态", "内容", "比赛处理"],
    [
        ["已实现可演示", "OpenAI 接入、动态拓扑、两阶段调度、L1/L2、SingleFlight、前缀亲和、熔断限流、指标看板", "直接进入设计报告、视频和现场演示"],
        ["已实现但数据需重跑", "Mock 路由、缓存、亲和与 P99 对照", "使用固定轨迹重跑并保存统一参数的配置快照"],
        ["缓存一致性实现", "cache_revision、版本命名空间、L1 定向失效、Redis Pub/Sub、旧写回拦截和回滚单元测试已完成", "在可用 Redis 环境执行双副本专项并留存输出；不把未执行实测写成已验证"],
        ["语义分发口径风险", "当前使用模型、上下文、能力边界和前缀等 AI 特征，不等同于 Embedding 语义路由", "材料中标为部分覆盖；如评审明确要求向量语义，再单独立项"],
        ["校赛材料缺口", "独立设计报告 PDF、独立测试报告 Word/PDF、最终图表、3 至 5 分钟视频", "按题面清单逐项制作，不以本实施方案代替正式报告"],
        ["兼容性缺口", "真实 Qwen 或其他 OpenAI 兼容模型后端冒烟", "条件允许时短租或使用校内设备完成一次，不承诺性能成绩"],
        ["决赛现场完成", "指定 PPU 或 GPU、32K 上下文、指定模型、多副本 10 分钟压测", "仅引用现场同口径数据"],
        ["校赛明确不做", "Kubernetes、Kafka、请求迁移、自研推理内核、独立管理台", "不占校赛工期；ECHO-32 已接入但仍须真实环境验收"],
    ],
    [3.0, 9.0, 4.7],
)

doc.add_page_break()
add_heading("4 总体技术架构", 1)
add_code_block([
    "调用方 / Locust / JMeter / wrk2",
    "              |  OpenAI compatible HTTP and SSE",
    "              v",
    "+-----------------------------------------------------------+",
    "| Go Smart Gateway                                          |",
    "| API接入 -> 鉴权限流 -> L1/L2缓存 -> 调度 -> 流式转发      |",
    "|             |                 |             |             |",
    "|       Redis 共享缓存与亲和目录       Prometheus/Grafana    |",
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
    "管理 JSON 接口与路由解释日志     Grafana 读取 Prometheus 指标",
])
add_p("部署上采用模块化单仓库和容器化服务。请求主链路保持短而稳定；Redis 用于 L2 精确缓存、跨副本防击穿与亲和目录共享，但配置为 Redis 时启动失败会显式失败，避免静默退化为单机缓存。ECHO-32 只在 L1/L2 精确未命中后进入查询路径；常规交付配置默认以 enforce 运行，shadow 只用于显式的验收标定。Kafka 不进入当前主链路，避免以未验证组件稀释核心证据。")
add_heading("4.1 一次请求的完整数据流", 2)
add_numbered([
    "接入层完成业务密钥鉴权、租户识别、请求大小检查和租户与全局限流。",
    "缓存层根据租户、模型、版本、规范化消息和全部生成参数构造键；命中则直接按原格式回放。",
    "未命中时进入两阶段调度，先过滤不可用实例，再对剩余实例评分并取得准入租约。",
    "接入层把 model 映射为后端模型名，通过统一 HTTP Adapter 调用 OpenAI 兼容端点。",
    "SSE 数据逐块透传并记录 TTFT 与 TPOT；客户端取消只释放资源，不给健康实例记失败票。",
    "成功结果按门控规则写入缓存，并在成功后记录前缀与实例的亲和关系。",
    "访问日志、Prometheus 指标和调试接口共同保留缓存结论、路由原因和实例状态。",
])

add_heading("5 功能模块分类与实现要求", 1)
add_heading("5.1 API 接入与协议兼容", 2)
add_bullets([
    ("OpenAI 兼容接口：", "实现 POST /v1/chat/completions，兼容 model、messages、temperature、max_tokens、stream 等主要字段。"),
    ("流式响应：", "支持 Server Sent Events，记录首个有效 Token 的时间，客户端断开后取消后端请求。"),
    ("管理与诊断：", "提供 /admin/models、/admin/reload、/debug/instances、/debug/cache、/debug/affinity 和 /debug/ratelimit。"),
    ("协议边界：", "当前主链路使用 HTTP 与 SSE；后端 Adapter 接口允许以后增加 gRPC，但本版不把 gRPC 写成已实现。"),
])

add_heading("5.2 后端模型管理", 2)
add_bullets([
    "从 config.yaml 加载任意数量的后端，不把三个节点写死在代码中。",
    "维护对外模型名、后端模型名、上下文上限、实例 URL、权重和指标适配来源。",
    "主动健康检查与被动失败统计结合；打开熔断器后经过冷却进入半开，以连续成功次数决定是否关闭。当前没有渐进式恢复引流。",
    "HTTP Adapter 对所有 OpenAI 兼容后端一视同仁；vLLM 已有指标解析路径，其他运行时需先完成兼容测试。",
])

add_heading("5.3 智能调度", 2)
add_p("调度器首先排除不健康、熔断打开、模型缺失、上下文容量不足和已达并发上限的实例，再按 GPU 压力、活跃并发、EWMA TTFT、队列深度、上下文不匹配和前缀亲和计算综合代价。选择代价最低的实例，并保留每个候选分数与剔除原因。")
add_table(
    ["调度信号", "校赛获取方式", "决赛获取方式", "作用"],
    [
        ["活跃并发与排队长度", "网关本地计数和 Mock 状态", "网关计数与推理服务指标", "避免拥挤节点"],
        ["TTFT 历史", "网关测量并用 EWMA 平滑", "同一口径", "识别慢节点和退化"],
        ["GPU 或 PPU 压力", "Mock 可配置模拟", "DCGM 或现场可用指标", "反映算力与显存余量"],
        ["前缀亲和", "Mock 前缀表和命中加速", "真实 Prefix Cache 反馈或一致性哈希", "减少重复 prefill"],
        ["请求复杂度", "启发式估算上下文 Token", "可换成真实 tokenizer", "过滤上下文容量不足实例"],
    ],
    [3.2, 4.6, 4.8, 3.7],
)
add_p("当前实现保留两种可切换策略：round_robin 作为不读取任何信号的消融基线，lowest_cost 作为两阶段调度（硬过滤、准入租约、多因子成本评分和小分差随机打散）。最少连接与加权负载是成本函数中的可解释因子，不虚构为已实现的独立策略；若后续新增策略，必须补齐独立配置、测试和消融数据。")
add_p("默认成本可写为 C = 0.25G + 0.25N + 0.20T + 0.15Q + 0.15M - 0.20A。G、N、T、Q、M 分别是归一化 GPU、并发、TTFT、队列和上下文成本；A 是经过负载门控后的亲和奖励。各项均限制在 0 至 1，权重来自配置，答辩时必须配合一条真实路由明细解释，而不是只展示公式。")
add_p("亲和奖励不会无条件压过负载。实例越接近饱和，A 越小；这样既保留 KV 前缀复用，也避免热点 System Prompt 把所有请求持续推向同一节点。这是本项目最适合比赛讲解的改进点，因为它同时回应了题面的动态负载和 Prefix Cache。")

doc.add_page_break()
add_heading("5.4 多级缓存与前缀优化", 2)
add_table(
    ["层级", "技术", "键与策略", "目标"],
    [
        ["L1", "进程内 LRU + TinyLFU 准入", "规范化请求哈希，短 TTL、容量上限；首次进入 L2，达到频率门槛后提升", "微秒级热点命中，隔离扫描流量"],
        ["L2", "Redis", "跨网关共享精确结果，TTL 与版本号", "减少重复模型调用"],
        ["L3（ECHO-32，最终必选）", "Embedding、稀疏检索与重排", "证据约束、多信号判定；常规配置默认 enforce，shadow 仅验收标定", "服务语义复述；真实环境验收通过后以 enforce 交付"],
        ["推理层", "Prefix Cache 与亲和路由", "System Prompt 和消息前缀指纹", "减少真实模型 prefill 与 TTFT"],
    ],
    [2.2, 3.8, 6.2, 4.0],
)
add_p("缓存正确性必须优先于命中率。精确缓存键包含租户、模型、规范化消息、全部生成参数和稳定的 cache_revision 版本来源；temperature 非确定性请求、工具调用和敏感内容默认绕过。ECHO-32 是最终交付必选 L3，尚未完成独立数据集和真实服务验收前不能把“相似”当作“相同”，也不能将 Mock 或单元测试结果写成赛场性能结论。")
add_p("结果缓存与 Prefix Cache 是两套机制。L1/L2 保存最终回答，适合完全相同且确定性的请求；推理引擎的 Prefix Cache 保存 KV 状态，适合共享长 System Prompt 但问题不同的请求。网关不复制 KV，而是用前缀指纹把请求尽量送回可能持有 KV 的实例。答辩中必须明确区分，否则评委会认为把普通响应缓存误写成前缀缓存。")
add_p("并发相同请求由进程内 SingleFlight 合并；Redis 模式再用带租约的分布式锁避免多个网关副本重复推理。推理结果先写 L2；L2 命中只有在近期频率达到门槛、且不弱于 L1 的 LRU 尾部候选时，才提升到 L1。频率由有界 Count-Min Sketch 估计并周期性衰减，因此一次性扫描流量停留在 L2，不挤掉本机热点。将 cache.l1.admission.enabled 设为 false 可保留无条件写 L1 的消融基线。Redis 运行期故障按缓存未命中处理，不阻断主调用；但配置明确选择 Redis 而启动时无法连接，则快速失败，防止多副本语义被静默破坏。")

add_heading("5.4.1 ECHO-32：32K 长上下文语义缓存（已接入 待验收）", 3)
add_p("ECHO-32（Evidence-Constrained Hybrid Optimization）面向决赛 32K 长上下文和“50% 重复主要是语义复述、字节完全相同极少”的流量，不依赖 L1/L2 精确键来决定命中。32K 是现场标定长度而非算法上限：首次回源完成后，异步把历史上下文分为受控 token 窗口，生成 Context Profile，包括块向量、稀疏词项、会话状态、日期/实体/金额/版本/否定等关键槽位，以及租户、模型、输出约束和知识修订摘要。这样不在每个请求上重嵌入完整 32K，也不把首请求变慢。")
add_table(
    ["阶段", "算法", "长上下文与正确性控制"],
    [
        ["候选检索", "只嵌入当前问题；Dense Top-20 + BM25 Top-20，以 RRF 融合为 Top-10", "问题语义负责召回，Context Profile 的证据块负责确认；向量索引可由 Qdrant 或等价实现替换"],
        ["精排判定", "对 Top-5 做交叉重排；S = wq·问题语义 + we·证据覆盖 + ws·会话状态 + wk·关键槽位", "租户、模型、输出约束、知识修订必须一致；关键槽位冲突、分数不足或 Top-1/Top-2 margin 不足即回源"],
        ["时延保护", "Embedding、检索与重排设总预算", "排队、超时、依赖异常时 failure-open 回源，不让语义检索本身拉高 P99"],
        ["成本淘汰", "语义簇价值 = 衰减命中频率 × 预计节省 PPU/GPU 时间 × 答案质量 − Embedding/存储成本", "小比例探索保留不确定高价值簇；不用单纯 LRU 把高收益长上下文条目淘汰"],
    ],
    [2.4, 7.2, 7.0],
    font_size=8.5,
)
add_p("验收标定先用显式 shadow：记录“本会命中的候选”、证据、分数、回源答案与离线标签，但不返回语义缓存答案；达到精度、误命中、查询 P95 和净收益门槛后，常规交付配置默认以 enforce 运行。ECHO-32 是最终交付必选能力，专项轨迹固定为 50% 以改写、指代和上下文变体为主的语义复述与 50% 语义新问题，禁止字节相同 prompt，并加入同主题但日期、实体、金额或否定词不同的 hard negative。报告同时给出总体与仅回源请求的 P99 TTFT、TPOT、吞吐、语义命中精度、误命中率、查询 P95、节省 PPU/GPU 时间、Embedding/索引成本和净收益；缓存回放的低 TPOT 不能解释为模型 decode 加速。阈值、容量、预算和版本边界均由已冻结的配置契约提供；只有真实双面对照产生的验收产物才能把 L3 列为稳定能力。")

add_heading("5.5 缓存一致性模型与失效机制", 2)
add_p("一致性目标：结果缓存不追求跨副本强一致事务，而采用可说明、可测量的有界最终一致性。新版本流量不得读取旧版本结果；运行中的旧请求不得把结果写入新版本命名空间；共享存储故障不能阻断正常推理。", bold_lead="一致性目标：")
add_table(
    ["一致性对象", "当前实现", "交付前证据"],
    [
        ["缓存身份", "租户、模型、规范化消息、生成参数和 cache_revision 参与确定性键；配置与热更新统一提供 revision", "保存版本切换配置与请求结果"],
        ["L1 进程缓存", "版本切换定向失效本副本 L1；通知丢失时短 TTL 限制最大陈旧窗口", "两个副本预热后观察失效传播"],
        ["L2 Redis", "跨副本共享、服务端 TTL、命名空间隔离；新版本只访问新命名空间，旧空间按 TTL 保留", "保存 Redis 双副本运行输出"],
        ["并发写回", "进程内 SingleFlight 与跨副本租约锁；Store 在写回前复核版本围栏，旧结果只返回原请求", "慢请求跨越版本切换的专项结果"],
        ["运维与回滚", "受鉴权的模型更新或 reload 会先激活版本围栏；重新激活目标 revision 即可回滚", "升级 r1 到 r2 再回到 r1 的专项结果"],
        ["可观测与验证", "l1_invalidations 与 stale_store_rejected 提供诊断；单元和全仓测试已通过", "真实 Redis 双副本专项测试输出"],
    ],
    [3.4, 6.3, 7.8],
    font_size=8.6,
)
add_p("推荐更新顺序是：先生成新的修订号并切换缓存命名空间，再让新拓扑接收流量；向所有网关副本发布失效事件；最后异步清理旧 L2 命名空间。失效通知丢失时，副本最多在 L1 TTL 内保留旧条目，但新请求仍应通过版本校验拒绝旧条目。")
add_p("Redis 运行期不可用时，网关把 L2 操作视为未命中并回源推理，不回退读取旧命名空间。对知识更新、合规撤回等要求立即生效的场景，应先切换修订号并临时绕过缓存，直到所有副本确认新 epoch。")
add_p("Prefix Cache 的一致性与结果缓存不同。KV 状态由推理进程管理，模型重启或替换后自然消失；过期的亲和记录最多造成一次选点不优，不会返回错误答案。网关仍应在实例下线、模型修订变化和亲和 TTL 到期时清理目录，避免长期把请求引向已经没有该前缀的实例。")

add_heading("5.6 稳定性与安全", 2)
add_bullets([
    "租户和全局两个层级同时限制 QPS 与并发；当前计数在网关进程内，不宣传 Redis 分布式限流。",
    "连接建立、响应头和请求上下文分别控制超时；HTTP Client 不设置会误伤长流式回答的总超时。",
    "只在未开始向客户端输出时安全重试；流式输出后不进行无条件重试。",
    "连续失败触发三态熔断，半开探测达到连续成功阈值后恢复；比赛版本保持这一可解释状态机。",
    "日志脱敏，不记录 API Key 和完整个人提示词；配置文件提供脱敏示例。",
])

add_heading("6 可视化需要制作的内容", 1)
add_p("可视化不是比赛规定的独立产品，但它能同时支撑演示效果、性能证据和故障诊断。现有 Grafana、管理 JSON 接口和路由解释日志已经足够形成证据闭环。")
add_table(
    ["界面", "实现方式", "主要内容", "优先级"],
    [
        ["Grafana 性能大盘", "Prometheus 加 Grafana", "QPS、TTFT、TPOT、P99、命中率、错误率、节点负载、熔断次数", "必须优先完成"],
        ["管理控制台（可选）", "轻量 HTML CSS JavaScript，调用既有管理 API", "节点卡片、路由原因、缓存层级和最近请求", "非校赛阻塞项"],
        ["API 调试集合", "Bruno 或 Postman", "普通、流式、缓存命中、故障和限流请求", "演示保障"],
    ],
    [3.0, 4.5, 7.0, 2.8],
)
add_p("校赛答辩以 Grafana、管理 JSON 接口、脱敏路由解释日志和脚本复现为证据面；这些能力已可展示。若工期允许再做管理控制台，它只能复用既有数据接口，不能侵入请求主链路或替代可复算的原始数据。")

add_heading("7 Mock 仿真集群设计", 1)
add_p("Docker Compose 提供三个 Mock 实例，用于覆盖正常、拥塞和慢节点；本地一键脚本默认启动两个。实例数量由配置决定，不写死在网关里。每个 Mock 都实现 OpenAI 兼容接口、SSE、健康检查、vLLM 风格指标和运行时故障注入。")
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
add_p("实验口径前置条件：Mock 后端的 queue-threshold 与 max-inflight 已在代码默认值、启动脚本、Compose 和压测脚本中统一为 16 / 200；每次运行仍须把实际取值写入配置快照。Mock 曲线用于证明功能因果，不能替代决赛真机成绩或跨批次横向比较。", bold_lead="实验口径前置条件：")
add_heading("8.1 必须保留的对照组", 2)
add_table(
    ["组别", "配置", "目的"],
    [
        ["B0 直连 Baseline", "客户端直接调用后端，不经过网关", "对应题面定义的基线"],
        ["B1 普通网关", "仅转发或轮询，关闭缓存和智能调度", "测量纯网关开销"],
        ["E1 智能路由", "启用综合评分，关闭结果缓存", "隔离调度收益"],
        ["E2 多级缓存", "启用 L1/L2 精确缓存", "隔离精确缓存收益与命中率"],
        ["E3 完整优化", "调度、前缀亲和、缓存和熔断全部开启", "展示最终效果"],
    ],
    [3.0, 7.7, 6.4],
)

add_heading("8.2 测试场景", 2)
add_numbered([
    "固定低并发测试，测量网关自身增加的中位数延迟。",
    "并发阶梯测试，从 10、30、50 增长到 100，比较吞吐和 P99。",
    "L3 专项使用 50% 语义可复用请求与 50% 语义新请求，持续 10 分钟；前者以改写、指代和上下文变体为主，禁止逐字节相同 prompt。",
    "长 System Prompt 与多轮上下文测试，验证前缀亲和与 TTFT 改善。",
    "慢节点注入，验证调度权重下降、P99 恢复时间和请求转移。",
    "节点故障与恢复，验证熔断、冷却、半开探测和阈值式恢复；不把它写成渐进引流。",
    "Redis 运行期抖动下缓存读写失败开放、主调用不中断；配置为 Redis 时启动连接失败必须显式失败。",
    "模型修订号变化后，同一请求必须 MISS；旧命名空间不得被新请求读取。",
    "两个网关副本分别预热 L1 后切换修订号，验证失效传播和最大陈旧窗口。",
    "旧版本推理与修订号切换并发发生时，旧结果不得写入新命名空间。",
    "失效通知丢失或 Redis 中断时，验证严格新鲜度请求绕过缓存且主调用不中断。",
    "执行回滚时重新激活目标修订号，验证晚到的被回滚版本结果不能覆盖目标版本缓存。",
])

add_heading("8.3 缓存一致性验收", 2)
add_table(
    ["场景", "操作", "通过条件"],
    [
        ["版本切换", "预热旧修订号后切换新修订号并发送相同请求", "新请求为 MISS，响应和缓存键均属于新修订号"],
        ["跨副本 L1", "在两个网关副本预热后发布失效", "所有副本停止返回旧条目；通知失败时不超过声明的 L1 TTL"],
        ["并发旧写回", "让旧版本慢请求跨越版本切换后完成", "客户端可收到原请求结果，但缓存存储拒绝旧版本写入"],
        ["Redis 故障", "切换版本期间中断 Redis", "主调用回源成功，不读取旧命名空间，不静默退化为错误的共享语义"],
        ["回滚", "从修订号 r1 升级 r2 后重新激活 r1", "r2 的晚到结果被拒绝；r1 命名空间可在 TTL 内安全复用"],
    ],
    [3.2, 7.2, 7.1],
    font_size=8.7,
)

add_heading("8.4 核心指标与计算口径", 2)
add_table(
    ["指标", "定义", "报告要求"],
    [
        ["TTFT", "请求发出到收到首个有效输出 Token 的时间", "报告 P50、P95、P99"],
        ["TPOT", "首 Token 后生成阶段每个输出 Token 的平均耗时", "报告 P50、P95、P99"],
        ["吞吐量", "单位时间完成请求数与输出 Token 数", "两种口径同时给出"],
        ["缓存命中率", "各层命中数除以可缓存请求数", "L1、L2 分开统计，BYPASS 单列说明"],
        ["错误率", "超时、5xx、客户端中断等失败比例", "按错误类型拆分"],
        ["优化率", "基线值减优化值，再除以基线值", "降低类指标明确方向"],
    ],
    [2.8, 7.5, 6.8],
)
add_p("公平性要求：同一模型、同一硬件、同一请求集、同一并发和同一测试时长；每组预热后至少运行三次，报告均值与波动范围。完整回答缓存命中会改变推理工作量，必须单独报告命中请求和未命中请求，不用一个综合数字掩盖差异。")

add_heading("8.5 理论性能分析", 2)
add_bullets([
    ("排队收益：", "硬过滤和负载成本把新请求从高并发、高队列或高 TTFT 实例移开，目标是降低尾部排队时间；收益应主要观察 P95 与 P99。"),
    ("前缀收益：", "共享前缀长度为 P、未命中 prefill 单 Token 代价为 c 时，理想情况下可少做约 P×c 的 prefill；该收益主要体现在 TTFT，不应承诺同等幅度改善 TPOT。"),
    ("结果缓存收益：", "命中请求跳过后端推理，近似只承担网关查询与回放开销；总体收益取决于可缓存请求比例和命中率。"),
    ("防击穿收益：", "同键同时到达 k 个请求时，SingleFlight 的目标是把后端推理次数从 k 次降为 1 次，其余请求复用结果。"),
    ("代价边界：", "未命中请求仍承担网关解析、评分和指标记录开销，因此必须单独报告关闭缓存时的网关 P50 开销。"),
])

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
    ["题面评分项", "现有基础", "提交前动作"],
    [
        ["文档质量 10 分", "接口契约、README 和本方案结构完整", "另行生成正式设计报告和测试报告 Word/PDF，并统一版本号"],
        ["演示效果 5 分", "场景脚本、Grafana 和诊断接口齐备", "录制无剪辑跳步的 3 至 5 分钟主流程并准备现场备份"],
        ["答辩表现 5 分", "路由解释和状态边界清楚", "每名成员能回答一个模块、一个实验和一个失败案例"],
        ["架构合理性 15 分", "模块边界和完整数据流已有", "用一张主链路图讲清接入、缓存、调度、后端和观测"],
    ],
    [3.4, 7.1, 6.6],
)
add_table(
    ["题面评分项", "现有基础", "提交前动作"],
    [
        ["算法先进性 20 分", "两阶段成本调度、负载门控亲和、LRU、防击穿和有界最终一致性设计", "展示公式、决策样例、版本切换一致性测试、round_robin 对照和逐项消融"],
        ["代码规范 5 分", "Go 模块化、单测和结构门禁已有", "冻结提交后跑 go vet、go test 和结构校验"],
        ["功能完整性 10 分", "调度与缓存接口完整，流式与非流式均可用", "按验收清单录屏，不能用未实现功能填空"],
        ["配置部署 10 分", "Dockerfile、Compose、脚本与脱敏配置已有", "在未参与开发的电脑上从零复现一次"],
        ["仿真测试 10 分", "慢节点、故障、熔断、缓存和亲和场景已有", "保存统一参数的配置、轨迹、CSV 和截图"],
        ["理论分析 10 分", "第 8.5 节给出排队、prefill、缓存和击穿分析", "把每条理论预期与一张实验图对应"],
    ],
    [3.4, 7.1, 6.6],
)

add_heading("10.1 评委演示顺序", 2)
add_numbered([
    "用 30 秒说明网关位置、题面痛点和本项目边界。",
    "发送一次流式 OpenAI 请求，展示请求 ID、后端 ID、路由策略和 TTFT。",
    "注入慢节点，展示候选分数变化和流量自动转移。",
    "重复确定性请求，展示 MISS 到 HIT；并发同键请求展示 MERGED。",
    "发送共享长 System Prompt 的不同问题，展示前缀亲和与负载门控。",
    "下线实例并恢复，展示熔断、半开和恢复，不声称渐进引流。",
    "最后展示同轨迹 Baseline 与优化组图表，并定位到原始 CSV。",
])

doc.add_page_break()
add_heading("11 校赛到决赛的无缝衔接", 1)
add_p("校赛代码中必须保持稳定的 Backend Adapter 边界。当前适配器负责 OpenAI 兼容 HTTP 请求转换，负载指标已覆盖 vLLM、llama.cpp 与 Mock；SGLang 和 TensorRT LLM 需在决赛环境先做协议与指标兼容测试。调度器、缓存、监控和压测不应依赖具体推理引擎。")
add_table(
    ["部分", "校赛完成状态", "决赛仅需补充"],
    [
        ["网关主链路", "完整", "性能参数和连接池调优"],
        ["动态调度", "在 Mock 指标上完整验证", "接真实 GPU 或 PPU 指标、重新标定权重"],
        ["多级缓存", "L1/L2 精确缓存与版本一致性闭环已实现", "在真实 Redis 双副本环境执行专项测试，再按真实流量调整容量与 TTL"],
        ["前缀亲和", "指纹、负载门控和路由完成", "先以引擎侧 Prefix Cache 计数做 shadow 校准；多前缀同轨迹同时测 TTFT 与 TPOT，再决定是否保守降权"],
        ["监控压测", "完整", "添加真实推理和硬件指标"],
        ["后端模型", "Mock 加小模型兼容测试", "替换为指定 Qwen 或 DeepSeek 多副本"],
        ["提交材料", "设计与仿真数据完整", "加入现场真实数据与匿名答辩 PPT"],
    ],
    [3.2, 7.0, 6.9],
)
add_p("决赛卓越档的题面目标是相较直连 Baseline，P99 TTFT 提升 30%，TPOT 提升 20%。最终以组委会附件为准；任何百分比只取同一模型、同一后端参数、同一固定轨迹、交替运行且零失败的成对数据。校赛不能保证在未知硬件上提前达到该数值，但可以通过前缀亲和降低 prefill、负载感知路由降低排队与资源争用、精确缓存释放算力，为决赛调优准备三条独立路径。")

doc.add_page_break()
add_heading("12 实际工程目录与使用方式", 1)
add_code_block([
    "maas-smart-gateway/",
    "  cmd/gateway/                 进程装配与启动入口",
    "  internal/api/                OpenAI 接入与请求编排",
    "  internal/routing/            两阶段调度与轮询基线",
    "  internal/registry/           模型拓扑、信号与熔断",
    "  internal/collector/          健康和负载采集",
    "  internal/cache/              L1 L2、键、门控与防击穿",
    "  internal/prefix/             前缀提取与亲和目录",
    "  internal/ratelimit/          租户和全局限流",
    "  internal/backend/            OpenAI 兼容后端传输",
    "  internal/metrics/            Prometheus 指标",
    "  services/mock-backend/       可参数化 Mock 推理服务",
    "  tools/loadgen/               固定轨迹压测与原始 CSV",
    "  tools/baseline/              轮询对照网关",
    "  deploy/                      Docker Compose 与监控",
    "  tests/                       端到端、故障和压测脚本",
    "  config/                      脱敏配置样例",
    "  docs/                        契约、架构和交付材料",
    "  README.md                    运行说明与证据索引",
])

add_heading("12.1 最短使用路径", 2)
add_numbered([
    "从仓库根执行命令；脚本默认从自身位置定位项目根，仅在需要覆盖时才设置 MAAS_GATEWAY_PROJECT_ROOT。",
    "用仓库相对路径 deploy/docker-compose.yml 启动网关、Redis、三个 Mock、Prometheus 和 Grafana。",
    "把 OpenAI SDK 的 base_url 设为 http://127.0.0.1:8080/v1，并使用脱敏开发密钥发起普通或流式请求。",
    "在 http://127.0.0.1:3000 查看 Grafana，在 /debug/instances 与 /debug/cache 查看路由和缓存状态。",
    "功能回归使用 tests/run-all.ps1；性能对照必须使用固定轨迹，产物默认写入被忽略的 artifacts/，也可用绝对环境变量改到仓库外。",
])
add_p("使用建议：普通调用方只接触 OpenAI 兼容接口；运维或答辩人员才使用管理密钥访问 /admin 与 /debug。Redis 不是单机入门演示的硬前提，但多网关副本的 L2 共享、分布式防击穿和亲和目录共享需要 Redis。")

add_heading("13 分阶段开发计划", 1)
add_table(
    ["阶段", "主要结果", "完成判据"],
    [
        ["校赛证据收口", "执行真实 Redis 双副本一致性专项；冻结 Mock 容量参数、固定轨迹、配置快照与原始 CSV", "每条正确性和性能结论均可由同一口径复核"],
        ["校赛答辩打磨", "路由解释、缓存状态、慢节点、熔断和限流场景录屏", "可在无 GPU 环境稳定复现"],
        ["真实模型冒烟", "接一次真实 OpenAI 兼容后端，验证流式、TTFT/TPOT 与 Prefix Cache 指标链路", "不把单实例结果写成集群调度结论"],
        ["决赛环境接入", "指定 Qwen 或 DeepSeek 多副本、32K 上下文、真实硬件信号", "配置替换而非重写网关"],
        ["决赛对照压测", "L3 专项为 50% 语义可复用请求加 50% 语义新请求，持续 10 分钟，直连与优化组同轨迹交替运行", "报告 P99 TTFT、P99 TPOT、吞吐、失败率；精确 HIT、MERGED 与免后端推理比例分列，L3 另列 precision 与误命中率"],
        ["决赛参数标定", "按真实模型、实例数和硬件重新标定阈值与权重", "只引用该环境的可复算数据"],
    ],
    [3.2, 8.5, 5.4],
)

add_heading("14 团队分工建议", 1)
add_table(
    ["角色", "主要职责", "必须共同参与"],
    [
        ["网关与调度", "Go API、流式代理、调度器、熔断和限流", "架构与答辩"],
        ["缓存与路由", "Redis 精确缓存、版本化失效、前缀策略、路由解释与缓存正确性", "实验设计"],
        ["测试与平台", "Mock、Docker、监控、压测和数据分析", "部署复现与视频"],
        ["文档统筹", "设计报告、测试报告、图表、材料一致性", "理解并能讲清核心代码"],
    ],
    [3.3, 8.3, 5.5],
)

add_heading("15 风险与控制", 1)
add_table(
    ["风险", "表现", "控制措施"],
    [
        ["技术栈堆叠", "组件多但主链路不稳定", "校赛主链路只使用已验证的 Go 网关、Mock、Redis、Prometheus 与 Grafana；扩展组件独立立项"],
        ["语义缓存答错", "语义相近但证据、会话或关键槽位不同", "验收标定用 shadow；常规配置默认 enforce，并采用证据约束、关键槽位冲突拒绝、margin 与 failure-open"],
        ["缓存陈旧或复活", "模型或知识更新后仍读到旧答案，或旧请求晚到写回", "版本化命名空间、跨副本 L1 失效、写回前 epoch 复核和单调修订号回滚"],
        ["仿真不可信", "随机延迟无法解释", "延迟由输入长度、输出长度、并发和前缀命中共同决定"],
        ["指标口径错误", "TTFT 与 TPOT 混淆，或把 HIT 与 MERGED 混称命中", "固定同轨迹、TTFT/TPOT 分列；精确 HIT、MERGED、免后端推理、引擎侧 KV 命中四种口径分别记录"],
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
    "round_robin 与 lowest_cost 可切换；lowest_cost 的每个因子和硬过滤原因可解释。",
    "结果缓存与前缀亲和可分别开关；L1/L2 层级参数、命中与门控指标可观测，不虚构未提供的独立层级开关。",
    "设计报告明确缓存一致性模型、陈旧窗口、失效顺序和故障语义。",
    "版本切换、旧写回拦截和回滚单元测试已通过；交付前保存跨副本 L1、Redis 故障与回滚的真实 Redis 专项输出。",
    "慢节点、故障、熔断、半开恢复和限流均有可重复演示。",
    "Grafana 大盘、管理 JSON 接口和原始日志的数据一致。",
    "L3 最终轨迹的 50% 语义可复用请求加 50% 语义新请求十分钟压测可一键运行；前者不得使用逐字节相同 prompt。P99 TTFT 与 P99 TPOT 分列，精确 HIT、MERGED 和免后端推理比例不混称为命中；L3 另列 precision、误命中率、查询 P95 与净收益；Locust 配置与截图作为题面所列工具的证明材料。",
    "Baseline 与优化组使用同一请求集并保存原始 CSV。",
    "至少完成一次真实 OpenAI 兼容模型后端联调。",
    "设计报告、测试报告、源码、配置和视频内容相互一致。",
    "README 能指导未参与开发的同学完成部署和演示。",
])

add_heading("17 学生团队范围控制", 1)
add_numbered([
    "保留 Go 网关、Mock、Redis、Prometheus、Grafana、固定轨迹 loadgen 和 Locust 这条比赛主线。",
    "校赛不引入 Kubernetes、Kafka、服务网格、请求实时迁移、PD 分离或自研 GPU 内核；Qdrant 或等价向量索引专门服务最终必选的 ECHO-32 验收与交付。",
    "不为了“技术栈丰富”重复实现 JMeter、wrk2 和多个管理界面；题面示例工具任选可证明的一种即可。",
    "不实现开放域、无证据约束的语义缓存。ECHO-32 仅在封闭评测集 shadow 记录 precision、误命中和样本量；在准确率门槛、租户隔离、关键槽位与一键回源保护均验证前，不进入评分轮正式命中。",
    "不把 RouteLLM 式强弱模型选择混入当前同模型实例调度。调用方指定的 model 默认保持不变。",
    "校赛前追加的工程工作严格限定为题面缺口：真实 Redis 一致性实测、真实后端冒烟、正式报告、图表和视频。",
    "若时间不足，优先保证从零部署、慢节点转移、缓存正确性与一致性、同轨迹对照四项，管理台和额外策略全部后移。",
])

add_heading("18 论文与公开方法对方案的启发", 1)
add_p("检索到的研究支持当前主线，但不能把论文中的集群规模收益直接移植为本项目成绩。论文只用于解释设计选择和形成可验证假设，比赛数据仍以本项目同口径实验为准。")
add_table(
    ["来源", "与本项目的关系", "比赛中采用的做法"],
    [
        ["Preble 2024", "共同优化前缀复用与负载均衡，直接对应前缀亲和与热点失衡之间的矛盾", "保留负载门控亲和；用长 System Prompt、多前缀和热点分布做消融"],
        ["vLLM Automatic Prefix Caching", "相同前缀可跳过共享部分 prefill，但不能减少新 Token 的 decode", "把主要预期写成 TTFT 改善，不夸大 TPOT；决赛打开真实 Prefix Cache 验证"],
        ["SGLang RadixAttention", "用前缀树自动匹配、复用并按 LRU 淘汰 KV", "作为推理层参考，不在网关里复制一套 KV 缓存"],
    ],
    [4.0, 7.2, 6.5],
)
doc.add_page_break()
add_table(
    ["来源", "与本项目的关系", "比赛中采用的做法"],
    [
        ["Llumnix OSDI 2024", "说明异构且不可预测的请求会造成排队和尾延迟，并使用运行时重调度", "采用可观测负载和 P99 目标；不实现需要 GPU 状态迁移的企业级请求迁移"],
        ["RouteLLM ICLR 2025", "解决强弱模型之间的质量成本路由，不是同模型多实例负载均衡", "只作为未来多模型能力路由参考，当前不静默替换用户指定模型"],
        ["GPT Semantic Cache 2024", "说明向量相似缓存可能减少重复调用，但正确性依赖数据集和阈值", "借鉴向量召回；ECHO-32 额外要求上下文证据、关键槽位与影子验收"],
        ["ContextCache PVLDB 2025", "先检索当前问题，再做多轮上下文匹配", "借鉴两阶段检索与上下文确认；以轻量 Context Profile 适配 32K 网关预算"],
        ["SmartCache NeurIPS 2025", "以语义与会话上下文共同决定复用，并结合 KV 管理", "借鉴“语义 + 上下文”而不复制推理层 KV；网关只缓存响应并保持与 Prefix Cache 的边界"],
    ],
    [4.0, 7.2, 6.5],
)
add_p("最适合本比赛的研究组合是 Preble 的“亲和与负载共同优化”加 vLLM 的 Prefix Cache 边界，再用 Llumnix 的尾延迟问题说明为什么观察 P99，并以 ECHO-32 的证据约束语义缓存完成最终交付。RouteLLM 和请求迁移可以放入展望，但不应成为当前实现承诺。")

add_heading("19 赛题要求完整复核", 1)
add_p("本节按题面原文区分硬性提交要求、明确系统目标和举例性技术。状态只描述当前仓库与方案，不把计划中的能力写成已完成。")
add_table(
    ["题面要求", "当前状态", "方案处理"],
    [
        ["缓存一致性机制", "已实现：cache_revision、版本化键、L1 定向失效、Redis Pub/Sub、旧写回拦截和回滚单元测试", "交付前在真实 Redis 双副本环境执行并保存专项输出"],
        ["基于语义的智能流量分发", "部分覆盖：上下文、能力边界和前缀特征参与选点；没有 Embedding 语义路由", "材料明确边界；若评审要求向量语义则单独立项，不冒充已实现"],
        ["设计报告 Word 与 PDF", "当前实施方案不能替代正式设计报告", "另行生成正式设计报告，封面或目录后设置 1 至 2 页重要内容预览"],
        ["测试报告 Word 与 PDF", "尚缺正式独立报告", "包含硬件软件环境、固定模型 Baseline、原始数据、TTFT、吞吐、命中率、截图和图表"],
        ["固定算力和模型 Baseline", "Mock 可做因果验证；正式模型数据仍需补", "校赛固定硬件和模型参数记录基线，决赛按组委会指定环境重测"],
        ["压测工具配置截图和结果图", "已有 loadgen 与 Locust 资产，最终截图未纳入提交物", "保存工具配置、运行界面、原始 CSV 和同源图表"],
        ["脱敏配置含路由、后端和缓存示例", "提交样例仍缺完整 routing 等字段展示", "材料中标为待补，不在本次方案文档修改中越界改配置"],
        ["源码 ZIP 与快速部署", "工程、Dockerfile、Compose 和脚本已有；最终 ZIP 未生成", "冻结版本后在干净环境复现，再生成提交包"],
        ["3 至 5 分钟 MP4 视频", "尚未制作", "按第 10.1 节录制启动、API、并发、慢节点、熔断、缓存和效果对比"],
        ["决赛匿名答辩 PPT", "尚未制作", "使用组委会模板并清除单位、姓名等识别信息"],
        ["优先级队列、Kafka、gRPC、JMeter 或 wrk2", "题面以“如”或知识背景形式列举", "不是必须全部实现；选用现有可验证路线并解释替代设计"],
    ],
    [5.0, 5.7, 6.7],
    font_size=8.4,
)

doc.add_page_break()
add_heading("附录 A 题面提及技术的覆盖关系", 1)
add_table(
    ["题面技术或工具", "项目处理方式"],
    [
        ["Go、Java、Rust", "正式采用 Go；Java 和 Rust 作为方案对比，不重复实现主网关"],
        ["HTTP、gRPC", "当前实现 HTTP/SSE；gRPC 尚未实现，仅在现场出现硬性接口要求时再增加 Adapter"],
        ["OpenAI API", "作为网关外部与后端适配的统一协议"],
        ["Embedding 与向量检索", "作为最终必选 ECHO-32 L3 的依赖；先通过准确率、误命中率、查询 P95 与净收益门槛，再以 enforce 正式交付"],
        ["Transformer", "用于解释 token、prefill、decode、TTFT 和 Prefix Cache 原理"],
        ["Redis、Kafka", "Redis 用于 L2 精确缓存与跨副本协作；Kafka 为后续可选异步事件路线"],
        ["Qwen、DeepSeek", "校赛小规模兼容验证，决赛按指定环境正式接入"],
        ["vLLM、TensorRT LLM", "统一 Backend Adapter；vLLM 优先，TensorRT LLM 预留适配"],
        ["JMeter、Locust、wrk2", "题面仅将它们列为示例；仓库提供 Locust，固定轨迹 loadgen 负责正式可复算数据"],
        ["Dockerfile、Compose、Shell", "同时提供 Dockerfile、Compose 和一键 PowerShell或Shell入口"],
    ],
    [5.0, 12.2],
)

add_heading("附录 B 主要依据", 1)
add_p("赛题七 MaaS 平台的智能路由与多级缓存引擎设计，中电金信软件有限公司，中国电子杯第三届高校 ICT 产教融合创新大赛命题文件，2026 年。")
add_bullets([
    "Srivatsa 等，Preble Efficient Distributed Prompt Scheduling for LLM Serving，2024，https://arxiv.org/abs/2407.00023",
    "Sun 等，Llumnix Dynamic Scheduling for Large Language Model Serving，OSDI 2024，https://www.usenix.org/conference/osdi24/presentation/sun-biao",
    "vLLM，Automatic Prefix Caching，https://docs.vllm.ai/en/stable/features/automatic_prefix_caching/",
    "Zheng 等，Fast and Expressive LLM Inference with RadixAttention and SGLang，2024，https://arxiv.org/abs/2312.07104",
    "Ong 等，RouteLLM Learning to Route LLMs with Preference Data，ICLR 2025，https://proceedings.iclr.cc/paper_files/paper/2025/file/5503a7c69d48a2f86fc00b3dc09de686-Paper-Conference.pdf",
    "Regmi 与 Pun，GPT Semantic Cache Reducing LLM Costs and Latency via Semantic Embedding Caching，2024，https://arxiv.org/abs/2411.05276",
    "Yan 等，ContextCache: Context-Aware Semantic Cache for Multi-Turn Queries in Large Language Models，PVLDB 18，2025，https://www.vldb.org/pvldb/vol18/p5391-yan.pdf",
    "Yu 等，SmartCache: Context-aware Semantic Cache for Efficient Multi-turn LLM Inference，NeurIPS 2025，https://proceedings.neurips.cc/paper_files/paper/2025/file/fb74b63d225f846e6032bf3e3ab0f4ec-Paper-Conference.pdf",
])
add_p("注：决赛实际模型、硬件、基线口径和现场工具以组委会最终通知为准。当前架构通过配置与适配器隔离这些变化。")

# Global paragraph polish
for paragraph in doc.paragraphs:
    paragraph.paragraph_format.widow_control = True
    for run in paragraph.runs:
        if run.font.size is None:
            set_run_font(run)

# Document metadata
doc.core_properties.title = "RouteCache Gateway 项目说明与比赛实施方案"
doc.core_properties.subject = "MaaS 平台智能路由与多级缓存引擎"
doc.core_properties.author = "项目团队"
doc.core_properties.keywords = "MaaS, 智能网关, 动态路由, 多级缓存, 校赛, 决赛"

doc.save(OUT_FILE)
write_sync_manifest()
print(OUT_FILE)
