"""Infra2 C30 numerical gates unchanged; bind only new local report inputs."""
import importlib.util
from pathlib import Path

HERE=Path(__file__).resolve().parent
PRIOR=HERE.parent
SCOPE='native_C30_w4_RP2_DG22_ABBA_infra2_v1'


def load_bound_evaluator():
    spec=importlib.util.spec_from_file_location('_c30_frozen_evaluator_v1',PRIOR/'evaluate.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);module.HERE=HERE
    original_read=module.read

    def read(path):
        path=Path(path)
        # These immutable source/online-test proofs are identical in infra2;
        # plan, registration, native populations and verdict never fall back.
        if not path.exists() and path.parent==HERE and path.name in ('source-candidate.json','candidate-runtime.json','native-admission.json'):
            return original_read(PRIOR/path.name)
        return original_read(path)

    module.read=read
    original_evaluate=module.evaluate
    def evaluate(summary,reg,validated,plan=None):
        if summary.get('phase')!=SCOPE:raise ValueError('Never score original failed C30 attempt as an infra2 arm')
        result=original_evaluate(summary,reg,validated,plan)
        result.update(phase=SCOPE,formula_or_gate_changes=False,prior_failed_setup_in_performance_populations=False)
        return result
    module.evaluate=evaluate
    original_markdown=module.markdown
    def markdown(summary,verdict):
        return original_markdown(summary,verdict)+'\n首个旧C30启动尝试因初始化访问记录证明失败，已计费250秒且无AIPerf性能样本；原失败证据完整保留，不是本轮四臂之一。旧未激活750秒释放、新infra2独立预留1000秒；C64待用1000秒不变。\n'
    module.markdown=markdown
    return module


if __name__=='__main__':load_bound_evaluator().main()
