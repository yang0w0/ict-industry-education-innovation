import csv
import json
from pathlib import Path
from audit_opportunity import HERE,load,sha


def table(p):
    with open(p,encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))


def main():
    primary=HERE.parent/"primary";differences=[]
    own=table(HERE/"samples.csv")
    own=[r for r in own if r["sample_role"] not in ["target_old_fit_0_10","target_old_cal_10_20"]]
    role=lambda s:s.replace("target_holdout_30_40","target_independent_holdout_30_40")
    key=lambda r:(r["arm"],r["request_id"],role(r["sample_role"]))
    ours={key(r):r for r in own}
    theirs={(r["arm"],r["request_id"],r["role"]):r for r in table(primary/"validation-samples.csv")}
    assert len(ours)==len(theirs)==len(own)==531 and set(ours)==set(theirs)
    for k,r in ours.items():
        for a,b in [("selected_relative_ns","selected_elapsed_ns"),("observed_relative_ns","observation_elapsed_ns"),("identity_generation","generation"),("prompt_band","prompt_band"),("expected_output_band","output_band"),("occupancy_band","occupancy_band")]:
            if r[a]!=theirs[k][b]:differences.append([k,a,r[a],theirs[k][b]])
        for a,b in [("T_ms","TMS"),("D_ms_per_Mock_unit","DMS"),("abs_T_residual","absolute_residual_TMS"),("abs_D_residual","absolute_residual_DMS")]:
            if abs(float(r[a])-float(theirs[k][b]))>1e-9:differences.append([k,a,r[a],theirs[k][b]])
    own_op={(r["arm"],r["request_id"]):r for r in table(HERE/"opportunities.csv")}
    other_op={(r["arm"],r["request_id"]):r for r in table(primary/"opportunities.csv")}
    assert len(own_op)==len(other_op)==641 and set(own_op)==set(other_op)
    for k,r in own_op.items():
        for a,b in [("selected_relative_ns","selected_elapsed_ns"),("original_node","original"),("alternative_node","alternate"),("activation_40s_reached","after40"),("arm_local_admissible","locally_validated_static_mark")]:
            if r[a]!=other_op[k][b]:differences.append([k,a,r[a],other_op[k][b]])
        for a,b in [("T_upper_ms","upper_first_body_difference"),("D_saving_lower_ms_per_Mock_unit","lower_decode_saving")]:
            left,right=r[a],other_op[k][b]
            if bool(left)!=bool(right) or left and abs(float(left)-float(right))>1e-9:differences.append([k,a,left,right])
    summary=load(primary/"SUMMARY.json");independent=load(HERE/"INDEPENDENT.json")
    assert summary["candidate_gate_passed"]==independent["overall_offline_pass"]==False
    for r,p in zip(independent["arms"],summary["arms"]):
        h=r["holdout"]
        assert [h["T_hits"],h["D_hits"],h["joint_hits"]]==[p["holdout_covered_counts"][n] for n in ["T","D","joint"]]
    result={"passed":not differences,"sample_rows_checked":531,"opportunity_rows_checked":641,"differences":differences,
            "independent_result_sha256":sha(HERE/"INDEPENDENT.json"),"primary_sha256":{p.name:sha(p) for p in [primary/"SUMMARY.json",primary/"validation-samples.csv",primary/"opportunities.csv"]},"comparison_script_sha256":sha(Path(__file__)),"no_new_load":True}
    (HERE/"primary-comparison.json").write_text(json.dumps(result,ensure_ascii=True,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result));raise SystemExit(0 if result["passed"] else 1)


if __name__=="__main__":main()
