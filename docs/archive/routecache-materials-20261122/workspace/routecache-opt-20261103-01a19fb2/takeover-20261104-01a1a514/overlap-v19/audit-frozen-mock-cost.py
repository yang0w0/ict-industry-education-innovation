"""M13 read-only contract addendum for the original frozen Mock, not a new Mock."""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent.parent
old=json.loads((BASE/'mock-curve-bound-audit.json').read_text('utf-8'))['provenance']
def sha(path):
    with Path(path).open('rb') as out:
        return hashlib.file_digest(out,'sha256').hexdigest()
assert sha(old['binary'])==old['binary_sha256']=='9ae942ffad5c35d32fde7824b6c379d620fa81cbf55a8da7135c5845134ce1b7'
assert sha(old['source'])==old['source_sha256']=='249dee8be2ee35164b4bfc9c1d87998e48dff118de201095ffa28a7a2411ddaa'
value={'schema':'frozen_mock_cost_contract_addendum_v1','owner':'M13 read-only audit',
    'scope':'Only the existing9ae942 Mock and its preserved build-source-manifest provenance; no source/runtime/curve change.',
    'binary':{'path':old['binary'],'sha256':sha(old['binary'])},
    'source':{'path':old['source'],'sha256':sha(old['source'])},
    'preserved_provenance':{key:{'path':old[key],'sha256':sha(old[key])} for key in ('build_source_manifest','release_manifest')},
    'new_reproducible_binary_proven':False,
    'rebuild_attempt':{'path':str(ROOT/'mock-source-identity.exe'),'sha256':sha(ROOT/'mock-source-identity.exe'),
        'result':'Different bytes from frozen artifact; not launched or substituted. Preserved packaging provenance remains the basis, not newly reproduced build identity.'},
    'terminal_statuses':['completed','cancelled_or_incomplete','injected_error','injected_overload','injected_503','capacity_rejected'],
    'registration_boundary':'Stage defer installs only after JSON parse and model/messages validation; earlier rejected/unparsed attempts can lack a stage.',
    'generation_work_units':'OutputWorkUnits increments after checking context and before each decode sleep. Sleep is not interruptible; quiescence prevents process-stop truncation of a started step. Include work even if no body was delivered.',
    'queue_prefill_cancellation':'Queue and prefill use time.Sleep; local context cancel/Close does not stop these sleeps or immediately end remote whole-work/inflight.',
    'remote_lifetime':'Only actual recorded stage endpoints are observed. Local Do/Close returns are not remote-stop ACKs. Quiescence supplies an aggregate all-work-ended witness, not per-request exact end timestamps.',
    'missing_values':{'first_content_elapsed_ms':'-1 is unobserved',
        'zero_default_fields':'Stage fields are scalar zero defaults. A zero endpoint/duration with no entry/completion witness is unknown, not a measured zero.',
        'role_send_failure':'Can return before GenerationDoneElapsedMS assignment; treat default0 end as unknown.',
        'decode_wall_when_unentered':'No decode-start witness means default or derived value is unavailable; do not add it as real elapsed decode work.'},
    'stage_logging':{'channel_capacity':4096,'async':True,'full_channel_drops_silently':True,
        'drop_counter_available':False,'shutdown_flush_ACK_available':False,
        'required_closure':'Retain lossless closed stdout and join every selected/prime actual attempt by ID. Unknown Do-only buckets, unexpected IDs or repeated work must be reported and cannot be filled0.',
        'conditional_no_overflow':'A fresh empty channel plus independently bounded total registered stage-producing attempts below4096 rules out capacity overflow, but never proves stop-time flushing. All expected terminal records must still be observed.'},
    'minimum_cost_gate':['Unchanged client native/HTTP/SSE/NEW-no-reuse gates.',
        'All primes and known business upstream attempts accounted by ID, stage completeness and real output units.',
        'MISS complete generation and units must match its actual delivered response.',
        'HIT permits only correctly witnessed unused/canceled backend work; include every actual executed unit and observed queue/prefill/decode cost.',
        'Unexpected actual errors, duplicate IDs/attempts or incomplete unit accounting fail screening.',
        'Precise remote-lifetime coverage remains separate from unit-count coverage; unknown is explicit.',
        'Fresh bounded aggregate inflight/queue/decode quiescence before Mock stop; no stop/kill to manufacture lower cost.'],
    'source_locations':{'struct_and_logger':'services/mock-backend/main.go:334-390',
        'defer_registration':'services/mock-backend/main.go:532-576','queue_prefill_sleep':'services/mock-backend/main.go:629-687',
        'decode_and_terminal':'services/mock-backend/main.go:790-870'},
    'new_load_or_service_started':False,'source_modified':False}
with (ROOT/'frozen-mock-cost-contract-v1.json').open('x',encoding='utf-8') as out:
    json.dump(value,out,indent=2,ensure_ascii=True)
    out.write('\n')
print(json.dumps({'original_binary_unchanged':True,'source_manifest_binding_rechecked':True,
    'reproducible_build_proven':False,'new_load_started':False}))
