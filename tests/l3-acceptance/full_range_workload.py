"""M16 offline, immutable rational-rate plans for the full-range amendment.

This generator never starts a process or sends HTTP. Prepared inputs confer no
execution or source-audit admission. The frozen extreme-load modules are read
only. Medium/long NEW inventory facts have an exact oracle; their runtime source
contract and medium/long REPEAT equivalence remain unqualified.
"""
from __future__ import annotations

import argparse
import copy
from fractions import Fraction
import hashlib
import json
from pathlib import Path

from extreme_load_workload import _generator, _load, canonical, sha


RATIOS = {"all-miss": Fraction(0), "low-hit": Fraction(1, 4),
          "original-mix": Fraction(1, 2), "high-hit": Fraction(9, 10),
          "all-hit": Fraction(1)}
MAX_FORMAL_ROWS = 655360
INVENTORY_ITEMS = (
    "饮用水", "方便面", "文具盒", "记事本", "文件夹", "签字笔", "充电线", "洗衣液",
    "保温杯", "纸巾包", "收纳盒", "旅行包", "胶带卷", "雨衣", "毛巾", "饭盒",
    "洗洁精", "牙刷", "牙膏", "香皂", "洗发水", "护手霜", "一次性纸杯", "垃圾袋",
    "保鲜袋", "笔记本", "铅笔", "橡皮", "订书机", "回形针", "计算器", "鼠标垫")


def inventory_case(index, input_length):
    """Synthetic but substantive facts: every inventory quantity affects the sum.

    Opening stock is an answer-changing fact, not an identity suffix. Its step
    of 10000 exceeds the worst possible change in all transaction quantities
    (32*(78+79)=5024), so answers are strictly increasing over every legal index.
    Both requested lengths have bounded two-digit transaction quantities.
    """
    if type(index) is not int or not 0 <= index < MAX_FORMAL_ROWS:
        raise ValueError("inventory index outside the bounded independent input set")
    if input_length not in ("medium", "long"):
        raise ValueError("inventory facts are registered only for medium/long")
    count = 6 if input_length == "medium" else 32
    opening = 10000 + 10000 * index
    transactions = [dict(item=item, incoming=11 + (index * (j + 3) + j * 7) % 79,
                         outgoing=10 + (index * (j + 5) + j * 11) % 80)
                    for j, item in enumerate(INVENTORY_ITEMS[:count])]
    facts = dict(operation="inventory_balance", opening=opening, transactions=transactions)
    fact_sha = hashlib.sha256(canonical(facts)).hexdigest()
    question = (f"请核对这份仓储数量账并计算本期期末库存总件数。期初总库存为{opening}件。"
                "下列每行是一类商品本期实际登记的入库量和出库量；全部商品统一按件计数，"
                "所有出入库已经完成，没有在途商品，也没有表外调整。\n")
    question += "".join(f"{row['item']}：本期入库{row['incoming']}件，本期出库{row['outgoing']}件。\n"
                        for row in transactions)
    question += ("请把每行的入库数量全部加到期初库存上，再减去每行的出库数量，"
                 "核对后仅给出期末总件数的整数结果，不要忽略任何商品记录。")
    low, high = (256, 512) if input_length == "medium" else (768, 1024)
    if not low <= len(question) <= high:
        raise ValueError("real inventory text outside its registered character range")
    expected = opening + sum(row["incoming"] - row["outgoing"] for row in transactions)
    return dict(question=question, intent_id="inventory_balance:" + fact_sha,
        label="reuse_forbidden", label_origin="algorithmic_substantive_inventory_facts_v1",
        semantic_slots=facts, expected_fact=expected, fact_identity_sha256=fact_sha,
        ambiguous=False, hard_negative=False, category="NEW",
        oracle_scope="input fact identity and arithmetic oracle; no claim that frozen Mock computes this answer")


def _absolute(path):
    path = Path(path)
    if not path.is_absolute():
        raise ValueError("explicit absolute input/output paths required")
    return path.resolve()


def _rate(value):
    try:
        result = value if isinstance(value, Fraction) else Fraction(str(value))
    except (ValueError, ZeroDivisionError) as error:
        raise ValueError("positive exact rational RPS required") from error
    if result <= 0:
        raise ValueError("positive exact rational RPS required")
    return result


def _fraction(value):
    return {"numerator": value.numerator, "denominator": value.denominator,
            "text": str(value)}


def _ceil(value):
    return -(-value.numerator // value.denominator)


def profile_segments(profile, seconds=600):
    """Scale the registered profile exactly to the finite tier's real window."""
    if type(seconds) is not int or seconds not in (60, 180, 600):
        raise ValueError("registered observation windows are 60,180,600 seconds")
    if profile == "steady":
        rows = [("steady", 0, 600, "1")]
    elif profile == "ramp":
        rows = [("ramp-q1", 0, 120, "1/4"), ("ramp-q2", 120, 240, "1/2"),
                ("ramp-q3", 240, 360, "3/4"), ("ramp-top", 360, 600, "1")]
    elif profile == "burst":
        rows = []
        for index in range(6):
            start = index * 100
            rows.extend([(f"base-{index + 1}", start, start + 70, "1/2"),
                         (f"burst-{index + 1}", start + 70, start + 100, "1")])
    elif profile == "recovery":
        rows = []
        for index in range(4):
            start = index * 150
            rows.extend([(f"overload-{index + 1}", start, start + 30, "1"),
                         (f"recovery-{index + 1}", start + 30, start + 150, "1/2")])
    else:
        raise ValueError("profile must be steady/ramp/burst/recovery")
    return [dict(id=name, start=start * seconds // 600, end=end * seconds // 600, rate_multiple=multiple)
            for name, start, end, multiple in rows]


def plan_arrivals(peak_rps, profile="steady", seconds=600):
    """Return the exact offered plan plus the existing M14 millisecond trace.

    Every segment starts its local open-loop clock at its registered boundary.
    Planned timestamps are strictly before the segment end. The integer count
    is ceil(rate*seconds), explicitly retained alongside its rational integral.
    AtMS quantization is under 1ms and never changes the rational rate or cutoff.
    """
    peak = _rate(peak_rps)
    segments = profile_segments(profile, seconds)
    total = sum(_ceil(peak * Fraction(row["rate_multiple"]) * (row["end"] - row["start"]))
                for row in segments)
    materialize_arrivals = total <= MAX_FORMAL_ROWS
    arrivals, integral, ordinal = [], Fraction(0), 0
    for segment in segments:
        rate = peak * Fraction(segment["rate_multiple"])
        expected = rate * (segment["end"] - segment["start"])
        count = _ceil(expected)
        segment.update(absolute_rps=_fraction(rate), rate_integral_requests=_fraction(expected),
                       planned=count, planned_minus_integral=_fraction(count - expected),
                       first_formal_i=ordinal + 1, last_formal_i=ordinal + count)
        integral += expected
        for local in range(count if materialize_arrivals else 0):
            at_ns = Fraction(segment["start"] * 1000000000) + Fraction(local * 1000000000, rate)
            at_ms = at_ns // 1000000
            if not (segment["start"] * 1000000000 <= at_ns < segment["end"] * 1000000000):
                raise AssertionError("timestamp outside registered segment")
            error_ns = at_ns - at_ms * 1000000
            if not 0 <= error_ns < 1000000:
                raise AssertionError("trace precision error")
            arrivals.append(dict(formal_i=ordinal + local + 1, segment_id=segment["id"],
                segment_i=local + 1, at_ms=at_ms, exact_at_ns=_fraction(at_ns),
                trace_quantization_error_ns=_fraction(error_ns)))
        ordinal += count
    return dict(peak_rps=_fraction(peak), profile=profile, seconds=seconds, planned=total,
                rate_integral_requests=_fraction(integral), segments=segments, arrivals=arrivals,
                arrivals_materialized=materialize_arrivals, offline_row_bound=MAX_FORMAL_ROWS,
                trace_precision="floor exact rational timestamp to M14 AtMS; error strictly below1ms",
                cutoff_policy="compare exact rational RPS with frozen G_ref/10; no integer rounding")


class _Cases:
    def __init__(self, phases, labels, manifest, generator_path):
        self.phases, self.labels, self.manifest = phases, labels, manifest
        self.generator_path = generator_path
        self.generator = None
        self.indices = {"NEW": 0, "REPEAT": 0}
        self.pools = {kind: [(row, labels[row["i"]]["original_case"])
                            for row in phases["formal"] if labels[row["i"]]["category"] == kind]
                      for kind in self.indices}

    def capacity_reasons(self, new_count, repeat_count, all_hit):
        reasons = []
        if repeat_count > 65512 and not all_hit:
            reasons.append("finite original independent paraphrase grammar exhausted; never recycle into exactHIT")
        if (new_count > len(self.pools["NEW"]) or
                repeat_count > len(self.pools["REPEAT"]) and not all_hit):
            if self.generator_path is None:
                reasons.append("extension requires the explicitly supplied SHA-verified original generator")
            else:
                self.generator = _generator(self.generator_path, self.manifest)
        return reasons

    def next(self, category):
        index = self.indices[category]
        self.indices[category] += 1
        pool = self.pools[category]
        if index < len(pool):
            row, case = pool[index]
            return copy.deepcopy(row), copy.deepcopy(case)
        if self.generator is None:
            raise ValueError("unqualified original-generator extension")
        if category == "NEW":
            case = self.generator.new_arithmetic(7192 + index - len(pool), "formal")
        else:
            extension = index - len(pool)
            source_case = copy.deepcopy(pool[extension % 8][1])
            # The first eight original formal positives are the curated cores.
            if source_case.get("label_origin") != "original_curated":
                raise ValueError("original positive-core order changed")
            template = 903 + extension // 8
            if template >= 8192:
                raise ValueError("original paraphrase grammar exhausted")
            case = dict(source_case,
                        question=self.generator.wrap(source_case["question"], template),
                        template_index=template,
                        label_origin="program_authored_equivalence_of_original_curated_core")
        return dict(kind="novel" if category == "NEW" else "semantic_rewrite",
                    prompt=case["question"], intent_id=case["intent_id"],
                    expected_l3_hit=category == "REPEAT", expected_answer_id="",
                    max_tokens=512, stream=True), case


def _save_new(path, value):
    with path.open("xb") as stream:
        stream.write(canonical(value) + b"\n")


def _file_record(path, rows):
    return dict(path=str(path), bytes=path.stat().st_size, sha256=sha(path), rows=rows)


def _matrix_binding(matrix_path):
    if matrix_path is None:
        return None
    matrix_path = _absolute(matrix_path)
    matrix = json.loads(matrix_path.read_bytes())
    if matrix.get("schema") not in ("extreme_full_range_matrix_v2", "finite_load_matrix_v1"):
        raise ValueError("explicit frozen full-range matrix v2 required")
    for profile in ("steady", "ramp", "burst", "recovery"):
        if matrix["temporal_profiles"][profile] != profile_segments(profile):
            raise ValueError("profile does not match frozen matrix: " + profile)
    if matrix["schema"] == "finite_load_matrix_v1":
        expected = {name: Fraction(value) for name, value in matrix["nominal_repeat_fractions"].items()}
        if expected != RATIOS:
            raise ValueError("nominal construction differs from finite matrix")
        return dict(path=str(matrix_path), sha256=sha(matrix_path), schema=matrix["schema"],
                    nominal_repeat_fractions={name: str(value) for name, value in RATIOS.items()})
    workload_path = matrix_path.parent / matrix["workload_plan_file"]
    if sha(workload_path) != matrix["workload_plan_sha256"]:
        raise ValueError("matrix workload-plan SHA mismatch")
    conditions = json.loads(workload_path.read_bytes())["cache_conditions"]
    expected = {"all-miss": 1 - Fraction(conditions["all-miss"]["nominal_NEW_share"]),
                "low-hit": Fraction(conditions["low-hit"]["proposed_nominal_repeat_share"]),
                "original-mix": Fraction(conditions["original-mix"]["nominal_semantic_repeat_share"]),
                "high-hit": Fraction(conditions["high-hit"]["proposed_nominal_repeat_share"]),
                "all-hit": 1 - Fraction(conditions["all-hit"]["nominal_NEW_share"])}
    if expected != RATIOS:
        raise ValueError("nominal hit construction differs from frozen matrix workload plan")
    return dict(path=str(matrix_path), sha256=sha(matrix_path),
                workload_plan_path=str(workload_path), workload_plan_sha256=sha(workload_path),
                nominal_repeat_fractions={name: str(value) for name, value in RATIOS.items()})


def build_workload(data_root, out, peak_rps, profile="steady", hit_condition="original-mix",
                   cache_state="warm", input_length="short", generator_path=None,
                   matrix_path=None, seconds=600):
    """Prepare one immutable input plan; admission always remains pending.

    Medium/long all-MISS uses independent inventory facts with an exact oracle;
    REPEAT source equivalence at those lengths remains unsupported.
    Low/high labels are nominal repeated-intent fractions, never actual HITs.
    """
    data_root, out = _absolute(data_root), _absolute(out)
    if out.exists():
        raise FileExistsError(out)
    if hit_condition not in RATIOS or cache_state not in {"cold", "warm", "changing"}:
        raise ValueError("unknown hit condition or cache state")
    if input_length not in {"short", "medium", "long"}:
        raise ValueError("unknown real input length scenario")
    matrix_binding = _matrix_binding(matrix_path)
    offered = plan_arrivals(peak_rps, profile, seconds)
    original, phases, by_i = _load(data_root)
    ratio = RATIOS[hit_condition]
    repeat_count = offered["planned"] * ratio.numerator // ratio.denominator
    new_count = offered["planned"] - repeat_count
    requested_setup = {"source": 0 if cache_state == "cold" else 4,
                       "warmup": 0 if cache_state == "cold" else 64}
    bank = _Cases(phases, by_i, original, generator_path)
    inventory_new_only = input_length != "short" and hit_condition == "all-miss"
    unsupported = []
    if not offered["arrivals_materialized"]:
        unsupported.append("offline row bound exceeded; exact segment ranges/counts retained compactly, no usable HTTP trace")
    if input_length != "short" and not inventory_new_only:
        unsupported.append("medium/long REPEAT source equivalence is not frozen; only real inventory all-MISS inputs are constructed")
    if not inventory_new_only:
        unsupported.extend(bank.capacity_reasons(new_count, repeat_count, hit_condition == "all-hit"))
    materialize = not unsupported
    admission_gaps = ["new fraction/profile trace requires controller and independent source/segment qualification",
                      "actual output units/distribution and G/O output matching require real complete responses",
                      "actual HIT/MERGED source and full lifecycle/resource qualification not yet performed"]
    if inventory_new_only:
        admission_gaps.append("new multi-fact inventory identity/oracle needs independent source-contract review and actual all-MISS qualification; real embedding token/context fit not yet measured")
    if hit_condition in {"low-hit", "high-hit"}:
        admission_gaps.append("nominal repeated-intent share is not actual hit rate; actual condition tolerance not qualified")
    if cache_state == "cold":
        admission_gaps.append("empty-all-layer formal start and in-formal producer source audit require a new approved runner path")
    elif cache_state == "changing":
        admission_gaps.append("no active-key state-change event/control implementation is registered")
    if hit_condition == "all-hit":
        admission_gaps.append("exact-source/MERGED replay proof is pending; NEW metric is not applicable")
        if cache_state == "cold":
            admission_gaps.append("whole-interval100%HIT is incompatible with an all-layer empty cache and no earlier producer")
    out.mkdir(parents=True, exist_ok=False)
    files, ordinal, labels, seen_prompts, new_intents = {}, 0, [], set(), set()
    actual_lengths = {phase: [] for phase in ("source", "warmup", "formal")}
    if materialize:
        for phase in ("source", "warmup"):
            rows = []
            for local, original_row in enumerate(phases[phase][:requested_setup[phase]]):
                ordinal += 1
                row = copy.deepcopy(original_row)
                row.update(i=ordinal, at_ms=local * 1000 if phase == "source" else local * 1000 // 12)
                label = copy.deepcopy(by_i[original_row["i"]])
                label.update(global_i=ordinal, trace_row_sha256=hashlib.sha256(canonical(row)).hexdigest())
                rows.append(row)
                labels.append(label)
                seen_prompts.add(row["prompt"])
                if label["category"] == "NEW":
                    new_intents.add(row["intent_id"])
                actual_lengths[phase].append((len(row["prompt"]), len(row["prompt"].encode("utf-8"))))
            path = out / (phase + "-trace.jsonl")
            with path.open("xb") as stream:
                for row in rows:
                    stream.write(canonical(row) + b"\n")
            files[path.name] = _file_record(path, len(rows))
    segment_counts = {}
    for segment in offered["segments"]:
        first, last = segment["first_formal_i"] - 1, segment["last_formal_i"]
        repeated = last * ratio.numerator // ratio.denominator - first * ratio.numerator // ratio.denominator
        segment_counts[segment["id"]] = {"REPEAT": repeated, "NEW": segment["planned"] - repeated}
    arrival_path = out / "planned-arrivals.jsonl"
    trace_path = out / "formal-trace.jsonl"
    trace_stream = trace_path.open("xb") if materialize else None
    try:
        with arrival_path.open("xb") as arrival_stream:
            for index, arrival in enumerate(offered["arrivals"]):
                category = ("REPEAT" if (index + 1) * ratio.numerator // ratio.denominator
                            > index * ratio.numerator // ratio.denominator else "NEW")
                identity = sum(requested_setup.values()) + index + 1
                plan_row = dict(arrival, global_i=identity, requested_category=category,
                                input_identity_materialized=materialize)
                arrival_stream.write(canonical(plan_row) + b"\n")
                if not materialize:
                    continue
                if inventory_new_only:
                    case = inventory_case(index, input_length)
                    row = dict(kind="novel", prompt=case["question"], intent_id=case["intent_id"],
                               expected_l3_hit=False, expected_answer_id="", max_tokens=512, stream=True)
                elif hit_condition == "all-hit":
                    seed_row = phases["source"][index % 4]
                    case = copy.deepcopy(by_i[seed_row["i"]]["original_case"])
                    case.update(label="reuse_allowed", label_origin="original_source_exact_repeat")
                    row = dict(kind="semantic_rewrite", prompt=seed_row["prompt"],
                               intent_id=seed_row["intent_id"], expected_l3_hit=True,
                               expected_answer_id="", max_tokens=512, stream=True)
                else:
                    row, case = bank.next(category)
                    if row["prompt"] in seen_prompts:
                        raise ValueError("non-hot content was recycled into exact HIT")
                    seen_prompts.add(row["prompt"])
                if category == "NEW":
                    if row["intent_id"] in new_intents:
                        raise ValueError("NEW intent repeats an earlier warm/formal fact")
                    new_intents.add(row["intent_id"])
                ordinal += 1
                if ordinal != identity:
                    raise AssertionError("global identity gap")
                row.update(i=identity, at_ms=arrival["at_ms"], warmup=False)
                raw = canonical(row)
                trace_stream.write(raw + b"\n")
                labels.append(dict(global_i=identity, phase="formal", phase_i=index + 1,
                    category=category, original_case=case, segment_id=arrival["segment_id"],
                    repeat_path=(None if category == "NEW" else
                                 "exact-source" if hit_condition == "all-hit" else "semantic-core"),
                    trace_row_sha256=hashlib.sha256(raw).hexdigest()))
                actual_lengths["formal"].append((len(row["prompt"]), len(row["prompt"].encode("utf-8"))))
    finally:
        if trace_stream is not None:
            trace_stream.close()
    files[arrival_path.name] = _file_record(arrival_path, len(offered["arrivals"]))
    if materialize:
        files[trace_path.name] = _file_record(trace_path, offered["planned"])
        label_path = out / "labels.jsonl"
        with label_path.open("xb") as stream:
            for label in labels:
                stream.write(canonical(label) + b"\n")
        files[label_path.name] = _file_record(label_path, len(labels))
    for segment in offered["segments"]:
        segment.update(preregistered_NEW=segment_counts[segment["id"]]["NEW"],
                       nominal_REPEAT=segment_counts[segment["id"]]["REPEAT"])
    counts = dict(source=requested_setup["source"], warmup=requested_setup["warmup"],
                  formal=offered["planned"], formal_NEW=new_count, formal_REPEAT=repeat_count,
                  all_business=sum(requested_setup.values()) + offered["planned"],
                  materialized_business=(sum(requested_setup.values()) + offered["planned"]) if materialize else 0,
                  unmaterialized_business=0 if materialize else sum(requested_setup.values()) + offered["planned"])
    lengths = {}
    for phase, values in actual_lengths.items():
        lengths[phase] = dict(n=len(values), chars_min=min((x[0] for x in values), default=None),
            chars_max=max((x[0] for x in values), default=None),
            UTF8_bytes_min=min((x[1] for x in values), default=None),
            UTF8_bytes_max=max((x[1] for x in values), default=None))
    manifest = dict(schema="full_range_rational_workload_v1", status="qualification_pending" if materialize else "unsupported_input_plan",
        ordinary_performance_entry_enabled=False, execution_admitted=False,
        cell_input_status=("supported_pending_runtime_qualification"
                           if materialize and cache_state == "warm" and not inventory_new_only else "not_admitted"),
        qualification_pending=True, files=files, planned_denominators=counts,
        input_materialized=materialize, unsupported_reasons=unsupported, admission_gaps=admission_gaps,
        data_manifest_sha256=sha(data_root / "manifest.json"), module_sha256=sha(__file__),
        frozen_dependency_sha256=sha(Path(__file__).with_name("extreme_load_workload.py")),
        peak_rps=offered["peak_rps"], profile=profile, formal_seconds=seconds,
        matrix_binding=matrix_binding,
        planned_arrivals_materialized=offered["arrivals_materialized"],
        planned_identity_representation=("individual exact timestamps" if offered["arrivals_materialized"] else
            "exact per-segment ID ranges, rate, count and local formula: start_ns+(segment_i-1)*1e9/rate"),
        formal_global_i_offset=sum(requested_setup.values()),
        rate_integral_requests=offered["rate_integral_requests"], segments=offered["segments"],
        cutoff_policy=offered["cutoff_policy"], trace_precision=offered["trace_precision"],
        hit_condition=hit_condition, nominal_repeat_fraction=_fraction(ratio),
        nominal_NEW_fraction=_fraction(1 - ratio), actual_HIT_fraction=None,
        nominal_rounding="repeat_count=floor(N*ratio), remainder independentNEW; per-segment actual nominal counts retained",
        formal_order="deterministically balanced nominal categories; original within-category case order retained; not v9 byte/order equivalence",
        cache_state=cache_state, cache_state_plan=dict(source_requested=requested_setup["source"],
            warmup_requested=requested_setup["warmup"], source_rps=1, warmup_rps=12,
            actual_empty_cache_verified=False, actual_warm_cache_verified=False,
            state_change_events=None, actual_state_qualification="not performed"),
        real_input_length=input_length, actual_input_lengths=lengths,
        inventory_oracle=(dict(schema="inventory_balance_v1", transaction_rows=6 if input_length == "medium" else 32,
            formula="opening+sum(incoming)-sum(outgoing)", opening_step=10000,
            worst_transaction_sum_change_bound=32 * (78 + 79), every_quantity_used=True,
            content_facts_determine_identity=True, real_input_only=True,
            source_contract_qualified=False, actual_embedding_context_qualified=False)
            if inventory_new_only else None),
        NEW_identity=("independent substantive inventory facts; every quantity affects the oracle; no identity salt"
                      if inventory_new_only else
                      "real independent original curated or answer-changing arithmetic facts; no recycled NEW and no identity salt"),
        output_contract=dict(Mock_work_units=[20, 80], max_tokens=512,
            actual_output_units=None, actual_output_histogram=None,
            preregistered_observation_strata=[[20, 39], [40, 59], [60, 80]],
            lengths_guaranteed_by_generator=False, real_model_tokens=False,
            NEW_applicability="not_applicable" if new_count == 0 else "requires_actual_generation",
            output_distribution_matching_qualified=False),
        immutable_files="exclusive create; failed/prepared plans retained; no delete or overwrite path",
        network_requests=0, processes_started=0)
    _save_new(out / "manifest.json", manifest)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--peak-rps", required=True)
    parser.add_argument("--profile", choices=("steady", "ramp", "burst", "recovery"), default="steady")
    parser.add_argument("--hit-condition", choices=tuple(RATIOS), default="original-mix")
    parser.add_argument("--cache-state", choices=("cold", "warm", "changing"), default="warm")
    parser.add_argument("--input-length", choices=("short", "medium", "long"), default="short")
    parser.add_argument("--generator")
    parser.add_argument("--matrix")
    parser.add_argument("--seconds", type=int, choices=(60, 180, 600), default=600)
    args = parser.parse_args()
    result = build_workload(args.data_root, args.out, args.peak_rps, args.profile,
                            args.hit_condition, args.cache_state, args.input_length, args.generator,
                            args.matrix, args.seconds)
    print(json.dumps(dict(manifest=str(Path(args.out) / "manifest.json"),
        status=result["status"], execution_admitted=False,
        planned=result["planned_denominators"])))
    return 0 if result["input_materialized"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
