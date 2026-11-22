"""Re-run one passing wait cap in two fresh same-input D/G pairs."""
from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess
import sys


HERE = Path(__file__).resolve().parent
TEST = HERE / "native-blend-comparison.safe.json"
CAPS = ("blend0", "blend05")


def checked_quality(receipt):
    if not (receipt["engine_identity_preserved"] and receipt["loopback_ports_clean"]):
        raise ValueError("unexpected engine or test-port identity")
    for name, arm in receipt["arms"].items():
        if arm["correct_wire"] != arm["requests"] or arm["new_false_reuse"]:
            raise ValueError("quality gate failed in " + name)



def reverse_order(source, selected):
    begin = "        try:\n            entry=job/'run.py'\n"
    start = source.index(begin)
    finish = source.index("        finally:\n", start)
    body = source[start + len("        try:\n"):finish]
    split = "            for arm in treatment:\n"
    direct, gateway = body.split(split)
    removals = {
        "assert signature==shared_signature",
        "summary['against_D']=b.compare(baseline,rows)",
        "shared={row['session_id'] for row in baseline}",
        "over=[row for row in rows if row['session_id'] in shared and row['ttft_ms']>summary['against_D']['ttft_target_ms']]",
        "summary['shared_tail_paths']=dict(Counter(row['path'] for row in over))",
    }
    lines = gateway.splitlines()
    if not removals.issubset({line.strip() for line in lines}):
        raise ValueError("frozen runner structure changed before order reversal")
    preserved = "".join(line[4:] + "\n" for line in lines if line.strip() not in removals)
    reassembled = (
        "        def measure_direct():\n" + direct
        + "            return baseline, signature\n"
        + "        def measure_gateway(arm):\n" + preserved
        + "            return rows, summary, shared_signature\n"
        + "        try:\n"
        + f"            rows, summary, shared_signature=measure_gateway({selected!r})\n"
        + "            baseline, signature=measure_direct()\n"
        + "            assert signature==shared_signature\n"
    )
    reassembled += "".join("            " + line.strip() + "\n" for line in lines
                           if line.strip() in removals and line.strip() != "assert signature==shared_signature")
    return source[:start] + reassembled + source[finish:]


def prepare(source, selected, number):
    rejected = next(name for name in CAPS if name != selected)
    old_treatment = next(line for line in source.splitlines()
                         if line.lstrip().startswith(repr(rejected) + ":{'graceful_index_search_refresh'"))
    tag = f"blend-confirm-{selected}-{number}"
    if source.count(old_treatment + "\n") != 1 or source.count("routecache-c64-native-blend-20261119") != 1:
        raise ValueError("fixture window destination is not unique")
    program = source.replace(old_treatment + "\n", "", 1)
    program = program.replace("routecache-c64-native-blend-20261119", "routecache-c64-" + tag + "-20261119")
    program = program.replace("native-blend-", tag + "-")
    if "routecache-c64-native-blend-20261119" in program or "native-blend-comparison.safe.json" in program:
        raise ValueError("unpatched evidence destination")
    if number == 2:
        program = reverse_order(program, selected)
    target = HERE / f"run_{tag.replace('-', '_')}.py"
    compile(program, str(target), "exec")
    with target.open("x", encoding="utf-8") as out:
        out.write(program)
    return tag, target


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("selected", choices=CAPS)
    args = cli.parse_args()
    selected = args.selected
    first = json.loads(TEST.read_bytes())
    checked_quality(first)
    pair = first["arms"][selected]["against_D"]
    if not (pair["ttft_pass"] and pair["tpot_pass"]):
        raise ValueError("candidate did not pass both individual thresholds")
    source = (HERE / "run_native_blend.py").read_text(encoding="utf-8")
    work = [prepare(source, selected, i) for i in (2, 3)]
    comparisons = [{"file": TEST.name, "pair": pair}]
    for tag, target in work:
        print("START", tag, flush=True)
        subprocess.run([sys.executable, "-B", "-u", str(target)], check=True, cwd=HERE)
        file = HERE / f"{tag}-comparison.safe.json"
        receipt = json.loads(file.read_bytes())
        checked_quality(receipt)
        assert set(receipt["arms"]) == {"D", selected}
        assert receipt["gateway_binary_sha256"] == first["gateway_binary_sha256"]
        assert receipt["workload_sha256"] == first["workload_sha256"]
        assert receipt["labels_sha256"] == first["labels_sha256"]
        assert receipt["configurations"][selected]["exact_sha256"] == first["configurations"][selected]["exact_sha256"]
        comparisons.append({"file": file.name, "pair": receipt["arms"][selected]["against_D"]})
        print("FINISH", tag, flush=True)
    result = {"selected": selected, "comparisons": comparisons,
              "all_three_pass": all(x["pair"]["ttft_pass"] and x["pair"]["tpot_pass"] for x in comparisons),
              "order": ["D then G", "G then D", "D then G"]}
    with (HERE / f"blend-confirm-{selected}.safe.json").open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2)
        handle.write("\n")


if __name__ == "__main__":
    main()
