"""Metadata-only, single-successor handoff. App tool calls remain explicit.

This never launches a test, creates a chat, changes source, or resets a budget.
"""
import argparse
from contextlib import contextmanager
import datetime
import json
import os
from pathlib import Path
import re
import secrets
import sys
import time

sys.dont_write_bytecode = True
from ledger_helper import append_event, event, read_history, sha

ROOT = Path(__file__).resolve().parent

def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))

def write_new(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')

def now():
    return datetime.datetime.now().astimezone().isoformat()

@contextmanager
def exclusive_metadata():
    path = ROOT/'.state-update.lock'
    token = secrets.token_hex(16)
    write_new(path, dict(pid=os.getpid(), token=token, created_at=now()))
    try:
        yield
    finally:
        if path.exists() and read(path).get('token') == token:
            path.unlink()

def state_write(state, folder, label):
    target = ROOT/'STATE.json'
    snapshot = folder/f'state-before-{label}.json'
    with snapshot.open('xb') as stream:
        stream.write(target.read_bytes())
    state['state_version'] = state.get('state_version', 0)+1
    state['last_updated_unix'] = time.time()
    temporary = ROOT/('STATE.tmp.'+secrets.token_hex(12))
    write_new(temporary, state)
    assert temporary.resolve().parent == ROOT.resolve() == target.resolve().parent
    temporary.replace(target)

def folder_for(round_id):
    if not re.fullmatch(r'C64-R\d{3,}', round_id):
        raise ValueError('invalid successor round')
    return ROOT/'rounds'/round_id

def current_parent(state):
    return state['owner_chat']['thread_id']

def history_event(state, round_id, suffix, **fields):
    row = event(f'HANDOFF/{round_id}/{suffix}', round_id, kind='HANDOFF_METADATA',
        round_id=round_id, chat=state['owner_chat'], task_complete=False, **fields)
    sealed = append_event(ROOT, row, current_parent(state))
    state['history_last_sha256'] = sealed['record_sha256']
    return sealed

def request(args):
    with exclusive_metadata():
        state = read(ROOT/'STATE.json')
        if state['task_complete'] or state['phase'] not in ('FROZEN_FOR_HANDOFF', 'ROUND_SEALED') or state.get('runtime') is not None:
            raise RuntimeError('round not safely sealed or objective already complete')
        if (ROOT.parent.parent/'routecache-performance-runtime.lock.json').exists():
            raise RuntimeError('runtime still owned')
        folder = folder_for(args.round)
        token = secrets.token_hex(24)
        record = dict(schema='c64-unique-successor-create-request-v1', status='CREATE_REQUESTED',
            nonce=token, round_id=args.round, parent=state['owner_chat'],
            project_id=args.project, project_path=str(ROOT.parent.parent), title=args.title,
            requested_at=now(), original_authorization=state['authorization'],
            charter_sha256=sha(ROOT/'CHARTER.md'), target_revision=state['target_revision'],
            candidate_sha256=state['source_state']['binary_sha256'],
            repeat_create_on_unknown_result_allowed=False, platform_limits_still_apply=True)
        write_new(folder/'successor-create-request.json', record)
        history_event(state, args.round, 'CREATE_REQUESTED', status='CREATE_REQUESTED_NOT_CREATED',
            evidence=[dict(path=str(folder/'successor-create-request.json'),sha256=sha(folder/'successor-create-request.json'))],
            adoption='ONE_APP_CREATE_ONLY; unknown asynchronous result must be resolved, not retried')
        state['handoff'].update(create_operation_status='CREATE_REQUESTED', nonce=token, successor_round=args.round,
            successor_thread_id=None, project_id=args.project, handoff_complete=False)
        state_write(state, folder, 'create-request')
        print(json.dumps(record, ensure_ascii=False))

def created(args):
    with exclusive_metadata():
        state = read(ROOT/'STATE.json'); folder = folder_for(args.round)
        requested = read(folder/'successor-create-request.json')
        proof = read(folder/'create-thread-result.json')
        if state['handoff']['create_operation_status'] != 'CREATE_REQUESTED' or state['handoff'].get('successor_thread_id'):
            raise RuntimeError('creation was already resolved; never create another successor')
        if proof.get('resolved_thread_id') != args.thread or proof.get('resolved_host_id') != args.host or proof.get('is_error') is not False:
            raise RuntimeError('app result does not prove the actual successor')
        if requested['parent']['thread_id'] != current_parent(state):
            raise RuntimeError('parent owner changed')
        successor = dict(host=args.host, thread_id=args.thread, title=args.title)
        history_event(state, args.round, 'CREATED', status='CREATED_AWAITING_READ_ONLY_ACK',
            evidence=[dict(path=str(folder/'create-thread-result.json'),sha256=sha(folder/'create-thread-result.json'))],
            successor=successor, adoption='NO_RUNTIME_RIGHTS_BEFORE_PARENT_CONFIRMATION')
        state['phase']='HANDOFF_OFFERED'
        state['handoff'].update(create_operation_status='CREATED',successor_thread_id=args.thread,successor=successor)
        state_write(state, folder, 'offer')
        paths=['CHARTER.md','STATE.json','HISTORY.jsonl','HISTORY.md','BEST.md','AUTHORIZATION.json',
               f'rounds/{args.round}/entry-handoff.md']
        offer=dict(schema='c64-takeover-offer-v1',nonce=requested['nonce'],round_id=args.round,
            parent=state['owner_chat'],successor=successor,status='READ_ONLY_ACK_REQUIRED',
            files={name:sha(ROOT/name) for name in paths},history_last_sha256=state['history_last_sha256'],
            original_authorization=state['authorization'],target_revision=state['target_revision'],
            runtime_started_allowed=False,source_binary_sha256=state['source_state']['binary_sha256'],
            ack_path=str(folder/'takeover-receipt.json'),parent_confirmation_path=str(folder/'parent-confirmation.json'),
            platform_limits_still_apply=True)
        write_new(folder/'handoff-offer.json',offer)
        print(json.dumps(dict(status=offer['status'],offer=str(folder/'handoff-offer.json'),sha256=sha(folder/'handoff-offer.json'),successor=successor),ensure_ascii=False))

def commit(args):
    with exclusive_metadata():
        state=read(ROOT/'STATE.json');folder=folder_for(args.round)
        offer=read(folder/'handoff-offer.json');ack=read(folder/'takeover-receipt.json')
        if state['phase']!='HANDOFF_OFFERED' or current_parent(state)!=offer['parent']['thread_id']:
            raise RuntimeError('parent is no longer the offered sole owner')
        checks=dict(nonce=ack.get('nonce')==offer['nonce'], successor=ack.get('successor_thread_id')==offer['successor']['thread_id'],
            parent=ack.get('parent_thread_id')==offer['parent']['thread_id'],round=ack.get('round_id')==args.round,
            status=ack.get('status')=='READY_READ_ONLY',authority=ack.get('authorization_text_sha256')==state['authorization']['authorization_text_sha256'],
            original_message=ack.get('authorization_message_id')==state['authorization']['message_id'],
            offered_package=ack.get('offer_sha256')==sha(folder/'handoff-offer.json'),
            no_runtime=ack.get('runtime_started') is False,no_code_change=ack.get('code_changed') is False,
            actual_checks=bool(ack.get('checks')) and all(value is True for value in ack.get('checks',{}).values()))
        if not all(checks.values()):raise RuntimeError('takeover ACK failed: '+json.dumps(checks))
        if (ROOT.parent.parent/'routecache-performance-runtime.lock.json').exists():raise RuntimeError('runtime started before handoff')
        history=read_history(ROOT/'HISTORY.jsonl')
        if history[-1]['record_sha256']!=state['history_last_sha256']:raise RuntimeError('state/history mismatch')
        parent=state['owner_chat']
        history_event(state,args.round,'ACK_VERIFIED_AND_OWNER_TRANSFER',status='TRANSFER_COMMITTED_AWAITING_REVERSE_MESSAGE',
            evidence=[dict(path=str(folder/'takeover-receipt.json'),sha256=sha(folder/'takeover-receipt.json'))],
            previous_owner=parent,new_owner=offer['successor'],adoption='PARENT_FROZEN; successor activates only after reverse confirmation')
        state.update(owner_chat=offer['successor'],phase='OWNERSHIP_TRANSFERRED_PENDING_CONFIRMATION',
            current_round=args.round,next_round=None,task_status='ACTIVE_NOT_ACCEPTED',task_complete=False,runtime=None)
        state['handoff'].update(ack_verified=True,ack_sha256=sha(folder/'takeover-receipt.json'),handoff_complete=False,
            parent_confirmation_status='COMMITTED_PENDING_APP_MESSAGE')
        state_write(state,folder,'owner-transfer')
        confirmation=dict(schema='c64-parent-confirmation-v1',status='OWNER_TRANSFER_COMMITTED',nonce=offer['nonce'],round_id=args.round,
            parent=parent,successor=offer['successor'],ack_sha256=sha(folder/'takeover-receipt.json'),
            offer_sha256=sha(folder/'handoff-offer.json'),state_sha256_at_transfer=sha(ROOT/'STATE.json'),
            history_last_sha256=state['history_last_sha256'],confirmed_at=now(),
            instruction='Activate only after receiving parent reverse confirmation; obey runtime lock and all original user/platform limits.',
            task_complete=False)
        write_new(folder/'parent-confirmation.json',confirmation)
        print(json.dumps(dict(status=confirmation['status'],successor=offer['successor'],confirmation=str(folder/'parent-confirmation.json'),sha256=sha(folder/'parent-confirmation.json')),ensure_ascii=False))

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('request');a.add_argument('--round',required=True);a.add_argument('--project',required=True);a.add_argument('--title',required=True)
    a=sub.add_parser('created');a.add_argument('--round',required=True);a.add_argument('--thread',required=True);a.add_argument('--host',required=True);a.add_argument('--title',required=True)
    a=sub.add_parser('commit');a.add_argument('--round',required=True)
    args=p.parse_args();{'request':request,'created':created,'commit':commit}[args.command](args)

if __name__=='__main__':main()
