"""Read actual Docker identities and write a new private settings file, without mutation."""
import argparse
import json
import os
from pathlib import Path

import core
import dataset
import stack_adapter


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--settings',default='tools/final-benchmark/settings.example.json')
    p.add_argument('--stack',required=True)
    p.add_argument('--model-revision',required=True)
    p.add_argument('--out',required=True)
    args=p.parse_args()
    cfg=json.loads(core.path(args.settings).read_text(encoding='utf-8'))
    binding=json.loads(core.path(args.stack).read_text(encoding='utf-8'))
    info=stack_adapter.owned(binding)
    engines=[info[name] for name in binding['engine_containers']]
    if not engines or any(item['Image']!=engines[0]['Image'] or item['Config']['Cmd']!=engines[0]['Config']['Cmd'] for item in engines):
        raise ValueError('Require identical engine image and launch parameters')
    for role in ('B','G'):
        spec=cfg['topology'][role]
        spec['engine'].update(model_revision=args.model_revision,image_digest=engines[0]['Image'],
                              backend_replicas=len(engines),launch_args=engines[0]['Config']['Cmd'],
                              resource_identity=dataset.payload_hash([x['Id'] for x in engines]))
        front=[info[name] for name in binding['roles'][role]['frontend_containers']]
        if not front or any(item['Config']['Cmd']!=front[0]['Config']['Cmd'] for item in front):
            raise ValueError('Frontend replicas must use the same frozen command')
        spec['frontend_cmd_sha256']=dataset.payload_hash(front[0]['Config']['Cmd'])
        config=os.environ['ROUTECACHE_BENCH_BASELINE_CONFIG' if role=='B' else 'ROUTECACHE_BENCH_GATEWAY_CONFIG']
        if not Path(config).is_absolute():
            raise ValueError('Actual config environment path must be absolute')
        spec['frontend_config_sha256']=core.sha(config)
    core.validate(cfg,bound=True)
    core.write_json(core.path(args.out),cfg)
    print('Private settings bound to actual image/commands/config identities; no services changed.')


if __name__=='__main__':
    main()
