import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from server import Demo, SHOWCASE


class ShowcaseTests(unittest.TestCase):
    def test_calibration_is_distinct_and_disjoint_from_measurement(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            rows=[{'prompt':str(i),'kind':'new'} for i in range(600)]
            (folder/'trace.jsonl').write_text('\n'.join(map(json.dumps,rows[:20])),encoding='utf-8')
            (folder/'exact-generated.jsonl').write_text('\n'.join(map(json.dumps,rows+rows)),encoding='utf-8')
            output=Demo.__new__(Demo).calibration(folder)
            calibration=[json.loads(line) for line in output.read_text(encoding='utf-8').splitlines()]
            self.assertEqual(len(calibration),512)
            prompts={row['prompt'] for row in calibration}
            self.assertEqual(len(prompts),512)
            self.assertFalse(prompts&{row['prompt'] for row in rows[:20]})
            self.assertTrue(all(row['warmup'] for row in calibration))
            self.assertEqual([row['at_ms'] for row in calibration],list(range(0,5120,10)))

    def test_recommended_minute_load_starts_and_excess_duration_is_rejected(self):
        demo=Demo.__new__(Demo)
        demo.args=SimpleNamespace(test_mode=False)
        demo.lock=threading.RLock()
        demo.state={'ready':True,'busy':False}
        settings={key:SHOWCASE[key] for key in ['rps','seconds','workload']}
        with patch('server.threading.Thread') as worker:
            demo.launch(settings)
            worker.return_value.start.assert_called_once()
        self.assertEqual(settings['seconds'],60)
        with self.assertRaisesRegex(ValueError,'时长'):
            demo.launch({**settings,'seconds':61})


if __name__=='__main__':unittest.main()
