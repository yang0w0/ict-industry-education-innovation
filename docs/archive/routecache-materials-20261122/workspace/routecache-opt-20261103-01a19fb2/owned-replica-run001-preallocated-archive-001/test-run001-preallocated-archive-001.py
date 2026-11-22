"""One read-only actual closure/scope check; prior core Windows primitives reused."""
import unittest
from pathlib import Path
import run001_preallocated_archive_001 as a
class ClosedScope(unittest.TestCase):
    def test_exact_two_preallocated_subtrees_under_closed_original_storage(self):
        proof=a.closure(a.BASE);self.assertEqual(len(proof[0]['closed_witnessed_original_identities']),8)
        self.assertEqual(proof[0]['checkpoint_state_preserved'],'incomplete0/2')
        self.assertIsNone(proof[0]['native_unobserved_descendant_creation_times']);self.assertIsNone(proof[0]['native_credit_terminal_counts'])
        self.assertEqual(a._M.COUNTS,(3,5));self.assertEqual(a._M.RESERVE,456*1024**2)
        for root,count in zip(a.ROOTS,a.COUNTS):
            self.assertTrue((a.BASE/root).is_relative_to(a.BASE/a.STORAGE))
            self.assertEqual(len(a._M.old.tree(a.BASE/root)['files']),count)
        self.assertEqual(a._M.SCOPE,a.SCOPE);self.assertEqual(a._M.IMPLEMENTATIONS[:3],(a.SCRIPT,a.TEST,a.CORE))
if __name__=='__main__':unittest.main(verbosity=2)
