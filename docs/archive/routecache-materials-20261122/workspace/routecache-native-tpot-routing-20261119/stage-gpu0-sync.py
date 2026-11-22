"""Stage a stock/synchronous/restored GPU0 trial using the previously exercised rollback."""
from pathlib import Path
import re


HERE = Path(__file__).resolve().parent
READY_HELPER = r'''
def wait_sync_ready(helpers, original_argv, trial_argv, log):
    snapshot = helpers.snapshot
    frame = snapshot.__globals__
    original_launch = frame["launch"]

    def comparable_launch(index):
        actual = original_launch(index)
        if index != 0:
            return actual
        if actual != trial_argv:
            raise RuntimeError("GPU0 trial launch differs from the single-flag change")
        return original_argv.copy()

    frame["launch"] = comparable_launch
    try:
        return helpers.wait_ready(0, 2048, log, timeout=250)
    finally:
        frame["launch"] = original_launch
'''


def stage():
    original = (HERE/"gpu0_trial.py").read_text(encoding="utf-8")
    source = original.replace("gpu0-", "gpu0-sync-")

    def patch(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError("unexpected original fixture fragment " + old)
        source = source.replace(old, new, 1)

    patch("\ndef run():", "\n" + READY_HELPER + "\n\ndef run():")
    patch("    original = base.read(HERE.parent/'engines-after.json')",
          "    original = base.read(HERE.parent/'engines-after.json')\n"
          "    prior_rollback=base.read(HERE/'gpu0-rollback-receipt.safe.json')\n"
          "    assert prior_rollback['mode']=='restored' and prior_rollback['other_gpus_untouched']\n"
          "    original[0]=prior_rollback['after']")
    patch("'patch_sha256':PATCH_SHA,", "'trial_flag':'--no-async-scheduling',")
    patch("'trial_core_sha256':CANDIDATE_SHA", "'trial_core_sha256':CORE_SHA")
    source, n = re.subn(r"\['stock',\s*'observe',\s*'on',\s*'restored'\]", "['stock','sync','restored']", source)
    if n != 1:
        raise ValueError("unexpected original arm order")
    block_start = source.index("        patch = HERE/'ready-first-token-drain.patch'")
    block_end = source.index("        base.save(HERE/'gpu0-sync-rollback-receipt.safe.json'", block_start)
    source = source[:block_start] + (
        "        assert base.digest(root/CORE)==CORE_SHA\n"
        "        assert not any(x.startswith(('--async-scheduling','--no-async-scheduling')) for x in argv)\n"
        "        trial_argv=argv+['--no-async-scheduling']\n"
    ) + source[block_end:]
    step_start = source.index("            for mode in ('observe','on'):")
    step_end = source.index("                log = HERE/f'gpu0-sync-{mode}.log'", step_start)
    source = source[:step_start] + (
        "            for mode in ('sync',):\n"
        "                env = stock_env.copy()\n"
        "                env['PYTHONDONTWRITEBYTECODE']='1'\n"
    ) + source[step_end:]
    patch("subprocess.Popen(argv,cwd=server_cwd", "subprocess.Popen(trial_argv,cwd=server_cwd")
    patch("entry = r.wait_ready(0,2048,log,timeout=250)", "entry = wait_sync_ready(r,argv,trial_argv,log)")
    patch("assert 'Asynchronous scheduling is enabled.' in boot",
          "assert 'Asynchronous scheduling is disabled.' in boot")
    patch("                assert f'RouteCache first-token drain mode: {mode}' in boot\n",
          "                result['effective_async_scheduling']=False\n")
    patch("r.stop_replica(0,candidate.pid,argv,entry['engine_pid'])",
          "r.stop_replica(0,candidate.pid,trial_argv,entry['engine_pid'])")
    patch("r.stop_replica(0,candidate.pid,argv,owned[0] if owned else None)",
          "r.stop_replica(0,candidate.pid,trial_argv,owned[0] if owned else None)")
    start = source.index("                result['arms'][mode]['probe']")
    stop = source.index("                base.save(HERE/'gpu0-sync-progress.safe.json'", start)
    source = source[:start] + source[stop:]
    patch("assert str(overlay) not in base.process_env(0).get('PYTHONPATH','')",
          "assert base.launch(0)==argv")
    patch("GPU0_TRIAL_DONE", "GPU0_SYNC_TRIAL_DONE")
    compile(source, "run_gpu0_sync.py", "exec")
    with (HERE/"run_gpu0_sync.py").open("x", encoding="utf-8") as out:
        out.write(source)


if __name__ == "__main__":
    stage()
