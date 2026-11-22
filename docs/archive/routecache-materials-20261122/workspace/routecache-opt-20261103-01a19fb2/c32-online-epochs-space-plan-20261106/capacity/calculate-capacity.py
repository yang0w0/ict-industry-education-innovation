"""Read frozen owning sources; measure actual Go encoding/json, no services.

Only this capacity directory is written. The candidate source is never edited.
"""
from pathlib import Path
import hashlib,json,re,subprocess,os,csv,io,sys

OUT=Path(__file__).resolve().parent
ROOT=OUT.parent.parent
CANDIDATE=ROOT/'c32-online-epochs-candidate-20261106'
identity_path=CANDIDATE/'source-identity.json'
identity=json.loads(identity_path.read_text(encoding='utf-8'))
SOURCE=Path(identity['worktree'])
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
source_path=SOURCE/'internal/routing/decode_guard.go'
base_path=CANDIDATE/'baseline/internal/routing/decode_guard.go'
online_path=SOURCE/'internal/routing/decode_guard_online.go'
api_path=SOURCE/'internal/api/decode_guard.go'
old=base_path.read_text(encoding='utf-8');new=source_path.read_text(encoding='utf-8')
online=online_path.read_text(encoding='utf-8');api=api_path.read_text(encoding='utf-8')
reason_literals=set(re.findall(r'(?:Reason\s*=\s*|reject\(|\["decode_guard_observation_reason"\]\s*=\s*)"([a-zA-Z0-9_]+)"',new+online+api))
longest_reason=max(reason_literals,key=len)
config_path=CANDIDATE/'candidate-config-redacted.json'
config=json.loads(config_path.read_text(encoding='utf-8'))
ids=[e['id'] for m in config['models'] for e in m['endpoints']]
longest_id=max(ids,key=len)
def declaration(text,name):
    start=text.index('type '+name+' struct {')
    first=text.index('{',start);depth=1;end=first+1
    while depth:
        depth+=(text[end]=='{')-(text[end]=='}');end+=1
    return text[start:end]
types=[]
for suffix,text in [('A',old),('B',new)]:
    for name in ['DecodeGuardNode','DecodeGuardDecision']:
        d=declaration(text,name)
        d=d.replace('DecodeGuardNode','DecodeGuardNode'+suffix).replace('DecodeGuardDecision','DecodeGuardDecision'+suffix)
        types.append(d)
code=r'''package main
import("encoding/json";"fmt";"math";"reflect";"time")
__TYPES__
var stamp=time.Date(9999,12,31,23,59,59,999999999,time.FixedZone("",8*3600))
var floatWitness = -math.Nextafter(1e-6,math.Inf(1))
func fill(v reflect.Value){
 if v.Type()==reflect.TypeOf(time.Time{}){v.Set(reflect.ValueOf(stamp));return}
 switch v.Kind(){
 case reflect.Struct:for i:=0;i<v.NumField();i++{if v.Field(i).CanSet(){fill(v.Field(i))}}
 case reflect.Slice:v.Set(reflect.MakeSlice(v.Type(),2,2));for i:=0;i<2;i++{fill(v.Index(i))}
 case reflect.String:v.SetString("__REASON__")
 case reflect.Uint64:v.SetUint(^uint64(0))
 case reflect.Int,reflect.Int64:v.SetInt(math.MaxInt64)
 case reflect.Float64:v.SetFloat(floatWitness)
 case reflect.Bool:v.SetBool(false)
 }
}
func bytes(x any)[]byte{b,e:=json.Marshal(x);if e!=nil{panic(e)};return b}
func main(){
 var b DecodeGuardDecisionB;fill(reflect.ValueOf(&b).Elem())
 b.Phase="initialization";b.BuilderPhase="calibration";b.Original="__ID__";b.Chosen="__ID__"
 for i:=range b.Nodes{b.Nodes[i].InstanceID="__ID__";b.Nodes[i].FitSamples=256;b.Nodes[i].CalibrationSamples=256}
 var a DecodeGuardDecisionA
 oldKeys:=map[string]json.RawMessage{};json.Unmarshal(bytes(a),&oldKeys)
 bMap:=map[string]json.RawMessage{};json.Unmarshal(bytes(b),&bMap)
 addedDecision:=[]string{};stripped:=map[string]json.RawMessage{}
 for k,v:=range bMap{if _,ok:=oldKeys[k];ok{stripped[k]=v}else{addedDecision=append(addedDecision,k)}}
 var oldNode DecodeGuardNodeA;oldNodeKeys:=map[string]json.RawMessage{};json.Unmarshal(bytes(oldNode),&oldNodeKeys)
 nodes:=[]map[string]json.RawMessage{};json.Unmarshal(bMap["nodes"],&nodes)
 addedNode:=[]string{}
 for k:=range nodes[0]{if _,ok:=oldNodeKeys[k];!ok{addedNode=append(addedNode,k)}}
 for _,n:=range nodes{for _,k:=range addedNode{delete(n,k)}}
 stripped["nodes"]=bytes(nodes)
 flat:=map[string]any{"decode_guard_observation_accepted":false,"decode_guard_observation_reason":"__REASON__",
 "decode_guard_processing_epoch":^uint64(0),"decode_guard_processing_phase":"calibration","decode_guard_observation_active_version":^uint64(0)}
 projection:=map[string]any{};for k,v:=range flat{projection[k]=v};projection["decode_guard_decision"]=b
 // A zero-valued two-node decision is a lower serialization envelope for
 // same-presence rows; do not use it to assume A and B have equal MISS sets.
 a.Nodes=make([]DecodeGuardNodeA,2)
 floatJSON:=bytes(floatWitness)
 output:=map[string]any{"added_decision_fields":addedDecision,"added_node_fields":addedNode,
 "added_flat_fields":flat,"new_fields_bytes_per_emitted_request":len(bytes(b))-len(bytes(stripped))+len(bytes(flat))-1,
 "B_full_guard_projection_witness_bytes":len(bytes(projection))-1,"float_witness":string(floatJSON),"float_witness_bytes":len(floatJSON),
 "common_guard_float_fields":13,"float_JSON_conservative_bound":32,"A_two_node_zero_envelope_bytes":len(bytes(a)),
 "B_decision_witness_bytes":len(bytes(b)),"max_timestamp_JSON_bytes":len(bytes(stamp)),"B_projection_witness":json.RawMessage(bytes(projection))}
 fmt.Println(string(bytes(output)))
}
'''.replace('__TYPES__','\n'.join(types)).replace('__REASON__',longest_reason).replace('__ID__',longest_id)
(OUT/'measure.go').write_text(code,encoding='utf-8')
env=dict(os.environ,GOCACHE=str(CANDIDATE/'scratch/go-cache'),GOTMPDIR=str(CANDIDATE/'scratch/go-tmp'),CGO_ENABLED='0',GOPROXY='off',GOSUMDB='off',GOTOOLCHAIN='local',GOENV='off',GOWORK='off',GOMAXPROCS='2')
command=[str(ROOT.parent/'tools/go127/bin/go.exe'),'run','-p=2',str(OUT/'measure.go')]
if '--reuse-serialization' in sys.argv:
    measured=json.loads((OUT/'serialization.log').read_text(encoding='utf-8'))
else:
    p=subprocess.run(command,cwd=OUT,env=env,capture_output=True,text=True,timeout=120)
    (OUT/'serialization.log').write_text(p.stdout+p.stderr,encoding='utf-8')
    assert p.returncode==0,p.stdout+p.stderr
    measured=json.loads(p.stdout)
assert set(measured['added_decision_fields'])=={'model_read_at','builder_epoch','builder_phase','active_version'}
assert measured['added_node_fields']==['active_version']
assert len(longest_reason)<=64
cap=48000+4
pure_new=measured['new_fields_bytes_per_emitted_request']*cap
# Entire B guard projection is a conservative increment even if A has no guard
# for corresponding input. This deliberately double-counts inherited fields.
guard_projection=measured['B_full_guard_projection_witness_bytes']+13*(32-measured['float_witness_bytes'])
guard_added=guard_projection*cap
request_widths={'arm':2,'native_uuid':64,'input_sha256':64,'input_ordinal':5,'kind':14,'cache_status':8,'backend_id':len(longest_id),'status':8,
    'ttft_ms':32,'tpot_ms':32,'backend_queue_ms':32,'backend_decode_ms':32,'guard_reason':64,'supported_nodes':1,'redirected':1,
    'active_version':20,'observation_accepted':1,'observation_reason':64,'processing_epoch':20,'processing_phase':11,'error_sha256':64}
pair_widths={'comparison':4,'input_ordinal':5,'input_sha256':64,'group':32,'A_node':len(longest_id),'B_node':len(longest_id),'ttft_delta_ms':32,'tpot_delta_ms':32}
cell_widths={'arm':2,'epoch':20,'node':len(longest_id),'prompt_band':20,'output_band':20,'occupancy_band':20,'fit_count':3,'cal_count':3,
    'predicted_T':32,'predicted_D':32,'error_T':32,'error_D':32,'fit_oldest':35,'fit_latest':35,'cal_oldest':35,'cal_latest':35,
    'active_version':20,'supported':5,'reason':64}
def csv_width(name,widths):
    buffer=io.StringIO(newline='');writer=csv.writer(buffer,lineterminator='\n')
    writer.writerow(['9'*n for n in widths.values()])
    row=buffer.getvalue().encode('ascii')
    (OUT/(name+'-row-witness.csv')).write_bytes(row)
    assert len(row)==sum(widths.values())+len(widths)
    return len(row)
row=csv_width('request',request_widths);pair_row=csv_width('pair',pair_widths);cell_row=csv_width('cell',cell_widths)
aggregate={'arm':'B2','epoch':2**64-1,'window_start_ns':2**63-1,'window_end_ns':2**63-1,
    **{k:cap for k in ['issued','HIT','MISS','both_supported','redirected','fit_accepted','cal_accepted','rejected','errors']},
    'used_cells':64,'active_cells':64,
    **{k:float(measured['float_witness']) for k in ['ttft_mean_ms','ttft_p50_ms','ttft_p95_ms','ttft_p99_ms','tpot_mean_ms','tpot_p50_ms','tpot_p95_ms','tpot_p99_ms']}}
aggregate_raw=(json.dumps(aggregate,separators=(',',':'),ensure_ascii=True,allow_nan=False)+'\n').encode('ascii')
(OUT/'aggregate-row-witness.jsonl').write_bytes(aggregate_raw)
aggregate_bound=len(aggregate_raw)+8*(32-len(json.dumps(float(measured['float_witness']))))
assert aggregate_bound<=1024
# A's frozen model stops changing at20s. Preserve every fitted cell once, with
# original timestamps; later20s state is exactly reconstructed from that table
# and the recorded clock. Do not falsely apply B's64-slot cap to original A.
# Each accepted feedback can create at most one new fitted cell. The unique
# real request context admits feedback once, so cap48004 is an unconditional
# request-count bound, independent of raw load, reservation or remote release.
A_cells=cap
cell_rows=2*A_cells+2*65*64
report_components={'all_requests_CSV_bytes':4*cap*row,'common_input_delta_CSV_bytes':2*cap*pair_row,
    'per_cell_epoch_state_CSV_bytes':cell_rows*cell_row,
    'epoch_aggregate_JSONL_bytes':4*65*1024,'headers_and_indexes_bytes':512*1024,'summary_and_receipts_bytes':4*1024*1024}
report_cap=192*1024*1024
assert sum(report_components.values())<=report_cap,report_components
old_arm=585917669;old_group=2418003526;old_report=25165824;archive=49167026
unknown_reserve=64*1024*1024
result={'schema':'online_epochs_incremental_capacity_v1','scope':'plan only; no inventory scan, source edit, race rerun, services or load',
    'input_identity_sha256':sha(identity_path),'candidate_binary_sha256':identity['binary']['sha256'],'max_requests_per_arm_including_initialization':cap,
    'new_field_exact_serialization':measured,'longest_reason_literal':longest_reason,'reason_literal_max_bytes':len(longest_reason),
    'node_ID_envelope':{'native_ids':['mock-a','mock-b'],'all_configured_max_bytes':len(longest_id),'used_max_ID':longest_id,'nodes_per_decision':2},
    'strict_new_field_bound':{'bytes_per_emitted_request':measured['new_fields_bytes_per_emitted_request'],'one_copy_per_request_including_initialization':True,
        'per_B_arm_bytes':pure_new,'two_B_arms_bytes':2*pure_new},
    'conservative_full_guard_projection_allowance':{'bytes_per_request':guard_projection,'per_B_arm_bytes':guard_added,'two_B_arms_bytes':2*guard_added,
        'covers_new_fields_plus_all_existing_guard_value_widths_and_changed_guard_presence':True,'inherited_legacy_guard_bytes_double_counted_deliberately':True},
    'old_forecast':{'per_arm_bytes':old_arm,'group_bytes':old_group,'report_bytes':old_report,'archive_transient_bytes':archive,
        'observer_all_writer_bound_per_arm_bytes':98316289,'mmap_per_arm_bytes':15635880,'no_future_compression_discount':True,'whole_arm_is_empirical_not_mathematical_hard_bound':True},
    'report_design':{'request_columns_max_bytes':request_widths,'request_row_bytes':row,'request_rows_group':4*cap,
        'pair_columns_max_bytes':pair_widths,'pair_row_bytes':pair_row,'pair_rows_group':2*cap,
        'cell_columns_max_bytes':cell_widths,'cell_row_bytes':cell_row,'cell_rows_group':cell_rows,
        'aggregate_schema_keys':list(aggregate),'aggregate_serialized_witness_bytes':len(aggregate_raw),'aggregate_numeric_envelope_bytes':aggregate_bound,
        'aggregate_reason_histograms':'not duplicated perwindow; full reasons are retained in every request and cell table',
        'A_frozen_cells_per_arm':A_cells,'A_cell_bound_derivation':'each accepted request feedback creates at most one cell; one feedback per unique real decision; totalrequests<=48004 including4init (init exclusion only tightens this)',
        'A_time_series_storage':'one final static cell record plus actualtimestamps; no training after20s, so laterages/support are exact clock-derived views, not repeated physical copies',
        'components':report_components,'derived_total_bytes':sum(report_components.values()),'reserved_total_bytes':report_cap,
        'remaining_report_bytes':report_cap-sum(report_components.values()),
        'conditions':['UTF-8 ASCII enum/hash/numeric fields only; LF rows; no raw error/body/prompt/JSON dump columns',
            'one all-request row per UUID incl init; two common-input comparison tables each<=48004 rows',
            'B20-second state includes at most64cells/arm/epoch and65 lifecycle epochs/arm; A frozen grid stored once with originaltimestamps and reconstructed laterages; plus1024-byte epoch aggregates',
            'A cell count bound is unique-request count48004, not B64slot limit, nativeC32 or a physical resource release inference',
            'future reporter must enforce these formats/caps or reforecast before admission; current plan does not implement them']},
    'nonzero_forecast_uncertainty_allowance':{'group_bytes':unknown_reserve,'per_arm_bytes':unknown_reserve//4,
        'status':'planning reserve, not a proven upper bound','why':'changed routing/cache/request mix can alter preexisting log/native/dependency growth; unrelated process/error output has no source hard byte cap'},
    'proposed_group_forecast_bytes':old_group+2*guard_added+(report_cap-old_report)+unknown_reserve,
    'proposed_per_A_active_or_retained_bytes':old_arm+unknown_reserve//4,
    'proposed_per_B_active_or_retained_bytes':old_arm+guard_added+unknown_reserve//4,
    'archive_transient_policy':'retain inherited49167026: service logs are streaming gzip from inception (log_capture.py), not a new full uncompressed archive target; B guard allowance is budgeted at uncompressed1:1, no assumed compression savings. Other archive targets remain inherited frozen observer/Qdrant scope.',
    'inputs':[], 'new_charge_seconds':0}
paths=[identity_path,source_path,base_path,online_path,api_path,config_path,SOURCE/'internal/accesslog/accesslog.go',SOURCE/'cmd/gateway/async_log.go',
    SOURCE/'internal/api/server.go',ROOT/'c32-online-epochs-abba-20261106/runner/preflight-spec.json',ROOT/'c32-toolchain-fixed-20261106/reporting/forecast-audit.json',
    ROOT/'c32-toolchain-fixed-20261106/observer/rc_native_end_observer/observer.py',ROOT/'log_capture.py',ROOT/'dg22-parser-pair-20261105/runner-v3/plan.json']
frozen={e['path']:e['sha256'] for e in identity['source_inputs']}
for path in paths:
    digest=sha(path)
    if str(path) in frozen:assert digest==frozen[str(path)],str(path)
    result['inputs'].append({'path':str(path),'bytes':path.stat().st_size,'sha256':digest,'matches_candidate_freeze':digest==frozen[str(path)] if str(path) in frozen else None})
before_guard=next(c['before_sha256'] for c in identity['changes'] if c['relative_path']=='internal/routing/decode_guard.go')
assert sha(base_path)==before_guard
result['A_struct_matches_frozen_baseline']=True
result['serialization_check']={'command':command,'exit_code':0,'generated_source_sha256':sha(OUT/'measure.go'),
    'saved_stdout_sha256':sha(OUT/'serialization.log'),'actual_Go_encoding_json':True,
    'reused_previous_successful_serialization_this_invocation':'--reuse-serialization' in sys.argv}
(OUT/'capacity.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'new_fields_per_row':measured['new_fields_bytes_per_emitted_request'],'guard_projection_per_row':guard_projection,
    'guard_increment_per_B':guard_added,'report_derived':sum(report_components.values()),'report_reserved':report_cap,
    'proposed_group':result['proposed_group_forecast_bytes'],'A_arm':result['proposed_per_A_active_or_retained_bytes'],'B_arm':result['proposed_per_B_active_or_retained_bytes']}))
