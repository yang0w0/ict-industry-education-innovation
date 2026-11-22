"""Exporter data contracts only, no assertion of Go product behavior."""
import unittest,json
from pathlib import Path
from export_trace import convert,summarize,SCOPES,COMMON_STEPS,BRANCH_STEPS

def event(stage,**fields):
    return dict(stage=stage,diagnostic_version=2,**fields)

def prefix(branch):
    return [event(s,**({'path':branch} if s=='lookup_branch' else {})) for s in COMMON_STEPS]

class ExportContract(unittest.TestCase):
    def test_missing_or_old_trace_remains_unknown(self):
        for trace in ([],[{'stage':'entry'}]):
            row=convert('r','fact',trace)
            self.assertEqual(row['steps'],{})
            self.assertIn('UNKNOWN',row['trace_status'])

    def test_scope_snapshot_is_not_a_match_or_guard_pass(self):
        row=convert('r','fact',[{'stage':'query_scopes','diagnostic_version':2,
            'query_scope_values':{k:'a'*64 for k in SCOPES}}])
        self.assertTrue(row['actual_query_scopes_observed'])
        self.assertEqual(row['steps']['query_scopes']['outcome'],'UNKNOWN')
        self.assertEqual(row['whole_live_scope_eligible_set'],'UNKNOWN')

    def test_repeated_facts_do_not_inflate_fact_denominators(self):
        a=convert('one','same',[{'stage':'normal_admission','diagnostic_version':2,'accepted':False}])
        b=convert('two','same',[{'stage':'normal_admission','diagnostic_version':2,'accepted':True}])
        result=summarize([a,b])['normal_admission']
        self.assertEqual((result['requests'],result['distinct_facts']),(2,1))
        self.assertEqual((result['facts_with_pass'],result['facts_with_reject']),(1,1))

    def test_export_never_copies_undeclared_plaintext_from_trace(self):
        row=convert('r','fact',[{'stage':'entry','diagnostic_version':2,'model':'private-model-name','answer':126}])
        import json
        self.assertNotIn('private-model-name',json.dumps(row))
        self.assertIsInstance(row['steps']['entry']['events'][0]['answer'],str)

    def test_normal_path_uses_actual_scoring_and_excludes_reuse(self):
        trace=prefix('normal')+[event(s) for s in BRANCH_STEPS['normal']]
        row=convert('normal','fact',trace+[event('final',outcome='HIT'),event('lookup_return',hit=True)])
        self.assertEqual(row['actual_branch'],'normal')
        self.assertIsNone(row['earliest_unobserved_step_in_declared_order'])
        self.assertEqual(row['step_coverage']['reuse_admission']['outcome'],'NOT_APPLICABLE')
        self.assertNotIn('score',row['declared_order'])
        self.assertEqual(row['steps']['scoring']['outcome'],'UNKNOWN')

    def test_reuse_gate_early_reject_is_not_normal_admission_gap(self):
        trace=prefix('reuse_enforce')+[event('reuse_gate',outcome='REJECT',subgate='known_task_relation'),
            event('final',outcome='MISS',reason='reuse_unproved'),event('lookup_return',hit=False,reason='reuse_unproved')]
        row=convert('early','fact',trace)
        self.assertIsNone(row['earliest_unobserved_step_in_declared_order'])
        self.assertEqual(row['legal_early_stop']['last_reachable_step'],'reuse_gate')
        self.assertEqual(row['step_coverage']['normal_admission']['applicability'],'NOT_APPLICABLE_OTHER_BRANCH')
        self.assertEqual(row['step_coverage']['reuse_admission']['applicability'],'NOT_APPLICABLE_EARLY_STOP')
        self.assertEqual(summarize([row])['normal_admission']['not_applicable'],1)

    def test_absent_branch_never_inferred_from_stage_names_or_terminal(self):
        trace=prefix('reuse_enforce')[:-1]+[event('reuse_gate',outcome='REJECT',subgate='known_task_relation'),
            event('final',outcome='MISS',reason='reuse_unproved')]
        row=convert('no-branch','fact',trace)
        self.assertEqual(row['actual_branch'],'UNKNOWN')
        self.assertEqual(row['earliest_unobserved_step_in_declared_order'],'lookup_branch')
        self.assertEqual(row['step_coverage']['normal_admission']['applicability'],'UNKNOWN_BRANCH')
        self.assertIsNone(row['legal_early_stop'])

    def test_coarse_final_reason_cannot_prove_reuse_gate_or_downstream(self):
        row=convert('coarse','fact',prefix('reuse_enforce')+[event('final',outcome='MISS',reason='reuse_unproved')])
        self.assertEqual(row['earliest_unobserved_step_in_declared_order'],'reuse_gate')
        self.assertIsNone(row['legal_early_stop'])
        self.assertEqual(row['step_coverage']['reuse_admission']['outcome'],'UNKNOWN')

    def test_normal_admission_reject_and_reached_missing_prefix(self):
        row=convert('reject','fact',prefix('normal')+[event('normal_admission',accepted=False),event('final',outcome='MISS')])
        self.assertIsNone(row['earliest_unobserved_step_in_declared_order'])
        self.assertEqual(row['step_coverage']['embedding']['outcome'],'NOT_APPLICABLE')
        row=convert('gap','fact',prefix('normal')+[event('normal_admission',accepted=True),event('qdrant',returned_count=1)])
        self.assertEqual(row['earliest_unobserved_step_in_declared_order'],'embedding')
        self.assertEqual(row['step_coverage']['embedding']['applicability'],'UNKNOWN_UNOBSERVED_REACHED_PREFIX')
        self.assertEqual(row['step_coverage']['embedding']['outcome'],'UNKNOWN')

    def test_late_candidate_reject_does_not_stop_the_whole_request(self):
        trace=prefix('reuse_enforce')+[event('reuse_gate',outcome='PASS'),
            event('reuse_admission',accepted=True),event('reuse_embedding'),event('reuse_search'),
            event('reuse_candidate_filter',outcome='REJECT',subgate='expired'),
            event('reuse_local_eligible_set'),event('reuse_candidate_validation'),event('reuse_rerank')]
        row=convert('candidate','fact',trace)
        self.assertIsNone(row['legal_early_stop'])
        self.assertEqual(row['earliest_unobserved_step_in_declared_order'],'reuse_scoring')

    def test_candidate_A_reject_B_pass_request_HIT(self):
        path=BRANCH_STEPS['reuse_enforce'];cut=path.index('reuse_local_eligible_set')
        trace=prefix('reuse_enforce')+[event(s) for s in path[:cut]]+[
            event('reuse_candidate_filter',outcome='REJECT',subgate='expired',point_id_sha256='a'*64),
            event('reuse_candidate_filter',outcome='PASS',point_id_sha256='b'*64)]+[event(s) for s in path[cut:]]+[
            event('final',outcome='HIT',reason='reuse_verified'),
            event('lookup_return',hit=True,reason='reuse_verified')]
        row=convert('A-reject-B-hit','fact',trace)
        self.assertEqual(row['request_lookup_outcome'],'HIT')
        self.assertEqual(row['first_observed_reject'],'reuse_candidate_filter')
        self.assertEqual(row['first_observed_reject_scope'],'CANDIDATE')
        self.assertEqual(row['steps']['reuse_candidate_filter']['outcome'],'REJECT')
        self.assertEqual(row['steps']['reuse_candidate_filter']['events'][0]['point_id_sha256'],'a'*64)
        self.assertEqual(row['steps']['reuse_candidate_filter']['events'][1]['point_id_sha256'],'b'*64)
        self.assertIsNone(row['legal_early_stop'])
        self.assertIsNone(row['earliest_unobserved_step_in_declared_order'])
        self.assertEqual(summarize([row])['reuse_candidate_filter']['reject'],1)

    def test_conflicting_terminal_outcomes_remain_unknown(self):
        row=convert('conflict','fact',prefix('normal')+[
            event('final',outcome='MISS'),event('lookup_return',hit=True)])
        self.assertEqual(row['request_lookup_outcome'],'UNKNOWN')

    def test_conflicting_branch_or_early_stop_stays_unknown(self):
        row=convert('branch','fact',prefix('normal')+[event('lookup_branch',path='reuse_enforce')])
        self.assertEqual(row['actual_branch'],'UNKNOWN')
        self.assertIn('UNKNOWN_OR_CONFLICTING_BRANCH',row['coverage_issues'])
        row=convert('stop','fact',prefix('reuse_enforce')+[
            event('reuse_gate',outcome='REJECT',subgate='known_task_relation'),event('reuse_admission',accepted=True)])
        self.assertIsNone(row['legal_early_stop'])
        self.assertIn('CONTRADICTORY_EARLY_STOP_EVENTS',row['coverage_issues'])

    def test_auxiliary_trace_cannot_erase_explicit_main_branch(self):
        row=convert('aux','fact',prefix('normal')+[
            event('normal_admission',accepted=False),event('final',outcome='MISS'),
            event('reuse_gate',outcome='REJECT',subgate='known_task_relation')])
        self.assertEqual(row['actual_branch'],'normal')
        self.assertIsNone(row['earliest_unobserved_step_in_declared_order'])
        self.assertEqual(row['step_coverage']['reuse_gate']['applicability'],'OBSERVED_OUTSIDE_DECLARED_MAIN_BRANCH')

    def test_malformed_trace_records_remain_unknown_without_crashing(self):
        for trace in (None,{},[None],[event('lookup_branch',path={})],[event('reuse_gate',subgate=[])],
                      [event('normal_admission',accepted='false')],[event('qdrant',returned_count=False)],
                      [dict(diagnostic_version=2)],[event('private body')]):
            with self.subTest(trace=trace):
                row=convert('malformed','fact',trace)
                self.assertEqual(row['steps'],{})
                self.assertEqual(row['actual_branch'],'UNKNOWN')
                self.assertIn('UNKNOWN',row['trace_status'])

    def test_frozen_public_synthetic_export_fixture_outputs(self):
        path=Path(__file__).resolve().parent/'fixtures/exporter/controls.json'
        for case in json.loads(path.read_text(encoding='utf-8-sig'))['cases']:
            with self.subTest(case=case['name']):
                result=convert(case['name'],'f'*64,case['stages'])
                for field,want in case['expected'].items():self.assertEqual(result[field],want)

if __name__=='__main__':unittest.main()
