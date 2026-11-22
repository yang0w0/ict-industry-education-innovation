from pathlib import Path
import copy
import importlib.util
import unittest

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('exact51_storage',HERE/'storage-dedup.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)


class Exact51Tests(unittest.TestCase):
    def test_literal_sources_count_and_full_projection(self):
        rows=m.literal_rows();self.assertEqual(len(rows),51)
        self.assertEqual(sum(r['bytes'] for r in rows),154304363)
        self.assertEqual(len({r['source'] for r in rows}),51)
        self.assertFalse(any('gateway-dg22.exe' in r['source'] for r in rows))

    def test_source_must_be_single_distinct_same_volume(self):
        good={'source_stat_before':{'links':1,'device':7,'inode':1},'canonical_stat':{'links':3,'device':7,'inode':2}}
        m.validate_row(good)
        for key,value in (('links',2),('device',8),('inode',2)):
            bad=copy.deepcopy(good);bad['source_stat_before'][key]=value
            with self.assertRaises(RuntimeError):m.validate_row(bad)

    def test_root_escape_absolute_and_old_tool_scope_rejected(self):
        with self.assertRaises(ValueError):m.owned('../escape')
        with self.assertRaises(ValueError):m.owned(str(m.BASE/'load-ledger.jsonl'))
        self.assertTrue(m.owned('dg30n/data/labels.jsonl').is_relative_to(m.BASE))
        with self.assertRaises(RuntimeError):m.exact_plan({'scope':'old_exact4','archives':[],'hardlinks':[]})

    def test_apply_requires_explicit_execute_before_any_mutation(self):
        with self.assertRaises(RuntimeError):m.apply(False)


if __name__=='__main__':unittest.main(verbosity=2)
