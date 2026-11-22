"""Matching-observer forward pair; retain initial pair without selection."""
import copy
import importlib.util
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('_queue_reverse_inventory', HERE / 'run-reverse-v2.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
run = module.run
run.CAMPAIGN = module.original.BASE / 'q25f2'
FREEZE = HERE / 'forward-amendment.json'
prior_verify = run.verify_frozen
def verify_frozen():
    result = prior_verify()
    for name, digest in run.read(FREEZE)['files'].items():
        if run.sha(Path(name)) != digest:
            raise RuntimeError('Matching observer forward script changed: ' + name)
    return result
run.verify_frozen = verify_frozen


def prepare():
    if run.CAMPAIGN.exists() or FREEZE.exists():
        raise FileExistsError('Never overwrite an experiment')
    run.CAMPAIGN.mkdir()
    shutil.copytree(module.original.BASE / 'q25/data', run.CAMPAIGN / 'data')
    files = {str(Path(__file__)): run.sha(Path(__file__))}
    run.save(FREEZE, {'schema': 'queue_matching_observer_forward_v1', 'at_utc': run.utc(),
        'files': files, 'reverse_amendment_sha256': run.sha(module.AMENDMENT),
        'additional_charge_seconds': 500, 'remaining_after_all_arms_excluding_protection_seconds': 25498,
        'selection': 'Predeclared entire new forward pair solely for identical inventory observer across both orders; retain original first pair including adverse results',
        'gateway_Mock_load_sampling_or_export_changes': False,
        'retention': 'Original adverse pair remains evidence; no positive claim based on excluding it'})
    for i in (1, 2):
        root = run.CAMPAIGN / f'a{i:02d}'
        root.mkdir()
        p = copy.deepcopy(run.read(module.original.BASE / f'q25/a{i:02d}/protocol.json'))
        p.update(input_file=str(run.CAMPAIGN / 'data/requests.jsonl'),
                 labels_file=str(run.CAMPAIGN / 'data/labels.jsonl'),
                 reverse_amendment_sha256=run.sha(module.AMENDMENT),
                 matching_observer_forward_sha256=run.sha(FREEZE))
        p['script_sha256'].update(run.read(module.AMENDMENT)['files'])
        p['script_sha256'].update(files)
        run.save(root / 'protocol.json', p)
    print('Matching-observer forward pair frozen; 500s additional charge budgeted; original adverse results retained.')


if __name__ == '__main__':
    if sys.argv[1] == 'prepare':
        prepare()
    else:
        i = int(sys.argv[1])
        assert i in (1, 2)
        run.execute_one(i)
