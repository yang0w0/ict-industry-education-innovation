"""Independent read-only check using the installed AIPerf model, loader and sequential sampler."""
import hashlib
from collections import Counter
from pathlib import Path
import importlib.metadata
import json

from aiperf.dataset.dataset_samplers import SequentialSampler
from aiperf.dataset.loader._delay_cap import DelayCapTracker
from aiperf.dataset.loader.mooncake_trace import MooncakeTraceDatasetLoader
from aiperf.dataset.loader.models import MooncakeTrace

here=Path(__file__).resolve().parent
d=here/'data'
requests=d/'requests.jsonl';labels=d/'labels.jsonl'
receipt=json.loads((d/'workload-audit.json').read_text(encoding='utf8'))
rows=[];ids=[];prefix=hashlib.sha256();prefix_labels=hashlib.sha256();parity=Counter()
with requests.open('rb') as f, labels.open('rb') as lf:
    for i,(raw,lraw) in enumerate(zip(f,lf,strict=True)):
        row=MooncakeTrace.model_validate_json(raw)
        lab=json.loads(lraw); sid=row.session_id;pp=row.payload
        assert sid==lab['session_id'] and lab['sequence_index']==i and sid.startswith('MX1-'+lab['cohort']+'-')
        assert row.timestamp is None and row.delay is None and pp['model']=='DeepSeek33BV3' and pp['temperature']==0 and pp['max_tokens']==512 and pp['stream'] is True
        assert len(pp['messages'])==1 and pp['messages'][0]['role']=='user' and hashlib.sha256(pp['messages'][0]['content'].encode()).hexdigest()==lab['prompt_sha256']
        rows.append(row);ids.append(sid);parity[i%2,lab['cohort']]+=1
        if i<6000:prefix.update(raw);prefix_labels.update(lraw)
assert len(ids)==len(set(ids))==48000
assert prefix.hexdigest()==receipt['byte_identical_prefix_sha256']['requests'] and prefix_labels.hexdigest()==receipt['byte_identical_prefix_sha256']['labels']
loader=object.__new__(MooncakeTraceDatasetLoader);loader._delay_cap_tracker=DelayCapTracker(None)
grouped=loader._group_traces(rows)
assert list(grouped)==ids and all(len(v)==1 for v in grouped.values())
conv=loader.convert_to_conversations(grouped)
assert len(conv)==len(ids) and all(len(z.turns)==1 and z.session_id==sid and z.metadata().conversation_id==sid for z,sid in zip(conv,ids,strict=True))
sampler=SequentialSampler(ids)
assert [sampler.next_conversation_id() for _ in range(len(ids))]==ids
with requests.open('rb') as f:rd=hashlib.file_digest(f,'sha256').hexdigest()
with labels.open('rb') as f:ld=hashlib.file_digest(f,'sha256').hexdigest()
assert rd==receipt['input_sha256'] and ld==receipt['labels_sha256']
result={'schema':'C32_600s_offline_aiperf_input_validation','passed':True,'actual_native_loader_and_sequential_sampler':True,
        'native_profile_activated':False,'aiperf_version':importlib.metadata.version('aiperf'),'requests':len(ids),'unique_ids':len(set(ids)),
        'all_single_turn':True,'one_shared_stream_for_native_dual_URL_and_gateway':True,'input_sha256':rd,'labels_sha256':ld,
        'historical_first6000_exact_bytes':True,'precompute_cap_at_600s_rps':80,'execution_arms':0,
        'note':'Finite sequential input avoids loops; per-phase export must independently prove actual issued count below cap and real peak32, worker4, RP2, 600s.'}
out=here/'native-loader-verification.json'
if out.exists():raise FileExistsError(out)
out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
print(json.dumps(result,ensure_ascii=False))
