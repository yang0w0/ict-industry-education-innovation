"""Pure offline inventory/fixture/lexical checks; not a Go parser or compiler."""
from pathlib import Path
import argparse
import difflib
import hashlib
import json
import re
import check_observations

ROOT = Path(__file__).resolve().parent


def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def save(name, value):
    (ROOT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def go_mask(text):
    """Mask comments/literals solely for balanced delimiters/name inspection."""
    out = list(text)
    i = 0
    while i < len(text):
        end = None
        if text.startswith('//', i):
            end = text.find('\n', i)
            if end < 0:
                end = len(text)
        elif text.startswith('/*', i):
            pos = text.find('*/', i + 2)
            assert pos >= 0, 'unterminated comment'
            end = pos + 2
        elif text[i] in ['"', "'", '`']:
            quote = text[i]
            end = i + 1
            while end < len(text):
                if text[end] == quote:
                    end += 1
                    break
                if text[end] == '\\' and quote != '`':
                    end += 2
                else:
                    end += 1
            else:
                raise AssertionError('unterminated literal')
        if end is None:
            i += 1
        else:
            for j in range(i, min(end, len(out))):
                if out[j] != '\n':
                    out[j] = ' '
            i = end
    return ''.join(out)


def artifact_paths():
    for p in sorted(ROOT.rglob('*')):
        if p.is_file() and 'runtime' not in p.relative_to(ROOT).parts and p.name not in ['FILES-SHA256.json', 'DELIVERY.json']:
            yield p


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--seal', action='store_true')
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    if args.verify:
        manifest = read(ROOT / 'FILES-SHA256.json')
        assert {p.relative_to(ROOT).as_posix() for p in artifact_paths()} == set(manifest['files'])
        assert all(sha(ROOT / p) == h for p, h in manifest['files'].items())
        delivery = read(ROOT / 'DELIVERY.json')
        assert sha(ROOT / 'FILES-SHA256.json') == delivery['manifest_sha256']
        print(json.dumps({'status': 'PREPARATION_SEAL_VERIFIED', 'files': len(manifest['files']), 'native': 'NOT_RUN'}))
        return
    source = read(ROOT / 'SOURCE-SEAL.json')
    base = read(ROOT / 'BASE888-FILES-SHA256.json')
    assert len(base) == 888 and source['original_file_replacements'] == 0
    assert set(base).isdisjoint(source['additions'])
    for rel, expected in source['all_private_files'].items():
        assert sha(ROOT / 'private-source' / rel) == expected, rel
    original_source=Path(source['base_source_archive']).parent.parent / 'source'
    for rel, expected in base.items():
        assert sha(original_source / rel)==expected, 'sealed original888 source drift: '+rel
    assert {p.relative_to(ROOT / 'private-source').as_posix() for p in (ROOT / 'private-source').rglob('*') if p.is_file()} == set(source['all_private_files'])
    assert all(source['all_private_files'][p] == h for p, h in base.items())
    overlay_go = sorted((ROOT / 'overlay').rglob('*.go'))
    assert len(overlay_go) == 3
    names = []
    function_index=[]
    lexical = []
    for p in overlay_go:
        text = p.read_text(encoding='utf-8')
        assert text.startswith('//go:build publicregression\n')
        masked = go_mask(text)
        stack = []
        for ch in masked:
            if ch in '({[':
                stack.append(ch)
            elif ch in ')}]':
                assert stack and stack.pop() == {')': '(', '}': '{', ']': '['}[ch], str(p)
        assert not stack, str(p)
        names += re.findall(r'\bfunc\s+(TestPublicRegression\w+)\s*\(t\s+\*testing\.T\)', masked)
        for m in re.finditer(r'\bfunc\s+(TestPublicRegression\w+)\s*\(t\s+\*testing\.T\)',masked):
            function_index.append({'function':m.group(1),'path':p.relative_to(ROOT).as_posix(),
                                   'line':text[:m.start()].count('\n')+1,'sha256':sha(p),
                                   'scope':'ledger-only contract, not product HTTP' if m.group(1)=='TestPublicRegressionMissingRowLedger' else 'real product API/collector test',
                                   'compile':'NOT_COMPILED','runtime':'NOT_RUN'})
        lexical.append({'path': p.relative_to(ROOT).as_posix(), 'sha256': sha(p), 'delimiters': 'BALANCED',
                        'Go_AST': 'NOT_AVAILABLE_NOT_PERFORMED', 'Go_typecheck': 'NOT_RUN'})
    commands = read(ROOT / 'NATIVE-COMMANDS.json')
    assert sorted(names) == commands['actual_test_functions'] and len(names) == 13
    implementation = read(ROOT / 'IMPLEMENTATION-MAP.json')
    plan = read(ROOT / 'registration/DENOMINATORS.json')
    matrix = read(ROOT / 'registration/MATRIX.json')
    assert len(implementation['cases']) == 38 and plan['logical_request_count'] == 49
    assert len(implementation['authored_http_ids']) == 48
    assert len(implementation['authored_logical_ids']) == 49 and implementation['registered_ledger_negative_ids'] == ['L05-client']
    assert implementation['full_case_not_implemented'] == [] and implementation['collector_only_cases'] == []
    assert set(implementation['authored_http_ids']) <= {r['request_id'] for r in plan['planned_requests']}
    assert [r['case_id'] for r in implementation['cases']] == [r['id'] for r in matrix['cases']]
    for row in implementation['cases']:
        assert all(f in names for f in row['functions']) and row['runtime'] == 'NOT_RUN'
    fixture_index = read(ROOT / 'registration/FIXTURES.json')
    assert len(fixture_index['fixtures']) == 14
    for f in fixture_index['fixtures']:
        p = ROOT / 'overlay/internal/api/testdata/public_regression' / Path(f['path']).name
        assert sha(p) == f['sha256'] and p.stat().st_size == f['wire_bytes']
    derivation = read(ROOT / 'FIXTURE-DERIVATION.json')
    for item in derivation['original_spec_refs']:
        assert sha(Path(item['original'])) == item['sha256'] == sha(ROOT / item['copy'])
    bindings = read(ROOT / 'BINDINGS.json')
    assert bindings['G']['sha256'] == 'e657f10fe57edbad276153b60684f8d4793944360a0ff9935617de2730e85fe7'
    for key in ['G', 'coordinator_freeze', 'same_two_Mock_DeepSeek33BV3_profile_reference']:
        item = bindings[key]
        assert sha(ROOT / item['copy']) == item['sha256']
    for item in bindings['original_binaries']:
        assert sha(Path(item['path'])) == item['sha256'] and item['executed'] is False
    assert sha(Path(bindings['Go_tool']['path'])) == bindings['Go_tool']['sha256']
    assert all(sha(Path(x['path']))==x['sha256'] and not x['executed'] for x in bindings['Go_compiler_tools'])
    assert bindings['Go_tool']['version_text'] == 'go1.27.4' and not bindings['Go_tool']['executed']
    seam_path = ROOT / 'overlay/internal/cache/public_regression_probe.go'
    seam = seam_path.read_text(encoding='utf-8')
    seam_mask = go_mask(seam)
    assert not re.search(r'\b(if|for|switch|select)\b', seam_mask)
    assert re.findall(r'\bfunc\s+(\w+)\s*\(', seam_mask) == ['PublicRegressionBindStores', 'PublicRegressionActiveFlights']
    assert all(x in seam for x in ['o.l1 = l1', 'o.l2 = l2', 'o.store = NewMultiStore(l1, l2)', 'o.lock = lock', 'o.crossReplica = crossReplica'])
    delta = ''.join(difflib.unified_diff([], seam.splitlines(keepends=True), fromfile='/dev/null', tofile='b/internal/cache/public_regression_probe.go'))
    (ROOT / 'INSTRUMENTATION.diff').write_text(delta, encoding='utf-8')
    go_delta = ''.join(''.join(difflib.unified_diff([], p.read_text(encoding='utf-8').splitlines(keepends=True),
                                                 fromfile='/dev/null', tofile='b/' + p.relative_to(ROOT / 'overlay').as_posix()))
                       for p in overlay_go if p.parent.name == 'api')
    (ROOT / 'TESTS.diff').write_text(go_delta, encoding='utf-8')
    proof = {'baseline_file_edits': 0, 'all_888_original_hashes_preserved': True,
             'probe_added_file': 'overlay/internal/cache/public_regression_probe.go',
             'probe_scope': 'replace l1/l2/multistore/lock test dependencies before requests; read real local flight count under existing mutex',
             'no_original_Join_lookup_guard_collector_delivery_body_changed': True,
             'probe_lexical_branch_statements': 0,
             'limits': 'dependency wiring and spies deliberately change test environment/timing; not a proof of original888 binary equivalence; compile/typecheck/behavior NOT_RUN'}
    save('INSTRUMENTATION-PROOF.json', proof)
    save('FUNCTION-INDEX.json',{'functions':function_index,'product_functions':12,'ledger_only_functions':1,
                               'all_status':'AUTHORED_NOT_COMPILED_NOT_RUN'})
    save('OFFLINE-VALIDATION.json', {'status': 'PASS_PREPARATION_INVENTORY_FIXTURES_LEXICAL_ONLY',
                                     'baseline_files_unchanged': 888, 'additions': len(source['additions']), 'private_files': len(source['all_private_files']),
                                     'actual_authored_functions': names, 'authored_http_ids': 48, 'registered_logical_ids': 49,
                                     'ledger_only_logical_ids': ['L05-client'], 'not_implemented_cases': [], 'source_overlay_sha256': source['derived_tree_sha256'],
                                     'lexical_checks': lexical, 'ledger_selfcheck': check_observations.selfcheck(),
                                     'native_compile': 'NOT_RUN_NO_TICKET', 'Go_AST': 'NOT_AVAILABLE_NOT_PERFORMED',
                                     'Go_typecheck': 'NOT_RUN', 'HTTP_or_service_execution': 'NOT_RUN', 'product_test_pass': 'UNKNOWN',
                                     'full_contract_admission': 'NO_GO', 'private792_v3': 'NOT_ACCESSED'})
    if args.seal:
        files = {p.relative_to(ROOT).as_posix(): sha(p) for p in artifact_paths()}
        save('FILES-SHA256.json', {'excludes': ['FILES-SHA256.json', 'DELIVERY.json', 'runtime/**'], 'files': files})
        primary = ['HANDOFF.txt', 'SOURCE-SEAL.json', 'BINDINGS.json', 'IMPLEMENTATION-MAP.json', 'FUNCTION-INDEX.json', 'FIXTURE-CONFIG.json', 'NATIVE-COMMANDS.json',
                   'TICKET-REQUEST.json', 'OFFLINE-VALIDATION.json', 'INSTRUMENTATION-PROOF.json', 'NEXT-STEP-PROMPT.txt']
        save('DELIVERY.json', {'status': 'INDEPENDENT_TARGETED_TEST_PREPARATION_AUTHORED_UNCOMPILED', 'root': str(ROOT),
                               'files': len(files), 'baseline': 888, 'additive_overlay_files': len(source['additions']),
                               'registered_cases': 38, 'registered_logical_ids': 49, 'SSE_fixtures': 14,
                               'authored_http': 48, 'ledger_only_logical_ids': ['L05-client'], 'native_compile': 'NOT_RUN', 'product_runtime': 'NOT_RUN',
                               'source_overlay_sha256': source['derived_tree_sha256'], 'manifest_sha256': sha(ROOT / 'FILES-SHA256.json'),
                               'primary': {x: sha(ROOT / x) for x in primary}, 'ticket_proposal': 'COMPILE_ONLY_UNISSUED',
                               'full_contract': 'NO_GO; uncompiled/unexecuted plus documented observation/health/compatibility gaps'})
    print(json.dumps({'status': 'PASS_OFFLINE_PREPARATION_ONLY', 'source': 888, 'overlay': len(source['additions']), 'functions': 13, 'authored_http': 48, 'logical': 49, 'native': 'NOT_RUN'}))


if __name__ == '__main__':
    main()
