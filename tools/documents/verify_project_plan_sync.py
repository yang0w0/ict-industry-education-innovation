"""检查竞赛方案的缓存策略是否已完整同步到正式 Word 交付物。"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys
import zipfile
import xml.etree.ElementTree as ET


ROOT = Path(
    os.environ.get("MAAS_GATEWAY_PROJECT_ROOT", Path(__file__).resolve().parents[2])
).resolve()
if not ROOT.is_absolute():
    raise ValueError("MAAS_GATEWAY_PROJECT_ROOT must resolve to an absolute path")

MANIFEST_PATH = ROOT / "docs/deliverables/competition-plan-v1.3.sync.json"
DOCUMENT_PATH = ROOT / "docs/deliverables/competition-plan-v1.3.docx"
GENERATOR_PATH = "tools/documents/build_project_plan.py"

# 改变缓存策略时，应先更新相应的接口文档与材料生成源；若这些语义断言需要变化，
# 必须与实现、接口文档和正式方案在同一次改动中更新，不能直接删掉本校验。
REQUIRED_TERMS = {
    "README.md": ("L1 不是无条件回填", "Count-Min Sketch", "ECHO-32"),
    "docs/architecture/2026-09-22-competition-plan-alignment.md": (
        "TinyLFU 条件准入",
        "L2 命中：频率 +1",
        "cache_revision",
        "Redis Pub/Sub",
        "ECHO-32 长上下文语义缓存",
        "50% 语义复述",
        "决赛证据链修订",
        "SingleFlight 合并比例",
        "shadow 校准",
    ),
    "docs/interfaces/cache.md": (
        "缓存结果始终先写入 L2",
        "Count-Min Sketch",
        "条件提升只能经",
        "ECHO-32 长上下文语义缓存",
    ),
    GENERATOR_PATH: (
        "进程内 LRU + TinyLFU 准入",
        "L2 命中只有在近期频率达到门槛",
        "Count-Min Sketch",
        "cache_revision",
        "Redis Pub/Sub",
        "ECHO-32（Evidence-Constrained Hybrid Optimization）",
        "常规交付配置默认以 enforce 运行",
        "精确 HIT、MERGED 和免后端推理比例不混称为命中",
    ),
}
DOCUMENT_REQUIRED_TERMS = (
    "进程内 LRU + TinyLFU 准入",
    "L2 命中只有在近期频率达到门槛",
    "Count-Min Sketch",
    "cache_revision",
    "Redis Pub/Sub",
    "ECHO-32（Evidence-Constrained Hybrid Optimization）",
    "常规交付配置默认以 enforce 运行",
    "精确 HIT、MERGED 和免后端推理比例不混称为命中",
)
FORBIDDEN_TERMS = (
    "L2 命中会回填 L1",
    "L3（ECHO-32，可选）",
    "ECHO-32 已作为可选 L3 接入",
)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def document_text(path: Path) -> str:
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
    return "\n".join(paragraphs)


def document_text_sha256(path: Path) -> str:
    return hashlib.sha256(document_text(path).encode("utf-8")).hexdigest()


def fail(message: str) -> None:
    raise RuntimeError(
        f"竞赛方案同步检查失败：{message}\n"
        "请按 tools/documents/README.md 的“方案同步工作流”更新全部契约文档，"
        "再运行 build_project_plan.py 和 verify_project_plan_sync.py。"
    )


def assert_terms(label: str, text: str, required: tuple[str, ...]) -> None:
    for term in required:
        if term not in text:
            fail(f"{label} 缺少必要表述：{term}")
    for term in FORBIDDEN_TERMS:
        if term in text:
            fail(f"{label} 仍包含已废弃表述：{term}")


def main() -> None:
    if not MANIFEST_PATH.is_file():
        fail(f"缺少同步清单：{MANIFEST_PATH.relative_to(ROOT)}")
    if not DOCUMENT_PATH.is_file():
        fail(f"缺少正式方案：{DOCUMENT_PATH.relative_to(ROOT)}")

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    if manifest.get("schema_version") != 1:
        fail("同步清单版本不受支持")
    if manifest.get("generator") != GENERATOR_PATH:
        fail("同步清单的生成器路径不正确")
    if manifest.get("document") != DOCUMENT_PATH.relative_to(ROOT).as_posix():
        fail("同步清单的正式方案路径不正确")

    tracked_sources = manifest.get("tracked_sources")
    if not isinstance(tracked_sources, dict) or not tracked_sources:
        fail("同步清单没有来源指纹")
    for relative_path, expected_hash in tracked_sources.items():
        source_path = ROOT / relative_path
        if not source_path.is_file():
            fail(f"同步来源不存在：{relative_path}")
        if sha256_file(source_path) != expected_hash:
            fail(f"{relative_path} 已变更但 DOCX/清单未重新生成")

    if document_text_sha256(DOCUMENT_PATH) != manifest.get("document_text_sha256"):
        fail("正式 DOCX 的内容与同步清单不一致，可能被手工编辑")

    for relative_path, required in REQUIRED_TERMS.items():
        source_path = ROOT / relative_path
        if not source_path.is_file():
            fail(f"语义校验来源不存在：{relative_path}")
        assert_terms(relative_path, source_path.read_text(encoding="utf-8"), required)
    assert_terms(DOCUMENT_PATH.relative_to(ROOT).as_posix(), document_text(DOCUMENT_PATH), DOCUMENT_REQUIRED_TERMS)

    print("Competition-plan sync check passed.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, ET.ParseError, zipfile.BadZipFile, RuntimeError) as error:
        print(error, file=sys.stderr)
        sys.exit(1)
