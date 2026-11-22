import csv
import json
from pathlib import Path
from screen_exact import HERE,load,sha


def table(p):
    with open(p,encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))


def main():
    primary=HERE.parent/"primary";differences=[]
    own=load(HERE/"INDEPENDENT.json")
    theirs={(int(r["arm"]),tuple(json.loads(r["key"]))):r for r in table(primary/"cells.csv")}
    cell_count=0
    for arm in own["arms"]:
        for cell in arm["cells"]:
            key=(arm["arm"],tuple(cell["key"]));other=theirs[key]
            mapping={"fit_n":"fit_count","cal_n":"cal_count","holdout_n":"holdout_count","fit_ready_ns":"fit_ready_ns","cal_ready_ns":"cal_ready_ns","holdout_ready_ns":"ready_ns","passed":"passed"}
            for a,b in mapping.items():
                left="" if cell[a] is None else str(cell[a])
                if left!=other[b]:differences.append([key,a,left,other[b]])
            if cell["holdout_n"]==8:
                for a,b in [("T","T_covered"),("D","D_covered"),("joint","joint_covered")]:
                    if cell["holdout_hits"][a]!=int(other[b]):differences.append([key,a,cell["holdout_hits"][a],other[b]])
            if cell["holdout_ready_ns"] is not None:
                for a,b in [("remaining_native_after_holdout_ready_ns","native_decisions_after_holdout_ready"),("remaining_after20_nonredirected_after_hold8","native_nonredirected_at_least20_after_holdout_ready")]:
                    if cell[a]!=int(other[b]):differences.append([key,a,cell[a],other[b]])
            cell_count+=1
    ours={(r["arm"],r["request_id"],r["stage"]):r for r in table(HERE/"cell-stages.csv")}
    roles={"fit":"fit","cal":"calibration","hold":"holdout"}
    other_samples={(r["arm"],r["request_id"],roles[r["role"]]):r for r in table(primary/"samples.csv") if r["role"] in roles}
    assert len(ours)==len(other_samples)==232 and set(ours)==set(other_samples)
    for key,r in ours.items():
        for a,b in [("selected_ns","selected_ns"),("observed_ns","observed_ns")]:
            if r[a]!=other_samples[key][b]:differences.append([key,a,r[a],other_samples[key][b]])
        for a,b in [("T","TMS"),("D","DMS")]:
            if float(r[a])!=float(other_samples[key][b]):differences.append([key,a,r[a],other_samples[key][b]])
        if tuple(json.loads(r["cell"]))!=tuple(json.loads(other_samples[key]["key"])):differences.append([key,"cell"])
    decisions={(r["arm"],r["request_id"]):r for r in table(HERE/"decisions.csv")}
    other_decisions={(r["arm"],r["request_id"]):r for r in table(primary/"decisions.csv")}
    assert len(decisions)==len(other_decisions)==3103 and set(decisions)==set(other_decisions)
    mapping={"baseline_final":"actual_DG22_final","alternate":"alternate","selected_ns":"selected_ns","old_valid_redirect":"original_DG22_redirected","original_319_322_subset":"original_unsupported_cohort","both_models_prior_passed_not_expired":"both_supported_at_selection","potential_supported_nonredirected":"potential_change","strict_marker":"strict_marker","decode_saving_lower":"lower_decode_saving","first_body_loss_upper":"upper_first_body_loss"}
    for key,r in decisions.items():
        for a,b in mapping.items():
            if r[a]!=other_decisions[key][b]:differences.append([key,a,r[a],other_decisions[key][b]])
        if abs(float(r["native_client_TPOT"])-float(other_decisions[key]["actual_client_TPOT"]))>1e-12:differences.append([key,"client_TPOT"])
    result={"passed":not differences,"exact_cells_checked":cell_count,"selected_stage_samples_checked":232,"native_decisions_checked":3103,"differences":differences,"primary_sha256":{p.name:sha(p) for p in [primary/"SUMMARY.json",primary/"cells.csv",primary/"samples.csv",primary/"decisions.csv"]},"independent_result_sha256":sha(HERE/"INDEPENDENT.json"),"comparison_script_sha256":sha(Path(__file__)),"scope":"single first8 locked temporal scheme only; no new screening or retuning"}
    (HERE/"primary-crosscheck.json").write_text(json.dumps(result,ensure_ascii=True,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result));raise SystemExit(0 if result["passed"] else 1)


if __name__=="__main__":main()
