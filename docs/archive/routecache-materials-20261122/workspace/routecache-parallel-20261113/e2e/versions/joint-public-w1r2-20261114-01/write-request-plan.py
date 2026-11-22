"""Concrete serial schedule before source seals arrive; intentionally not signable."""
from prepare import ROOT,read,save,sha
OLD=ROOT.with_name('joint-public-w1-20261114-01')
old=read(OLD/'MACHINE-REQUEST-W1.json');budget=read(ROOT/'BUDGET-CONTRACT.json');target=read(ROOT/'TARGET-SELECTION.json')
go=old['module_discovery_command'][0];python=old['execute_argv'][0]
request={
 'state':'UNBOUND_CONCRETE_PLAN_NOT_SIGNABLE_NOT_AUTHORIZATION',
 'request_id':'joint-product-amplification-target-public-e2e-w1r2',
 'owner_thread':old['owner_thread'],'leader':old['leader'],'granted_by_thread_required':old['granted_by_thread_required'],
 'run_id':'joint-public-w1r2-20261114-01-run-01','root':str(ROOT),'source_root':str(ROOT/'source'),
 'candidate':'joint-candidate-891-893-892-c07-02',
 'final_source_zip_sha256':None,'final_source_map_sha256':None,'final_product_receipt_sha256':None,'final_controller_support_request_SHA':'PENDING_FINAL_FREEZE',
 'expected_product_files':900,'expected_Go_module_entries':516,'actual_final_product_count':'NOT_YET_INTAKEN',
 'selected_test_source_sha256':target['source_sha256'],'target_selection_sha256':sha(ROOT/'TARGET-SELECTION.json'),
 'target_before_fresh_build_and_services':True,'target_command':[go,*target['args']],
 'target_gate':'native exit0 AND packagepass1 AND exact all4roots/all6leaves/all7tests unique run1/pass1; no fail/skip/missing/duplicates/extra leaf; only then any fresh build/public dispatch',
 'target_source_is_product_test_no_overlay':True,'full_go_vet_owned_by_original_run_all_only':True,
 'target_vet':'-vet=off; no separately repeated full vet',
 'module_discovery_command':old['module_discovery_command'],'module_discovery_before_target_build_and_services':True,
 'limits':{**old['limits'],'wall_seconds_including_build_start_all_suites_signals_cleanup':1800},
 'budget_contract_sha256':sha(ROOT/'BUDGET-CONTRACT.json'),'budget':budget,
 'execute_argv':[python,'-B',str(ROOT/'controller.py'),'run','--grant','<NEW_COORDINATOR_GRANT>','--grant-sha256','<NEW_EXTERNAL_SHA256>'],
 'post_actual_runner_exit_finalize_argv':[python,'-B',str(ROOT/'controller.py'),'finalize','--grant-sha256','<SAME_NEW_EXTERNAL_SHA256>'],
 'source_intake_gate':['final external ZIP/map/receipt/seal pins','900 exact source/ZIP membership and hashes','exactly one test delta vs old900; other899 and4functionalCFG identical','actual Go/module subset','private SDK1357/modulecache2197 exact; final go.mod/go.sum compatibility','final controller/support/request hashes and independent leader review'],
 'private_GOCACHE':str(ROOT/'runtime/gocache'),'private_module_cache':str(ROOT/'runtime/modcache'),'private_SDK':str(ROOT/'runtime/sdk'),
 'same_new_private_cache_for_target_and_public':True,'fresh_build':'gateway and Mock only after strict target PASS, new root/bin; no old output reuse',
 'public':'one unchanged source/tests/run-all.ps1, DEFAULT25b functional profile, fullGo/vet/SDK13/signals4 once; no W2/W4/race/bench/formal-DG',
 'root_identity_policy':old['root_identity_policy'],'natural_job_settle_max_seconds':2,
 'required_grant_lifetime_at_admission_seconds':1800,
 'first_failure':'no later dispatch; no retry/extra packages/fallback/source edit; retained handles/Job cleanup then actual controller exit and external finalize',
 'old_ticket_reuse':False,'old_W1_or_product_write':False,'actual_Go_HTTP_Job':'NOT_RUN',
}
assert not (ROOT/'REQUEST-PLAN-UNBOUND.json').exists()
save(ROOT/'REQUEST-PLAN-UNBOUND.json',request)
print('READY: concrete UNBOUND1800s serial plan; no native execution')
