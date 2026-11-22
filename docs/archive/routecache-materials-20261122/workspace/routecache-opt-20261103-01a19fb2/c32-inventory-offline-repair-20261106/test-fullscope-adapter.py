"""Three private receipt guards. Never run a full scan or prepare real acceptance."""
from pathlib import Path
import importlib.util,json,tempfile,unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
OBSERVATIONS=[]
spec=importlib.util.spec_from_file_location('_offline_repair_fullscope_guards',HERE/'fullscope_harness.py')
h=importlib.util.module_from_spec(spec);spec.loader.exec_module(h)


class FullscopeAdapterTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='fullscope-guard-',dir=HERE)
        self.root=Path(self.tmp.name).resolve()
        self.patch=patch.multiple(h,HERE=self.root,AUTH=self.root/'AUTHORIZATION.json',
            FINAL_FREEZE=self.root/'FINAL-SOURCE-FREEZE.json',ROOTS_RECEIPT=self.root/'roots.json',
            PLAN=self.root/'plan.json',READY=self.root/'ready.json',OUT=self.root/'out',FIXTURE=self.root/'fixture')
        self.patch.start();self.addCleanup(self.patch.stop)
        self.contract=patch.object(h,'verify_contract',return_value={});self.contract.start();self.addCleanup(self.contract.stop)
        self.dependency=self.root/'source.py';self.dependency.write_text('# immutable private adapter fixture\n',encoding='utf8')
        self.sources=patch.object(h,'sources',side_effect=lambda:[self.dependency,h.AUTH,h.FINAL_FREEZE])
        self.sources.start();self.addCleanup(self.sources.stop)
        self.dev=self.root/'development-result.json'
        self.write(self.dev,dict(passed=True,development_round=1))
        self.write(h.AUTH,dict(schema='offline_repair_two_development_rounds_authorization_v1',
            allowed_development_rounds=2,formal_fullscope_attempts=1,formal_failure_stop_no_retry=True,
            forbidden=['archive','Qdrant','gateway','AIPerf','ABBA']))
        self.roots=json.loads((HERE.parent/'c32-observation-contract2-20261106/fullscope-plan.json').read_text(encoding='utf8'))['roots']
        self.write(h.ROOTS_RECEIPT,dict(original_roots=self.roots))
        self.freeze()

    def tearDown(self):
        resolved=self.root.resolve(strict=True)
        if resolved==HERE.resolve() or not resolved.is_relative_to(HERE.resolve()):
            raise RuntimeError('Adapter fixture cleanup outside its explicit boundary')
        failed=any(getattr(test,'test_case',test) is self for test,_ in self._outcome.result.failures+self._outcome.result.errors)
        if failed:self.tmp._finalizer.detach()
        else:self.tmp.cleanup()
        OBSERVATIONS.append(dict(test=self.id(),retained_fixture=str(self.root) if failed else None,
            fullscope_scans=0,services_started=0))

    @staticmethod
    def write(path,value):
        Path(path).write_text(json.dumps(value,ensure_ascii=False),encoding='utf8')

    def freeze(self,**changes):
        value=dict(stage='FINAL_SOURCE_FROZEN_AFTER_DEVELOPMENT_PASS',contract_freeze_sha256=h.CONTRACT_SHA,
            authorization=h.identity(h.AUTH),development_result=h.identity(self.dev),
            artifacts=[h.identity(self.dependency),h.identity(h.AUTH)])
        value.update(changes);self.write(h.FINAL_FREEZE,value)

    def plan_and_ready(self,**changes):
        plan=dict(schema='offline_repair_final_one_fullscope_stage_v1',roots=self.roots,
            collector_attempts=3,collector_shared_seconds=45,history_cap_bytes=8388608,
            final_source_freeze=h.identity(h.FINAL_FREEZE),dependencies=[h.identity(p) for p in h.sources()])
        plan.update(changes);self.write(h.PLAN,plan)
        self.write(h.READY,dict(passed=True,stage='OFFLINE_UNIT_PASSED',contract_freeze_sha256=h.CONTRACT_SHA,
            plan_sha256=h.identity(h.PLAN)['sha256'],final_source_freeze=h.identity(h.FINAL_FREEZE),
            unit_result=h.identity(self.dev),artifacts=[h.identity(p) for p in [*h.sources(),h.PLAN]]))
        return h.identity(h.READY)['sha256']

    def test_final_freeze_requires_an_actually_passed_development_round(self):
        self.assertEqual(h.verify_final_freeze()['development_result'],h.identity(self.dev))
        self.write(self.dev,dict(passed=False,development_round=1));self.freeze()
        with self.assertRaisesRegex(h.StageFailure,'must pass'):h.verify_final_freeze()
        self.write(self.dev,dict(passed=True,development_round=3));self.freeze()
        with self.assertRaisesRegex(h.StageFailure,'two rounds'):h.verify_final_freeze()

    def test_readiness_binds_final_artifacts_and_prohibits_a_second_acceptance(self):
        expected=self.plan_and_ready();self.assertEqual(h.validate_ready(expected)['roots'],self.roots)
        h.OUT.mkdir()
        with self.assertRaisesRegex(h.StageFailure,'Never repeat'):h.validate_ready(expected)
        h.OUT.rmdir();self.dependency.write_text('# changed\n',encoding='utf8')
        with self.assertRaisesRegex(h.StageFailure,'source freeze changed'):h.validate_ready(expected)

    def test_rebound_readiness_cannot_change_inventory_scope_or_frozen_limits(self):
        for changes in (dict(roots=self.roots[:-1]),dict(collector_attempts=4),
                        dict(collector_shared_seconds=46),dict(history_cap_bytes=65536)):
            with self.subTest(changes=changes):
                expected=self.plan_and_ready(**changes)
                with self.assertRaises(h.StageFailure):h.validate_ready(expected)


if __name__=='__main__':unittest.main(verbosity=2)
