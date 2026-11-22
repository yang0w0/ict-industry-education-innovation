"""Only the exact c32-p1-d asset0; static prefix/key identifiability, never native."""
import collections,gzip,hashlib,json,pathlib
from audit_key_opportunity import ROOT,normalized_messages,go_json,memo_preimage,read,sha,save,trim

BINDING=ROOT.parents[1]/'verification-decision-888-20261113-02/authority-resources-controller/controller-review/bindings/c32-p1-d.json'
def main():
    assert sha(BINDING)=='5a97c4010406ffbd4e7b4303f0098d4912ea2dac4c0152413f34728719db259c'
    binding=read(BINDING);native=binding['native'];asset=native['input_assets'][0]
    source=pathlib.Path(asset['source']);encoded=source.read_bytes()
    assert hashlib.sha256(encoded).hexdigest()==asset['source_sha256']=='6f0ef770844d078783a2ae03a045cf310ef980cabe0cae61fde6e15f12411a46'
    data=gzip.decompress(encoded)
    assert len(data)==asset['decoded_size_bytes']==12877654
    assert hashlib.sha256(data).hexdigest()==asset['decoded_sha256']=='51ad3cbd43a694b5a9b3590d947a1e174a6b50d371d4ef8dd915a71eadbff4ef'
    lines=data.splitlines();assert len(lines)==48000
    cfgref=binding['config'];cfgpath=pathlib.Path(cfgref['path']);assert sha(cfgpath)==cfgref['sha256']==native['full_config_sha256']
    cfg=read(cfgpath);models={m['name']:m for m in cfg['models']}
    seen={};sid_seen=set();first_repeat=None;prefixes=[];counts=collections.Counter();schemas=collections.Counter();params=collections.Counter();model_counts=collections.Counter();normalization_changed=0
    # Membership/equality uses actual normalized byte strings, not their digest.
    for i,line in enumerate(lines,1):
        row=json.loads(line);assert set(row)=={'session_id','payload'}
        assert row['session_id'] not in sid_seen;sid_seen.add(row['session_id'])
        p=row['payload'];assert set(p)=={'model','messages','temperature','max_tokens','stream'}
        assert len(p['messages'])==1 and p['messages'][0]['role']=='user'
        norm=normalized_messages(p);key=(p['model'],norm,p['temperature'],p['max_tokens'])
        # Validate the restricted actual GenerationParams encoding too; these
        # sentinels are NOT a claimed actual runtime tenant/revision/Extra.
        memo_preimage(p,'UNBOUND_NAMESPACE','UNBOUND_REVISION',None)
        if key in seen and first_repeat is None:first_repeat={'first_row':seen[key],'revisit_row':i}
        seen.setdefault(key,i);counts[key]+=1
        schemas[str(tuple(p['messages'][0].keys()))]+=1
        params[str((p['temperature'],p['max_tokens'],p['stream']))]+=1;model_counts[p['model']]+=1
        normalization_changed+=int(p['messages'][0]['content']!=trim(p['messages'][0]['content']))
        if i in (1,32,128,256,512,1024,1668,2048,4000,4002,4096,8192,12000,16000,24000,32000,48000):prefixes.append({'P':i,'D':len(seen),'H':i-len(seen)})
    assert len(seen)==48000 and first_repeat is None
    # Stronger: every normalized-messages field alone is distinct. Even
    # nonconstant unknown namespace values cannot merge distinct Go preimages.
    assert len({key[1] for key in seen})==48000
    old_profile=[]
    for name in model_counts:
        m=models.get(name)
        old_profile.append({'payload_model':name,'present_in_pinned_old_proposed_profile':m is not None,'model_revision_projection':(m.get('cache_revision') or m.get('backend_model') or m['name']) if m else None,'Extra_projection':{'max_ctx':str(m['max_context'])} if m and m.get('max_context',0)>0 else None})
    token=native.get('env',{}).get('ROUTECACHE_LOCAL_KEY')
    resolved_tenant=cfg.get('auth',{}).get('key_tenants',{}).get(token)
    refs={'binding':{'path':str(BINDING),'sha256':sha(BINDING)},'asset0':asset,'compressed_actual_bytes':len(encoded),'decoded_actual_bytes':len(data),'decoded_actual_rows':len(lines),'proposed_profile':{'path':str(cfgpath),'sha256':sha(cfgpath),'scope':'OLD_PROPOSAL_NOT_ACTUAL900_QUALIFICATION'},'900_code_proof':{'path':'CODE-PROOF.json','sha256':sha(ROOT/'CODE-PROOF.json')},'ignored_assets':'No asset1 labels/expected answers, heldout/private792 or banks opened; no target C: path accessed'}
    save(ROOT/'48K-SOURCE-RECEIPT.json',refs)
    result={'status':'EXACT_ASSET_STATIC_KEY_NO_REVISIT','records':48000,'unique_sessions':len(sid_seen),'unique_normalized_messages':48000,'complete_memo_preimage_classes':48000,'duplicate_excess':0,'first_key_revisit':None,'first_visit_interval_1based':[1,48000],'H_definition':'H(P)=P-D(P)=sum_k max(count_k(P)-1,0), fresh empty memo, no prefilling/cross-arm carry','closed_form':{'integer_domain':[0,48000],'D(P)':'P','H(P)':'0','first_revisit_boundary':'NONE_INSIDE_FROZEN_ASSET'},'prefix_summaries':[{'P':0,'D':0,'H':0}]+prefixes,'multiplicity_histogram':{'1':48000},'input_model_counts':dict(model_counts),'parameter_profiles':dict(params),'message_schemas':dict(schemas),'normalization_changed_rows':normalization_changed,'namespace':{'actual900_runtime_namespace':'UNKNOWN_NOT_BOUND_OR_OBSERVED','binding_native_role':native['role'],'binding_context_tenant':binding.get('context',{}).get('tenant_id'),'old_proposed_profile_projection':old_profile,'native_env_key_resolves_to_profile_tenant':resolved_tenant,'scope':'Old frozen proposed profile/body projection only, not new900 final CFG. No guessed authenticated tenant. Namespace uncertainty does not invalidate distinct-normalized-field proof.','proof':'900 fingerprint serializes NormalizedMessages as its own []byte/base64 field. All48000 values are different after actual trim/order rules; no TenantID/ModelRevision/Extra assignment can merge these structured preimages. SHA256 collision resistance is the product assumption; no literal Go-runtime key capture is claimed.'},'actual_dispatched_P':None,'actual_memo_hits':None,'actual_revisit_timestamps':None,'actual_TTL_publication_generation_LRU':'UNKNOWN_NOT_MEASURED','static_limits':'Static H is not observed hits, lookup eligibility, CPU/RPC savings or TTFT/TPOT benefit. Under original once-only prefix and fresh memo H is0 for ANY P<=48000. Unplanned client replay/retries/prime-Gateway traffic are outside this input-only calculation and must be separately captured.','initialization_metadata':{'steps':len(native['initialization_steps']),'services':dict(collections.Counter(s['request']['service'] for s in native['initialization_steps'])),'scope':'These four frozen priming steps address mock-a/mock-b, not Gateway; not counted as main requests or evidence of real runtime memo state.'},'diagnostic_observer':'Either nonnil Diagnostic OR nonnil Observer bypasses memo in900. Any future memo-specific pair must have both absent in both arms; diagnosticON traces cannot measure memo hits.','decision':'Exclude memoON as performance candidate on this exact48000 main pool; do not spend a window for a zero static opportunity. Do not replace it with65536, repeat/reorder/crop/prefill or carry across arms. Any genuinely revisiting workload is a separate scope.','guard_contract':'Existing memo stores final SemanticLookupResult, not retrieval candidates; cache hit skips lookup/evaluateReuse full verifier and reruns only outer finalFence/delivery binding. Do not describe as retrieval-only + every-request full guard; no wrong-reuse bug inferred from that alone.','historical161':'UNKNOWN_NOT_ATTRIBUTED','source900_W1_status':'Parent-reported actualbuild9e0eafd2... PUBLIC_FAIL; no SDK13/four-signal/publicPASS/native qualification here. Frozen source3e875/mapa779 receipts unchanged.','no_new_runtime_or_product_writes':True}
    save(ROOT/'48K-KEY-OPPORTUNITY.json',result)
    print(json.dumps({'asset_rows':48000,'decoded_sha256':asset['decoded_sha256'],'normalized_messages_unique':48000,'H_for_all_prefixes':'0 for0<=P<=48000','first_revisit':None,'actual_P':'UNKNOWN','actual_hits':'UNKNOWN','native':'NOT_RUN'}))
if __name__=='__main__':main()
