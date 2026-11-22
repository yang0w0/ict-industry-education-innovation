"""Concrete claim/retest boundaries, pure file output, no execution authorization."""
from prepare import ROOT,read,save,sha
OLD=ROOT.with_name('final-replay-guard-v12-891-03')
identity=read(ROOT/'SOURCE-IDENTITY.json');public=read(OLD/'runs/public-run-all-01/RESULT.json');race=read(OLD/'race600/runs/targeted-race-01/RESULT.json')
save(ROOT/'EVIDENCE-MERGE-BOUNDARY.json',{'state':'OFFLINE_CLAIM_BOUNDARY_ONLY','source891_same':True,
    'source_zip_sha256':identity['source_zip_sha256'],'source_map_sha256':identity['source_map_sha256'],
    'public03':{'overall':'FAIL_UNCHANGED','result_sha256':sha(OLD/'runs/public-run-all-01/RESULT.json'),
        'functional_evidence':'10 suites/full Go/vet/SDK13/four expected signal cases passed with actual fresh binary SHAs; remains reusable as prior same-source functional evidence only',
        'lifecycle':'PID-generation root binding defect + forced Job cleanup; never upgraded to PASS'},
    'race03':{'overall':'FAIL_UNCHANGED','result_sha256':sha(OLD/'race600/runs/targeted-race-01/RESULT.json'),
        'functional_evidence':'two exact CGO1/GCC commands passed32 top/112 leaf/0fail/0skip, test exe SHAs captured; scoped prior functional evidence only',
        'lifecycle':'immediate close requested Job termination; pre-force exact active count/member attribution UNKNOWN; no natural-delay conclusion invented'},
    'may_merge':'explain unchanged891 product behavior and retain original functional evidence with its controller/run provenance',
    'must_not_merge':'03 FAIL + offline04 controls cannot establish04 native graceful cleanup or overall qualified PASS; minimal lifecycle run cannot substitute full gates',
    'complete04_public_requires':'new exact900 ticket: CGO0 public list first, both fresh builds/buildinfo, SDK probe/services, unchanged original run-all once with fullGo/vet/SDK13/four signals, exact retained-root guards, bounded natural Job0, all expected roots0/no force/source+SDK unchanged/ports free, original runner exit then independent finalize',
    'complete04_race_requires':'separate new exact600 ticket: original CGO1/ASCII GCC -race dependency list, both unchanged targeted race commands, actual Go JSON + both test-exe SHAs/identities, bounded natural Job0/no force, source/cache unchanged, original runner exit then independent finalize',
    'no_ticket_reuse':True,'actual_new04_Go_Job_services_race':'NOT_RUN'})
minimal={'state':'OPTIONAL_MINIMAL_NATIVE_LIFECYCLE_PROPOSAL_NOT_AUTHORIZED_NOT_REQUIRED_BEFORE_FULL_REQUESTS',
    'purpose':'smallest normal gateway-close proof; not full900/600 qualification and does not change03 FAIL',
    'owner_thread':'01a1d356-9a61-7e83-856d-6fbbf3f7fe90','separate_exact_ticket_required':True,
    'proposed_limits':{'total_seconds_including_start_ready_signals_cleanup':120,'cores':2,'tree_rss_mib':3072,'disk_mib':512,'log_mib':32},
    'config':{'path':str(ROOT/'CONFIG-PREPARED.json'),'sha256':sha(ROOT/'CONFIG-PREPARED.json')},
    'binary_source':'read-only actual03 fresh outputs; identity/source/config rechecked in any future ticket, no Go needed in this focused proposal',
    'binaries':{name:{'path':str(OLD/'bin'/name),'sha256':h} for name,h in public['binaries'].items()},
    'gateway_argv':[str(OLD/'bin/gateway.exe'),'-config',str(ROOT/'CONFIG-PREPARED.json'),'-semantic-shutdown-drain','8s'],
    'mock_argv_template':[str(OLD/'bin/mock-backend.exe'),'-addr','127.0.0.1:<9001|9002|9003>','-node-id','<mock-a|mock-b|mock-c>','-model-name','mock','-base-latency-ms','120','-tpot-ms','8','-tokens-min','16','-tokens-max','40','-max-inflight','200','-prefix-cache-capacity','0'],
    'sequence':['verify ticket/hash/current peers/own lease/ports/source/bin/config; whitelist env only',
        'create one owned Job under same04 helper; each root suspended -> assigned -> raw HANDLE/PID/FILETIME snapshot -> resume; retain handles',
        'start three Mock roots and gateway; local health/ready checks only; no model bank, external network, Go or benchmarks',
        'validate exact retained root HANDLE PID+creation FILETIME+owned membership before existing CTRL_BREAK helper; gateway drains8s and must exit0, then Mock roots exit0',
        'after all normal roots0, record initial accounting/member identity snapshots and wait at most2s inside remaining budget for natural Job0',
        'if identity mismatch/failure/persistent members/deadline, retain hard termination and overallFAIL; never force bit rewrite',
        'close handles, preserve raw events/UNKNOWN/limits/source/hash/ports; actual runner exit then independent finalize'],
    'success_claim':'normal gateway and Mock lifecycle only; raw FILETIME units100ns, clock accuracy UNKNOWN, psutil/display values separately sourced',
    'preferred_current_route':'submit both full04 original-scope requests immediately; their normal service/root close evidence covers this path without a third preliminary ticket',
    'actual_execution':'NOT_RUN'}
save(ROOT/'MINIMAL-GATEWAY-CLEANUP-PLAN.json',minimal)
print('Lifecycle claim/retest boundaries and optional minimal gateway proposal written;NOT_RUN')
