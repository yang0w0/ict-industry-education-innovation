"""Seal an execution-schema-only correction, retaining the original frozen attempt."""
import datetime as dt
import json
from pathlib import Path
import harness as h

def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def main():
    epoch=h.OUT/'epoch-v5';earlier=epoch/'EVALUATION-INPUT-LOCK.json';old=read(earlier)
    files={Path(name).resolve() for name in old['input_sha256']}
    for name,digest in old['input_sha256'].items():assert h.sha(Path(name))==digest,name
    parent=epoch/'PARAMETERS-LOCK.json';assert old['parent_parameter_lock']['sha256']==h.sha(parent)
    review=read(epoch/'schema-exec2-review.json');assert review['all_checks_pass'] and review['HTTP_requests']==0
    amendment=read(epoch/'SCHEMA-EXECUTION-AMENDMENT-02.json');assert amendment['data_source_parameters_changed'] is False
    extra=['validate_v5_exec2.py','measure_final_v5_exec2.py','seal_evaluation_exec2_v5.py',
        'epoch-v5/schema-exec2-review.json','epoch-v5/SCHEMA-EXECUTION-AMENDMENT-02.json',
        'final-v5-settings-frozen.json','final-v5-planned-configs.json','epoch-v5/final-preflight.json',
        'epoch-v5/final-preflight.log','epoch-v5/final-console.log','epoch-v5/final-measurement-phases.json',
        'epoch-v5/awake-final-preflight-attempt1.json']
    files.update((h.OUT/name).resolve() for name in extra);files.add(earlier.resolve())
    value=dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
        parent_parameter_lock=dict(file=str(parent.resolve()),sha256=h.sha(parent)),
        earlier_evaluation_input_lock=dict(file=str(earlier.resolve()),sha256=h.sha(earlier)),
        data_source_parameters_changed=False,original_397_locked_inputs_unchanged=True,
        input_sha256={str(path):h.sha(path) for path in sorted(files)},
        scope='Only accept explicit opt-r1 metadata where actual configured default is opt-r1; preserve all raw rows and original failed preflight.')
    with (epoch/'EVALUATION-INPUT-LOCK-EXEC2.json').open('x',encoding='utf-8') as stream:json.dump(value,stream,indent=2)
    print(json.dumps(dict(locked_files=len(files),original_inputs_unchanged=True)))

if __name__=='__main__':main()
