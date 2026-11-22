"""Three narrow read-only actual-scope fixtures. No services, tree deletion or inventory."""
import copy
from pathlib import Path
import unittest
import replica_diagnostic_db_archive_001 as a


class ExactTwoScope(unittest.TestCase):
    def test_pinned_core_exact_roots_population_and_original_limits(self):
        self.assertEqual(a._M.sha(a.BASE/a.CORE),a.CORE_SHA)
        self.assertEqual(a._M.ROOTS,a.ROOTS);self.assertEqual(a._M.COUNTS,(101,98))
        self.assertEqual(a._M.work_path(a.BASE),a.BASE/a.PACKAGE)
        self.assertEqual(a._M.SCOPE,a.SCOPE)
        self.assertEqual(a._M.RESERVE,456*1024**2)
        self.assertEqual(a._M.LIMITS['aggregate_early_bytes'],24*1024**3)
        self.assertEqual(a._M.IMPLEMENTATIONS[:3],(a.SCRIPT,a.TEST,a.CORE))

    def test_actual_closed_producers_and_valid_invalid_acceptance_remain_distinct(self):
        rows=a.closure(a.BASE)
        self.assertEqual([row['expected_members'] for row in rows],[101,98])
        self.assertEqual([row['checkpoint_state_preserved'] for row in rows],['complete2/2','incomplete1/2'])
        self.assertIsNone(rows[1]['original_terminal_credit_cancellation'])
        self.assertTrue(all(len(row['closed_producers'])==5 and row['native_client_closure']['passed'] is True for row in rows))
        self.assertTrue(all(row['archive_does_not_promote_acceptance'] for row in rows))

    def test_plan_path_shape_rejects_foreign_or_third_root_without_mutation(self):
        work=a._M.work_path(a.BASE);rows=[];directories=set()
        for i,relative in enumerate(a.ROOTS):
            root=a.BASE/relative;tree=a._M.old.tree(root)
            self.assertEqual(len(tree['files']),a.COUNTS[i]);directories.update(tree['directories'])
            for name in tree['files']:
                rows.append({'source':name,'root_index':i,'member':Path(name).relative_to(root).as_posix(),
                    'archive':str(work/'archives'/f'{len(rows):03d}.gz'),'source_bytes':0})
        plan={'scope':a.SCOPE,'source_roots':[str(a.BASE/r) for r in a.ROOTS],'archives':rows,
            'directories':sorted(directories),'prefix':str(work/'ledger-prefix.jsonl'),
            'implementation_sha256':{name:a._M.sha(a.BASE/name) for name in a._M.IMPLEMENTATIONS}}
        a._M.exact_plan(a.BASE,plan)
        for edit in (lambda p:p['archives'][0].update(root_index=2),lambda p:p['archives'][0].update(root_index=True),
                     lambda p:p['archives'][0].update(member='../../protected'),
                     lambda p:p['archives'][0].update(archive=str(a.BASE/'unowned.gz'))):
            invalid=copy.deepcopy(plan);edit(invalid)
            with self.assertRaises((RuntimeError,ValueError,TypeError,KeyError)):a._M.exact_plan(a.BASE,invalid)


if __name__=='__main__':unittest.main(verbosity=2)
