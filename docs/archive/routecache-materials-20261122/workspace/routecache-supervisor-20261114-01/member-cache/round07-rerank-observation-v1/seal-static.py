"""Offline-only packaging. Does not invoke Go, formatter, HTTP or services."""
import difflib
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT/'source'
PARENT = ROOT.parent/'round05-observation-v1/source'
FORMAT = json.loads((ROOT/'FORMAT-ONLY-PROOF.json').read_text(encoding='utf-8')) if (ROOT/'FORMAT-ONLY-PROOF.json').exists() else None
FORMAT_FILES = {item['path']: item for item in FORMAT['files']} if FORMAT else {}
REPAIR = json.loads((ROOT/'REPAIR-CHECKS.json').read_text(encoding='utf-8')) if (ROOT/'REPAIR-CHECKS.json').exists() else None
REPAIR_FILES = {item['path']: item for item in REPAIR['files']} if REPAIR else {}


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read(p):
    return p.read_text(encoding='utf-8').replace('\r\n','\n')


def write(name, value):
    (ROOT/name).write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


def reverse_repair(rel, text):
    if rel not in REPAIR_FILES:
        return text
    item = REPAIR_FILES[rel]
    before = Path(REPAIR['prior_archive'])/'source'/rel
    assert sha(SOURCE/rel) == item['after_sha256'] and sha(before) == item['before_sha256']
    lines = text.splitlines(keepends=True)
    for edit in reversed(item['edits']):
        start, end = edit['after_start'], edit['after_end']
        assert ''.join(lines[start:end]) == edit['after']
        lines[start:end] = edit['before'].splitlines(keepends=True)
    result = ''.join(lines)
    assert result == read(before)
    return result


def balanced(text):
    # Lexical delimiter check only. Not a Go parser/compiler.
    stack = []
    i = 0
    while i < len(text):
        if text.startswith('//', i):
            j = text.find('\n', i); i = len(text) if j < 0 else j+1; continue
        if text.startswith('/*', i):
            j = text.find('*/', i+2); assert j >= 0; i = j+2; continue
        c = text[i]
        if c in ('"', "'", '`'):
            q = c; i += 1
            while i < len(text):
                if q != '`' and text[i] == '\\': i += 2; continue
                if text[i] == q: i += 1; break
                i += 1
            else: raise AssertionError('unterminated literal')
            continue
        if c in '({[': stack.append(c)
        elif c in ')}]': assert stack and stack.pop() == {')':'(', '}':'{', ']':'['}[c]
        i += 1
    assert not stack


changed = []
all_pins = {}
for p in sorted(SOURCE.rglob('*')):
    if not p.is_file(): continue
    rel = p.relative_to(SOURCE).as_posix()
    parent = PARENT/rel
    all_pins[rel] = sha(p)
    if parent.exists() and sha(p) == sha(parent): continue
    assert rel.startswith('internal/cache/') or rel == 'docs/interfaces/cache.md', rel
    assert p.stat().st_nlink == 1
    changed.append(dict(path=rel, parent_sha256=sha(parent) if parent.exists() else None, candidate_sha256=sha(p)))
assert not any(p.is_file() and not (SOURCE/p.relative_to(PARENT)).exists() for p in PARENT.rglob('*'))
expected = {'internal/cache/semantic.go','internal/cache/semantic_speculation.go','internal/cache/semantic_observation.go',
    'internal/cache/semantic_rerank_memo.go','internal/cache/semantic_observation_test.go',
    'internal/cache/semantic_rerank_observation.go','internal/cache/semantic_rerank_observation_test.go','docs/interfaces/cache.md'}
assert {x['path'] for x in changed} == expected
assert all_pins['internal/cache/semantic_reuse_shadow.go'] == '1febea3a9a747684e93822d6d8dc4a83178aaace956c27eb78025149bc1d2d4f'
write('SOURCE-PINS.json',all_pins)
source_manifest = dict(path=str(ROOT/'SOURCE-PINS.json'),sha256=sha(ROOT/'SOURCE-PINS.json'))
if REPAIR:
    for rel in REPAIR_FILES: reverse_repair(rel, read(SOURCE/rel))

projections = []
for rel in ['internal/cache/semantic.go','internal/cache/semantic_speculation.go','internal/cache/semantic_observation.go','internal/cache/semantic_rerank_memo.go']:
    text = reverse_repair(rel, read(SOURCE/rel))
    if FORMAT:
        fmt = FORMAT_FILES[rel]
        before = Path(FORMAT['prior_archive'])/'source'/rel
        format_baseline = Path(REPAIR['prior_archive'])/'source'/rel if rel in REPAIR_FILES else SOURCE/rel
        assert text == read(format_baseline)
        assert sha(format_baseline) == fmt['after_sha256'] and sha(before) == fmt['before_sha256']
        assert all(facts['equal'] and facts['before_sha256'] == facts['after_sha256'] for facts in fmt['lexical_proof'].values())
        text = read(before)
    if rel.endswith('/semantic.go'):
        text = text.replace('\tif observation != nil {\n\t\tobservation.RerankExecution = newSemanticRerankObservation(in.Observer)\n\t}\n','')
        endpoint_block = '\tvar applyObservedEnd, fallbackObservedEnd time.Time\n\tif observation != nil {\n\t\tif speculated {\n\t\t\tif ranking.Caller.Observed { applyObservedEnd = applyStarted.Add(time.Duration(ranking.Caller.NS)) }\n\t\t} else {\n\t\t\tapplyObservedEnd = fallbackStarted\n\t\t\tfallbackObservedEnd = rerankStarted.Add(rerankElapsed)\n\t\t}\n\t}\n'
        assert endpoint_block in text
        text = text.replace(endpoint_block, '')
        removed_prefixes = ('semanticRecordRerankSpeculation(', 'if !speculated { semanticRecordRerankFallback(',
            'var fallbackStarted time.Time', 'if observation != nil { fallbackStarted = time.Now() }',
            'rpcObservation := semanticBeginRerankRPC(', 'if rpcObservation != nil { defer semanticFinishRerankRPC(',
            'semanticRerankRPCPoint(', 'semanticRerankRPCStatus(')
        text = ''.join(line for line in text.splitlines(keepends=True) if not line.lstrip().startswith(removed_prefixes))
    elif rel.endswith('/semantic_speculation.go'):
        text = text.replace('\tobservation *semanticRerankWorkerResult\n','')
        text = text.replace('\t\ts.observation = result.observation\n','')
        block = '\t\tpublished := semanticSpeculativeScore{logit: candidates[0].logit, rerank: candidates[0].rerank, scores: scores, err: err, elapsed: time.Since(started)}\n\t\tif observed {\n\t\t\tpublished.observation = &semanticRerankWorkerResult{Begin: started, End: started.Add(published.elapsed), Dependency: semanticCompletedRerankDependency(observation)}\n\t\t}\n\t\tresult <- published'
        assert block in text
        text = text.replace(block,'\t\tresult <- semanticSpeculativeScore{logit: candidates[0].logit, rerank: candidates[0].rerank, scores: scores, err: err, elapsed: time.Since(started)}')
    elif rel.endswith('/semantic_observation.go'):
        text = text.replace('\trerank *semanticRerankWorkerFacts\n','')
        text = text.replace('\tRerankExecution *SemanticRerankObservation `json:"rerank_execution,omitempty"`\n','')
        text = text.replace('\t\to.rerank = semanticCloneRerankFacts(w.rerank)\n','')
    else:
        text = text.replace('semanticObserveRerankWork(', 'semanticObserveWork(')
        text = text.replace('\t\t\t\tobservation.rerank = &semanticRerankWorkerFacts{}\n','')
    assert text == read(PARENT/rel), rel
    projections.append(dict(path=rel, original_body_projection='EXACT_PARENT_AFTER_REPAIR_AND_PROVEN_FORMAT_REVERSAL' if REPAIR else ('EXACT_PARENT_AFTER_PROVEN_FORMAT_REVERSAL' if FORMAT else 'EXACT_NORMALIZED_TEXT_MATCH')))

for x in changed:
    if x['path'].endswith('.go'): balanced(read(SOURCE/x['path']))
helper = read(SOURCE/'internal/cache/semantic_rerank_observation.go')
if REPAIR:
    assert 'NS: result.Elapsed.Nanoseconds(), Observed: true' in helper
    assert 'Elapsed: published.elapsed' in read(SOURCE/'internal/cache/semantic_speculation.go')
    original = read(Path(REPAIR['prior_archive'])/'source/internal/cache/semantic_speculation.go')
    assert read(SOURCE/'internal/cache/semantic_speculation.go').split('func (s *semanticRerankSpeculation) apply(',1)[1] == original.split('func (s *semanticRerankSpeculation) apply(',1)[1]
    tests = read(SOURCE/'internal/cache/semantic_rerank_observation_test.go')
    assert 'if run.WorkerEnd.NS-run.WorkerBegin.NS != run.WorkerRun.NS {' in tests
    assert 'func TestRound07PublishedWorkerElapsedIndependentOfApplyFallback(' in tests
for name in ('semanticRecordRerankSpeculation', 'semanticRecordRerankFallback'):
    body = helper.split('func '+name+'(', 1)[1].split('\nfunc ', 1)[0]
    assert 'time.Now()' not in body
caller_source = read(SOURCE/'internal/cache/semantic.go')
assert caller_source.index('ranking.Caller = semanticObservedSince(applyStarted)') < caller_source.index('var applyObservedEnd, fallbackObservedEnd')
assert caller_source.index('rerankElapsed := time.Since(rerankStarted)') < caller_source.index('var applyObservedEnd, fallbackObservedEnd')
for forbidden in ('go func', 'httptrace', 'sync.Mutex', '<-', 'client.Do', 'http.Client', 'context.WithTimeout', 'context.WithCancel'):
    assert forbidden not in helper
patch = []
for x in changed:
    rel = x['path']; parent = PARENT/rel
    patch.extend(difflib.unified_diff(read(parent).splitlines(keepends=True) if parent.exists() else [],
        read(SOURCE/rel).splitlines(keepends=True),fromfile='a/'+rel if parent.exists() else '/dev/null',tofile='b/'+rel))
(ROOT/'rerank-observation.patch').write_text(''.join(patch),encoding='utf-8',newline='\n')
receipt = dict(status='PASS_STATIC_ONLY_NOT_COMPILED',parent=str(PARENT),source=str(SOURCE),changed_files=changed,
    query_facts_included=False,production_projections=projections,lexical_delimiters='PASS_NOT_A_GO_PARSE',
    scope='M8 only plus its interface contract; no other source modified or removed',
    ordinary_private_copy='changed files st_nlink=1; shutil.copytree regular copy, no hardlinks',
    patch_sha256=sha(ROOT/'rerank-observation.patch'),Go='NOT_RUN',gofmt='NOT_RUN',HTTP='NOT_RUN',services='NOT_RUN',
    source_pins=all_pins,source_pin_manifest=source_manifest)
if FORMAT:
    receipt['format_only_proof'] = dict(path=str(ROOT/'FORMAT-ONLY-PROOF.json'),sha256=sha(ROOT/'FORMAT-ONLY-PROOF.json'))
    receipt['gofmt'] = 'NO_NEW_EXECUTION; recorded validator stdout applied58 candidate/new edits; retained11 exact inherited edits'
if REPAIR:
    receipt['observation_repair'] = dict(path=str(ROOT/'REPAIR-CHECKS.json'),sha256=sha(ROOT/'REPAIR-CHECKS.json'))
    receipt['gofmt'] = 'NOT_RUN_AFTER_REPAIR; earlier58formatter edits/11retained inherited edits remain historical provenance'
write('STATIC-CHECKS.json',receipt)
handoff = dict(status='READY_FOR_PATCH_REVIEW_NOT_RUNTIME_VALIDATED',source=str(SOURCE),parent=str(PARENT),
    source_pin_manifest=source_manifest,
    parent_control_binary_sha256='d1dcd301e18d520dabff32e9e247b55ef6f1e96be8eeba144763db39ce4f47a6',
    supersedes_reviewed_patch_sha256='64a55191fcd6a2dbe92b83d5f2b306f1812f82975dd901c978c290adb673df2c',
    caller_boundary_fix='Snapshot helpers accept explicit sampled endpoints only: adopted apply uses applyStarted+original Caller.NS; fallback apply uses existing fallbackStarted; fallback end uses original rerankStarted+rerankElapsed. No new clock/wait; original Caller/trace samples precede snapshots. Missing endpoint=null.',
    patch=dict(path=str(ROOT/'rerank-observation.patch'),sha256=sha(ROOT/'rerank-observation.patch')),
    static=dict(path=str(ROOT/'STATIC-CHECKS.json'),sha256=sha(ROOT/'STATIC-CHECKS.json')),
    builder=dict(path=str(Path(__file__)),sha256=sha(Path(__file__))),changed_files=changed,
    production_equivalence='Removing explicitly listed observation additions and restoring observation-helper wrapper/send spelling yields exact round05 normalized source for all four modified production files. This is a source projection, not semantic proof or runtime validation. Original errors, scores, inputs, body-close/RPC-finish order, cancellation/select/channel capacity, admission/deadlines/fences stay in place.',
    semantics=['existing Caller and trace elapsed captured before new snapshot work',
        'speculative worker end derived from existing started+published.elapsed; no elapsed fallback exported as completed worker',
        'only existing buffered result receive/done synchronization publishes deep copied completed facts; canceled/unobserved/mismatch no peek or extra wait',
        'normal direct/shared RPC facts use same fixed shape; process-local scalar worker token assigned only on existing observed actual RPC',
        'OFF no new diagnostic objects/IDs/timestamps; request_write/service enqueue/eval remain null',
        'fixed speculation/fallback slots, v1 extension, no HTTP/config/schema-version change'],
    tests_added=['TestRound07RerankHTTPBoundariesAndUnchangedScores','TestRound07ActualSpeculativeOwnerPublishesCopy',
        'TestRound07SpeculationMismatchCancelAndUnfinishedStayNull','TestRound07BusyFallbackKeepsTwoSlots',
        'TestRound07SharedOrUnobservedWorkerSnapshot','TestRound07DefaultOFFAndFixedMissingShape','TestRound07RerankFixedMaximumJSON','TestRound07CallerBoundariesExcludeFallbackAndCopy'],
    pending_checks=[
        'Patch review before sole validation member receives a runtime window; no member-cache Go execution.',
        'gofmt only touched Go files, verify no unrelated formatting; reseal source/patch hashes if formatting changes.',
        'go test ./internal/cache -run "TestRound07|TestSemanticObservation|TestSemanticSpeculation" -count=1',
        'go test -race ./internal/cache -run "TestRound07|TestSemanticObservation|TestSemanticSpeculation" -count=1',
        'go test ./internal/cache (only if coordinator authorizes broader module regression).',
        'Verify sizeof root <=544B, worker <=128B, old-shape JSON<=1536B and extension fixed max<=8192B; currently unexecuted.',
        'Review observer enabled/disabled compiled escape/alloc behavior; OFF helper allocation assertion included, not yet executed.',
        'Only after review/build passes, sole validation member may run separately authorized phaseON small sample. This is observation only, no performance optimization or promotion.'
    ],
    limitations=['No compiled/test result. Service task/request linkage, exact write, queue/eval, CPU attribution remain UNKNOWN.',
        'Shared worker snapshots are null if originally unobserved or caller returns before done; do not wait for diagnostic completeness.',
        'Existing result.elapsed excludes added snapshot publication work; caller/worker/RPC spans overlap and cannot be summed.',
        'Base snapshot cap explicitly rises512→544B for optional pointers; finite pointed objects and logging overhead require runtime verification.'],
    Go='NOT_RUN',native='NOT_RUN',HTTP='NOT_RUN',services='NOT_RUN',performance='NOT_RUN',new_strategy_candidate=False)
write('handoff.json',handoff)
if FORMAT:
    handoff.update(
        status='FORMAT_ONLY_RESEALED_READY_FOR_FINAL_BINARY_STRUCTURECHECK',
        supersedes_reviewed_patch_sha256=FORMAT['prior_patch_sha256'],
        supersedes_prior_review_fix_sha256='64a55191fcd6a2dbe92b83d5f2b306f1812f82975dd901c978c290adb673df2c',
        format_only_proof=dict(path=str(ROOT/'FORMAT-ONLY-PROOF.json'),sha256=sha(ROOT/'FORMAT-ONLY-PROOF.json')),
        format_builder=dict(path=str(ROOT/'apply_recorded_format.py'),sha256=sha(ROOT/'apply_recorded_format.py')),
        production_equivalence='First reverse the recorded formatter-only edits by their archived d4 and final hashes/identical canonical token, literal, comment and identifier streams; then remove the explicitly listed observation additions to obtain exact normalized round05 source for all four modified production files. No business/observation logic or test assertions changed. This is source/formatter evidence, not an independent semantic proof.',
        inherited_validation=FORMAT['prior_validation'],
        retained_old_format=FORMAT['retained_old_format'],
        new_execution=FORMAT['new_execution'],
        pending_checks=[
            'Only sole validator: actual final candidate binary build + buildinfo binding to final source pins, under coordinator authorization.',
            'Only sole validator: structurecheck under authorized window.',
            'Do not repeat completed whole-repository build/tests for this proven formatting-only change; existing d4 repository build and19packages/3346PASS events,8newroots retained separately.',
            'Optional race remains UNKNOWN after startup exit0xc0000139 before any test root; no retry or code workaround authorized.'
        ],
        limitations=[
            'Only formatting changed since d4. Prior repository-build/tests PASS retained; new final binary/buildinfo/structurecheck still pending.',
            'Raw build-validation overall FAILED_RETAINED due optional race startup failure; do not relabel it fully PASS or infer a code race result.',
            '11 exact inherited parent formatting edits deliberately retained in semantic.go; no blanket gofmt-clean claim.',
            'Service linkage, exact write, queue/eval and CPU attribution remain UNKNOWN; no performance claim.'
        ],
        Go='NOT_RUN_BY_OWNER_THIS_STEP',gofmt='RECORDED_STDOUT_APPLIED_ONLY',native='NOT_RUN',HTTP='NOT_RUN',services='NOT_RUN',performance='NOT_RUN')
    write('handoff.json',handoff)
if REPAIR:
    handoff.update(
        status='MINIMAL_OBSERVATION_REPAIR_READY_FOR_REVIEW_NOT_RUNTIME_VALIDATED',
        supersedes_reviewed_patch_sha256=REPAIR['prior_patch_sha256'],
        repair=dict(path=str(ROOT/'REPAIR-CHECKS.json'),sha256=sha(ROOT/'REPAIR-CHECKS.json')),
        actual_prior_failure=REPAIR['actual_result'],
        failure_evidence=REPAIR['failure_receipt'],
        historical_format_validation=FORMAT['prior_validation'] if FORMAT else None,
        inherited_validation='Historical build/tests precede this repair. Latest actual0671 compatible-CC race executed39roots/38PASS/1assertionFAIL/0DATA RACE warnings. Loader issue closed. New repair NOT_RUN.',
        production_equivalence='Reverse the four explicitly recorded minimal repair diffs to the pinned0671 archive; reverse prior proven formatting edits; remove original observation additions to obtain exact normalized round05 source for all four original production files. Original apply function remains byte-identical to0671. Added private Elapsed is immutable observed metadata only; no business/selection/trace fallback changes. This is static source evidence, not runtime proof.',
        tests_added=handoff['tests_added']+['TestRound07PublishedWorkerElapsedIndependentOfApplyFallback'],
        new_execution=dict(Go='NOT_RUN',gofmt='NOT_RUN',native='NOT_RUN',HTTP='NOT_RUN',services='NOT_RUN',tests='NOT_RUN'),
        pending_checks=[
            'Coordinator independent review of minimal observation repair before any Go/native authorization.',
            'Sole validator, existing compatible CC only, one targeted race invocation after authorization: go test -race ./internal/cache -run "^(TestRound07ActualSpeculativeOwnerPublishesCopy|TestRound07PublishedWorkerElapsedIndependentOfApplyFallback)$" -count=1',
            'Retain numeric assertion diagnostics and exact test/source/binary/toolchain pins; failures stop without retry-to-green.',
            'No re-download, unrelated full-repository suite, HTTP/C32/service run. Any final binary/buildinfo/structurecheck refresh requires coordinator scope.'
        ],
        limitations=[
            'Failed0671 numeric operands UNKNOWN_NOT_LOGGED. Source zero-sentinel defect located; cannot assert the historical run published0.',
            'New deterministic Go test source covers0/1ns/1000001ns, second crossing, different legacy elapsed, and unchanged apply zero fallback. None executed by owner.',
            'Original exact equality assertion retained with numeric operands. No tolerance, deletion or end-minus-begin self-proving replacement.',
            'Root/publicJSON shape and544B cap unchanged; gated private worker result grows8B. No performance/native qualification claimed.'
        ],
        Go='NOT_RUN',gofmt='NOT_RUN_AFTER_REPAIR',native='NOT_RUN',HTTP='NOT_RUN',services='NOT_RUN',performance='NOT_RUN')
    write('handoff.json',handoff)
sums = ['rerank-observation.patch','STATIC-CHECKS.json','handoff.json','seal_static.py','SOURCE-PINS.json']
if FORMAT: sums.extend(['FORMAT-ONLY-PROOF.json','apply_recorded_format.py'])
if REPAIR: sums.append('REPAIR-CHECKS.json')
(ROOT/'SHA256SUMS.txt').write_text(''.join(sha(ROOT/f)+'  '+f+'\n' for f in sums),encoding='utf-8')
print(json.dumps(dict(status=receipt['status'],changed=len(changed),projections=len(projections),patch_sha256=receipt['patch_sha256']),ensure_ascii=False))
