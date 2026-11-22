"""Use the audited AIPerf runner with a separate V7 binary/readiness receipt."""
import harness_v7 as v7
v7.install()
import aiperf_compare as a

a.GATEWAY=v7.BINARY
original_prepare=a.prepare

def prepare(args):
    root,manifest=original_prepare(args)
    manifest.update(experiment_epoch='v7',additional_runner_sha256={
        name:a.sha(v7.h.OUT/name) for name in ('aiperf_v7.py','harness_v7.py','console_control_v5.py')},
        readiness='metadata index complete and initial optional vector-warm client call terminal; remote work cancellation unknown')
    a.save(root/'manifest.json',manifest)
    return root,manifest

a.prepare=prepare
if __name__=='__main__':a.main()
