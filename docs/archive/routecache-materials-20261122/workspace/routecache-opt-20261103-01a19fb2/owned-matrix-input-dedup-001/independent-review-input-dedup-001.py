"""Read-only real-scope review; mutations only in narrow BASE test fixtures."""
import hashlib
import io
import json
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import matrix_input_dedup_001 as target
import test_matrix_input_dedup_001 as fixtures

WORK=Path(__file__).resolve().parent
EXPECTED_SCRIPT='951b3805b8ea3ae7746f2d6822575ae0189d3b6769e3de760a2d53ff9a4daadb'
EXPECTED_PLAN='aa57a09410e633a994dc5a5f3f6d9b7c9e0d7e251c2b7145cbb75b584105f89a'
EXPECTED_MAP='27b207733cd2962227bd498a4d341b61a11a16afaf791e59db732592035c56b8'


class IndependentNegative(fixtures.ExactInputs):
    def test_unknown_scope_mapping_rejected_before_mutation(self):
        plan=self.prepare();self.review();plan['hardlinks'].append(dict(plan['hardlinks'][0]))
        with self.assertRaisesRegex(RuntimeError,'exact22'):target.exact_plan(self.base,plan)
        self.originals()
    def test_changed_restore_map_rejected_before_source_delete(self):
        self.prepare();self.review();path=target.work_path(self.base)/'restore-map.json'
        value=target.read(path);value['hardlinks'][0]['source']='foreign'
        fixtures.dump(path,value)
        with self.assertRaisesRegex(RuntimeError,'mapping differs'):target.apply(self.base,guard=self.guard)
        self.originals()
    def test_changed_canonical_rejected_before_source_delete(self):
        plan=self.prepare();self.review();canonical=Path(plan['hardlinks'][0]['canonical'])
        canonical.write_bytes(b'foreign-canonical')
        with self.assertRaisesRegex(RuntimeError,'Protected provenance changed'):target.apply(self.base,guard=self.guard)
        for row in plan['hardlinks']:self.assertEqual(Path(row['source']).read_bytes(),self.bodies[str(Path(row['source']).relative_to(self.base))])


def main():
    assert target.sha(WORK/'matrix_input_dedup_001.py')==EXPECTED_SCRIPT
    assert target.sha(WORK/'plan.json')==EXPECTED_PLAN
    assert target.sha(WORK/'restore-map.json')==EXPECTED_MAP
    plan=target.read(WORK/'plan.json');target.exact_plan(target.BASE,plan);target.verify_immutable(plan)
    mapping=target.read(WORK/'restore-map.json');assert mapping['hardlinks']==plan['hardlinks'] and mapping['archives']==[]
    originals={}
    for row in plan['hardlinks']:
        for key in ('source','canonical'):
            path=Path(row[key]);target.reject_reparse(path)
            if str(path) in originals:continue
            before=target.stat_identity(path);digest=target.sha(path);after=target.stat_identity(path)
            assert before==after and before['links']==1
            assert digest==row['source_sha256'] and before['bytes']==row['source_bytes']
            originals[str(path)]={'stat':before,'sha256':digest}
    assert len(originals)==28 and len(plan['hardlinks'])==22 and sum(x['allocated_bytes'] for x in plan['hardlinks'])==309440512
    closures=target.closed_proof(target.BASE);witness=target.process_witness(list(originals))
    stream=io.StringIO();suite=unittest.defaultTestLoader.loadTestsFromTestCase(fixtures.ExactInputs)
    for name in ('test_unknown_scope_mapping_rejected_before_mutation','test_changed_restore_map_rejected_before_source_delete','test_changed_canonical_rejected_before_source_delete'):
        suite.addTest(IndependentNegative(name))
    result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
    log=WORK/'independent-review.fixtures.log'
    with log.open('x',encoding='utf-8') as f:f.write(stream.getvalue())
    target.verify_immutable(plan)
    for path,before in originals.items():assert target.stat_identity(path)==before['stat']
    assert target.sha(WORK/'plan.json')==EXPECTED_PLAN and target.sha(WORK/'matrix_input_dedup_001.py')==EXPECTED_SCRIPT
    receipt={'schema':'matrix_exact22_input_dedup_independent_review_v1','accepted':result.wasSuccessful() and result.testsRun==10 and not result.skipped,
        'scope':target.SCOPE,'plan_sha256':EXPECTED_PLAN,'script_sha256':EXPECTED_SCRIPT,'restore_map_sha256':EXPECTED_MAP,
        'review_script_sha256':target.sha(Path(__file__)),'test_count':result.testsRun,'owner_tests_reexecuted':7,'independent_negative_tests':3,
        'fixture_log_sha256':target.sha(log),'originals_fullSHA_length_stat_verified':originals,'literal_aliases':22,'canonical_paths':6,
        'closed_producer_groups':len(closures),'closures':closures,'process_witness':witness,'projected_allocated_saving_bytes':309440512,
        'actual_apply_performed':False,'ledger_and_protected_unchanged':True,'scope_limit':'Only exact immutable aliases; no native/source/log/export replacement. Hardlinks share bytes: they remain immutable; restore guarantees path+bytes, not independent allocation/FileId/mtime.',
        'resource_limit':'This receipt is not freshresource admission; root must use original global dispatch guard and unchanged forecast/thresholds before apply.'}
    with (WORK/'independent-review.json').open('x',encoding='utf-8') as f:json.dump(receipt,f,ensure_ascii=False,indent=2);f.write('\n')
    print(json.dumps({'accepted':receipt['accepted'],'tests':result.testsRun,'receipt_sha256':target.sha(WORK/'independent-review.json')}))
    return 0 if receipt['accepted'] else 1


if __name__=='__main__':raise SystemExit(main())
