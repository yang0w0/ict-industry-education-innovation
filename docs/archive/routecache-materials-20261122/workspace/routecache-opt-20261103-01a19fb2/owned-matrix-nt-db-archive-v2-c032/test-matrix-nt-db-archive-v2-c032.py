"""Three source/configuration fixtures; no services, fixture trees, archive or ledger writes."""
from pathlib import Path
import unittest
import matrix_nt_db_archive_v2_c032 as w

class Namespace(unittest.TestCase):
 def test_new_work_path_and_same_exact_source(self):
  m=w.d.configured(w.BASE,32,85)
  self.assertEqual(m.work_path(w.BASE),w.BASE/w.PACKAGE/'c032')
  self.assertEqual(tuple(Path(p).as_posix() for p in m.ROOTS),('matrix-001/c032/nt/dependencies/qdrant-storage',))
  self.assertEqual(m.SCOPE,'exact_closed_matrix_c032_nt_DB_only')
  self.assertEqual(m.COUNTS,(85,))
  self.assertEqual(m.RESERVE,w.d.RESERVE)
  self.assertIn(w.V1,m.IMPLEMENTATIONS)
  self.assertEqual(m.IMPLEMENTATIONS[:3],(w.SCRIPT,w.TEST,w.d.CORE))
 def test_old_source_plan_and_rejection_unchanged(self):
  paths=[w.BASE/w.V1,w.BASE/'owned-matrix-nt-db-archive-v1/c032/plan.json',w.BASE/'owned-matrix-nt-db-archive-v1/c032/independent-review-rejected-001.json']
  before={str(p):w.d.sha(p) for p in paths}
  self.assertEqual(before[str(paths[0])],w.V1_SHA)
  self.assertEqual(before[str(paths[1])],'3af21223521f183fc2333457fb057e7d60f9d2d3d0cbb60ab05ee5a6b5ab22c8')
  w.d.configured(w.BASE,32,85)
  self.assertEqual(before,{str(p):w.d.sha(p) for p in paths})
 def test_tier32_only_and_original_gate_bindings(self):
  for c in (True,0,1,2,4,8,16,64):
   with self.assertRaises(ValueError):w.d.configured(w.BASE,c,1)
  m=w.d.configured(w.BASE,32,85)
  self.assertIs(m.closure.__globals__,w.d.__dict__)
  self.assertIs(m.protected_bindings.__globals__,w.d.__dict__)
  self.assertEqual(w.d.source_root(w.BASE,32),w.BASE/m.ROOTS[0])
  self.assertEqual(w.d.sha(w.BASE/w.d.CORE),w.d.CORE_SHA)

if __name__=='__main__':unittest.main(verbosity=2)
