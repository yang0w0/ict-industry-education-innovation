"""Full-entry stand-ins for execute(): legal derivation, denial, timeout, duplicate."""
import ctypes
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import probe_chain_live as live
import probe_parent as parent
import test_helper_chain as fx

LAUNCHER_PID = fx.LAUNCHER_PID
LAUNCHER_CREATION = fx.LAUNCHER_CREATION
HELPER_PID = fx.HELPER_PID
HELPER_CREATION = fx.HELPER_CREATION


class FakeFinance:
    def __init__(self, clock=None):
        self.clock = clock
        self.prepare_calls = 0
        self.complete_calls = 0

    def validate_approval(self, *args, **kwargs):
        return None

    def prepare_once(self, *args, **kwargs):
        self.prepare_calls += 1
        origin = self.clock.wall() if self.clock else time.time_ns()
        return dict(charge_origin_unix_ns=origin,
                    payment_ref=dict(path='FAKE-PAYMENT', sha256='0' * 64))

    def complete_once(self, *args, **kwargs):
        self.complete_calls += 1
        return dict(status='FAKE_FINANCE_CLOSED')


class FakeMutex:
    def __init__(self, trace):
        self.trace = trace

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FakeAdmin:
    def __init__(self, image=fx.TRUSTED):
        self.handle = LAUNCHER_PID
        self.image_path = image
        self.calls = []

    def identity(self):
        return dict(pid=LAUNCHER_PID, creation_filetime_100ns=LAUNCHER_CREATION)

    def image(self):
        return {'image_path': self.image_path}

    def wait_until(self, deadline):
        self.calls.append('wait')
        return 0

    def poll(self):
        return 0

    def close(self):
        self.calls.append('close')


class MutableClock:
    def __init__(self, start):
        self.now = start

    def wall(self):
        return self.now

    def mono(self):
        return self.now

    def sleep(self, seconds):
        self.now += 10 ** 9


class LiveEntryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='routecache-entry-',
                                                ignore_cleanup_errors=True)
        self.addCleanup(self.temp.cleanup)
        self.run_root = Path(self.temp.name) / 'run'
        self.block = patch.object(ctypes, 'WinDLL', side_effect=AssertionError('Native call forbidden'))
        self.block.start()
        self.addCleanup(self.block.stop)

    def identity(self, trace=None, prefix='parent'):
        return dict(pid=os.getpid(), creation_filetime_100ns=123456789,
                    sid='S-1-5-21-test', session_id=3, elevated=False)

    def plan_loader(self, plan_ref):
        return dict(nonce=parent.NONCE, output_root=str(self.run_root),
                    budget=parent.BUDGET,
                    trusted_python=dict(path=str(parent.TRUSTED_PYTHON), sha256=parent.PYTHON_SHA))

    def observer(self, api):
        def observe(**kwargs):
            kwargs['api'] = api
            return live.observe_helper_once(**kwargs)
        return observe

    def execute(self, *, observer, finance=None, admin=None, clock=None, sleep=None):
        admin = admin or FakeAdmin()
        finance = finance or FakeFinance(clock=clock)
        options = dict(run_root=self.run_root, launcher=lambda *args: admin,
                       helper_observer=observer, allowed_images=fx.ALLOWED,
                       plan_loader=self.plan_loader, identity_provider=self.identity,
                       mutex=FakeMutex, finance=finance)
        if clock is not None:
            options.update(wall=clock.wall, mono=clock.mono)
        if sleep is not None:
            options['sleep'] = sleep
        return parent.execute(dict(path='FAKE-PLAN', sha256='0' * 64),
                              dict(path='FAKE-APPROVAL', sha256='0' * 64),
                              '0' * 64, **options), finance, admin

    def write_receipt_later(self, delay=.05):
        def writer():
            while not self.run_root.exists():
                time.sleep(.005)
            time.sleep(delay)
            fx.receipt(self.run_root)
        thread = threading.Thread(target=writer)
        thread.start()
        self.addCleanup(thread.join)

    def test_legal_pair_keeps_three_facts_separate(self):
        api = fx.pair_api()
        self.write_receipt_later()
        result, finance, admin = self.execute(observer=self.observer(api))
        terminal = json.loads((self.run_root / 'parent-terminal.json').read_text(encoding='utf8'))
        chain = terminal['helper_chain_observation']
        self.assertEqual(result['status'], 'FAIL')
        self.assertEqual(terminal['status'], 'FAIL')
        self.assertEqual(terminal['helper_receipt_validation']['status'], 'FAIL')
        self.assertEqual(chain['status'], 'CHAIN_VERIFIED')
        self.assertTrue(chain['chain_verified'])
        self.assertEqual(chain['helper_exit']['exit_code'], 0)
        self.assertTrue(chain['helper_exit']['attested'])
        self.assertTrue((self.run_root / 'helper-release.json').exists())
        self.assertEqual(api.snapshots, 1)
        self.assertEqual(finance.prepare_calls, 1)
        self.assertEqual(finance.complete_calls, 1)
        self.assertEqual(admin.calls, ['wait', 'close'])

    def test_access_denied_is_chain_red_and_exit_unknown(self):
        api = fx.pair_api()
        api.open = lambda pid: (0, 5)
        self.write_receipt_later()
        result, finance, admin = self.execute(observer=self.observer(api))
        terminal = json.loads((self.run_root / 'parent-terminal.json').read_text(encoding='utf8'))
        chain = terminal['helper_chain_observation']
        self.assertEqual(result['status'], 'FAIL')
        self.assertEqual(terminal['status'], 'FAIL')
        self.assertEqual(chain['status'], 'CHILD_OPEN_DENIED')
        self.assertFalse(chain['chain_verified'])
        self.assertFalse(chain['helper_exit']['attested'])
        self.assertFalse((self.run_root / 'helper-release.json').exists())
        self.assertEqual(chain['candidates'][0]['winerror'], 5)

    def test_timeout_is_chain_timeout_and_no_release(self):
        clock = MutableClock(time.time_ns())
        api = fx.pair_api()
        result, finance, admin = self.execute(observer=self.observer(api), clock=clock,
                                              sleep=clock.sleep)
        terminal = json.loads((self.run_root / 'parent-terminal.json').read_text(encoding='utf8'))
        chain = terminal['helper_chain_observation']
        self.assertEqual(chain['status'], 'TIMEOUT')
        self.assertFalse(chain['chain_verified'])
        self.assertFalse(chain['helper_exit']['attested'])
        self.assertFalse((self.run_root / 'helper-release.json').exists())
        self.assertIn(terminal['status'], ('TIMEOUT', 'FAIL'))
        self.assertEqual(finance.prepare_calls, 1)
        self.assertEqual(finance.complete_calls, 1)

    def test_duplicate_activation_is_rejected_before_second_prepare(self):
        api = fx.pair_api()
        self.write_receipt_later()
        first, finance, admin = self.execute(observer=self.observer(api))
        second_admin = FakeAdmin()

        def second_observer(**kwargs):
            raise AssertionError('second activation reached the observer')

        with self.assertRaisesRegex(RuntimeError, 'already invoked'):
            self.execute(observer=second_observer, finance=finance, admin=second_admin)
        self.assertEqual(finance.prepare_calls, 1)
        self.assertEqual(admin.calls, ['wait', 'close'])
        self.assertEqual(second_admin.calls, [])
        self.assertTrue((self.run_root / 'invocation.json').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
