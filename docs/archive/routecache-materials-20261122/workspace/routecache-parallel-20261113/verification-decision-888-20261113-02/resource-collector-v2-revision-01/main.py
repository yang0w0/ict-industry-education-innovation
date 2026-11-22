"""Default: no collection. Only explicit synthetic demo or pinned historical replay."""
from pathlib import Path
import argparse
import hashlib
import json
from collector import collect,replay_frozen_inventory,CONTRACT_SHA256,ROOT_SET_SHA256
from provider import RecordProvider,NewMeasurementTicketRequired

ROOT=Path(__file__).resolve().parent
ORIGINAL=ROOT.parent/'authority-resources-controller/read-window-01'
PINS={'inventory.json':'cf10abe38fa63b75a4633b80f6c0e7feb842b8eee86fead06daef8b182606b34',
      'RETURN.json':'e073f4cacbf60b574c6b5bee79213ffae16b1790d0cc8370dfb8bd2d0dab97e4'}


def replay():
    values={}
    for name,wanted in PINS.items():
        raw=(ORIGINAL/name).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=wanted:raise ValueError('Original sealed source drift')
        values[name]=json.loads(raw.decode('utf-8-sig'))
    return replay_frozen_inventory(values['inventory.json'],values['RETURN.json'])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--synthetic-demo',action='store_true')
    parser.add_argument('--replay-original',action='store_true')
    parser.add_argument('--execute',action='store_true')
    parser.add_argument('--out',type=Path)
    args=parser.parse_args()
    if args.execute:
        try:collect()
        except NewMeasurementTicketRequired as error:
            print(json.dumps(dict(status='REJECTED_NO_NEW_MEASUREMENT_PROVIDER_OR_TICKET',reason=str(error),kernel_calls=0)))
            return 2
    if args.synthetic_demo and args.replay_original:raise ValueError('Choose one record mode')
    if args.synthetic_demo:
        from fixtures import graph
        value=collect(RecordProvider(graph()))
    elif args.replay_original:value=replay()
    else:value=dict(status='DEFAULT_NO_COLLECTION',adopted_offline_contract_sha256=CONTRACT_SHA256,
        root_set_reference_sha256=ROOT_SET_SHA256,current_provider='DISABLED',measurement_calls=0,
        actual_resource_admission='NOT_ESTABLISHED',formal_admission='NOT_EVALUATED',production33_scope_complete=False,
        new_ticket_required=True,consumed_e94_ticket_reusable=False)
    if args.out:
        output=args.out.resolve()
        if not output.is_relative_to(ROOT):raise ValueError('Output escapes isolated directory')
        with output.open('x',encoding='utf-8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2);stream.write('\n')
    print(json.dumps({key:value.get(key) for key in ['status','graph_complete','production33_scope_complete','formal_admission']},ensure_ascii=False))
    return 0


if __name__=='__main__':raise SystemExit(main())
