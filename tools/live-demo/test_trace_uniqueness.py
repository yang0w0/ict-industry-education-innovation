import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from server import Demo


class TraceUniquenessTests(unittest.TestCase):
    def demo(self,root,rewrites,new_count=4):
        demo=Demo.__new__(Demo)
        demo.root=root
        demo.args=SimpleNamespace(warm_count=32)
        demo.binaries={'loadgen':'loadgen'}

        def generate(command,*unused):
            mode=command[command.index('-repeat-mode')+1]
            path=Path(command[command.index('-trace-out')+1])
            dataset_size=int(command[command.index('-dataset-size')+1])
            repeats=([{'prompt':f'anchor-{i}','kind':'repeat','rewrite_kind':'anchor'} for i in range(dataset_size)]
                if mode=='exact' else rewrites)
            rows=repeats+[{'prompt':f'new-{i}','kind':'new'} for i in range(new_count)]
            path.write_text(''.join(json.dumps(row)+'\n' for row in rows),encoding='utf-8')
        demo.run_checked=Mock(side_effect=generate)
        return demo

    def test_duplicate_rewrites_are_replaced_with_distinct_generated_text(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            rewrites=[{'prompt':text,'kind':'repeat','rewrite_kind':'paraphrase','source':source}
                for text,source in [('same-meaning-a','first'),('same-meaning-a','duplicate'),('same-meaning-b','second')]]
            result=self.demo(root,rewrites).traces(root,{'rps':4,'seconds':1,'workload':'semantic'})
            rows=[json.loads(line) for line in (root/'trace.jsonl').read_text(encoding='utf-8').splitlines()]
            self.assertEqual(result['semantic'],2)
            self.assertEqual(result['new'],2)
            repeats=[row for row in rows if row['kind']=='repeat']
            self.assertEqual([row['prompt'] for row in repeats],['same-meaning-a','same-meaning-b'])
            self.assertEqual(repeats[0]['source'],'first')
            self.assertEqual([row['prompt'] for row in rows if row['kind']=='new'],['new-0','new-1'])

    def test_insufficient_distinct_rewrites_fail_before_freezing(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            rewrites=[{'prompt':'same','kind':'repeat','rewrite_kind':'paraphrase'}]*2
            with self.assertRaisesRegex(RuntimeError,'不同语义改写数量不足：1/2'):
                self.demo(root,rewrites).traces(root,{'rps':4,'seconds':1,'workload':'semantic'})
            self.assertFalse((root/'trace.jsonl').exists())

    def test_minute_keeps_120000_unique_rewrites_and_covers_128_anchors(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            rewrites=[{'prompt':f'topic-{i%128} rewrite-{i//128}','kind':'repeat','rewrite_kind':'paraphrase'} for i in range(120000)]
            demo=self.demo(root,rewrites,new_count=120000)
            demo.args.warm_count=1600
            counts=demo.traces(root,{'rps':4000,'seconds':60,'workload':'semantic'})
            self.assertEqual(counts,{'exact':0,'semantic':120000,'new':120000})
            prompts=set();total=0;last=None
            with (root/'trace.jsonl').open(encoding='utf-8') as source:
                for row in map(json.loads,source):
                    total+=1;last=row
                    if row['kind']=='repeat':prompts.add(row['prompt'])
            self.assertEqual(total,240000)
            self.assertEqual(len(prompts),120000)
            self.assertEqual(last['at_ms'],60000)
            with (root/'warm.jsonl').open(encoding='utf-8') as source:
                self.assertEqual(len({row['prompt'] for row in map(json.loads,source)}),128)

    def test_long_trace_requires_enough_distinct_warm_anchors(self):
        with tempfile.TemporaryDirectory() as folder:
            demo=self.demo(Path(folder),[])
            with self.assertRaisesRegex(RuntimeError,'128'):
                demo.traces(Path(folder),{'rps':4000,'seconds':60,'workload':'semantic'})
            demo.run_checked.assert_not_called()


if __name__=='__main__':unittest.main()
