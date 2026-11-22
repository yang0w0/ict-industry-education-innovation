"""Produce a generic typed-relation parser overlay; never edit the sealed source."""
from pathlib import Path
import difflib

OUT = Path(__file__).resolve().parent


def replace_once(text, before, after):
    assert text.count(before) == 1, before
    return text.replace(before, after)


def main():
    name = "semantic_question_fact.go"
    original = (OUT / "original" / name).read_text(encoding="utf-8")
    changed = original
    changed = replace_once(changed, "每次|单次|一次|每轮|单轮|一轮|per call|per request", "每次|单次|一次|每批|单批|一批|每轮|单轮|一轮|重排调用|per call|per request")
    changed = replace_once(changed, "坐标分量|数值分量|多少", "坐标分量|坐标个数|坐标数量|数值分量|多少")
    changed = replace_once(changed,
        "(?:多少|几)(?:个|条|项)?\\s*(?:缓存)?(?:条目|记录|键值对|缓存项|键)|(?:条目|记录|键值对|键)(?:数|数量|上限)",
        "(?:多少|几)(?:个|条|项)?\\s*(?:缓存|数据)?(?:条目|记录|键值对|缓存项|键)|(?:条目|记录|键值对|缓存项|键)(?:数|数量|容量|上限)|(?:条目|记录|缓存项|键)(?:最多)?有(?:多少|几)(?:个|条|项)")
    changed = replace_once(changed, "输入|送入|送给|送往|提交|带上|接收|处理|参加|参与|考虑|传入|传给|发送|携带", "输入|送入|送给|送往|提交|带上|所带|接收|处理|参加|参与|考虑|传入|传给|发送|携带|放入|包含")
    changed = replace_once(changed, "保留|保存|存活|存放|存在|过期|失效|清掉|清理|清除|删除|淘汰", "保留|保存|存活|存放|存在|有效|到期|过期|失效|清掉|清理|清除|删除|淘汰")
    changed = replace_once(changed,
        '\t\t// A scoring alias needs candidate processing and per-call scope; a',
        '\t\t// An explicit reranker per-call candidate-limit noun phrase also\n'
        '\t\t// denotes its input bound without requiring a redundant input verb.\n'
        '\t\t// Output/selected candidates remain unsupported by this relation.\n'
        '\t\tinputBound := subjects.reranker && semanticFactPerCallRE.MatchString(part) && limit &&\n'
        '\t\t\t!strings.Contains(part, "输出") && !strings.Contains(part, "返回") &&\n'
        '\t\t\t!strings.Contains(part, "选出") && !strings.Contains(part, "筛选")\n'
        '\t\t// A scoring alias needs candidate processing and per-call scope; a')
    changed = replace_once(changed,
        '(semanticFactInputRE.MatchString(part) ||\n',
        '(semanticFactInputRE.MatchString(part) || inputBound ||\n')
    changed = replace_once(changed,
        'candidateInput := semanticFactCandidateRE.MatchString(part) &&\n',
        'candidateInput := semanticFactCandidateRE.MatchString(part) &&\n'
        '\t\t\t!strings.Contains(part, "输出") && !strings.Contains(part, "返回") &&\n'
        '\t\t\t!strings.Contains(part, "选出") && !strings.Contains(part, "筛选") &&\n')
    (OUT / "patched" / name).write_text(changed, encoding="utf-8", newline="")
    patch = "".join(difflib.unified_diff(original.splitlines(True), changed.splitlines(True),
        fromfile=f"a/internal/cache/{name}", tofile=f"b/internal/cache/{name}"))
    name = "semantic_embedding_question.go"
    original = (OUT / "original" / name).read_text(encoding="utf-8")
    changed = replace_once(original, "保留 存活 留在 容纳", "保留 存活 有效 留在 容纳")
    changed = replace_once(changed, "配置项 配置 设置", "配置项 配置 具体 设置")
    changed = replace_once(changed,
        'condition != "" && !semanticEmbeddingRoutineConditionRE.MatchString(condition)',
        'condition != "" && !semanticEmbeddingRoutineConditionRE.MatchString(condition) && !strings.HasSuffix(condition, "在默认")')
    (OUT / "patched" / name).write_text(changed, encoding="utf-8", newline="")
    patch += "".join(difflib.unified_diff(original.splitlines(True), changed.splitlines(True),
        fromfile=f"a/internal/cache/{name}", tofile=f"b/internal/cache/{name}"))
    (OUT / "parser-overlay.patch").write_text(patch, encoding="utf-8")
    print("Prepared generic typed-relation overlay; no labels/IDs/stem allowlist or thresholds.")


if __name__ == "__main__":
    main()
