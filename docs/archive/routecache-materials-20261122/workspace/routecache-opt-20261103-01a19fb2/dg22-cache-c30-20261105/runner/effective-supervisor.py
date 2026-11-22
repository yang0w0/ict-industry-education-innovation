def execute_one(index):
    kind = ORDER[index-1]
    root = CAMPAIGN / f'a{index:02d}'
    if (root / 'dispatch.json').exists():
        raise RuntimeError('Activated arms are never retried in place')
    plan, guard_graph = verify_frozen()
    with guard_graph.bench.dispatch_guard(SCOPE):
        preflight(root, len(ORDER)-index+1)
        g = graph(kind)
        g.acquire.verify_identity(engine.ROOT, engine.SEAL)
        g.bench.event(event='LOAD_CHARGED_BEFORE_ACTIVATION', phase=SCOPE, path=str(root), tier=30,
                      arm=kind, charged_seconds=250, charged_total_seconds=g.bench.charged()+250,
                      rule='60s native +120grace within240outer +10; retain failures; protected14640 unchanged')
        save(root / 'dispatch.json', {'at_utc': utc(), 'index': index, 'kind': kind, 'pid': os.getpid(), 'freeze': sha(PLAN)})
        stack = None
        state = {'state': 'preparing', 'kind': kind, 'index': index}
        try:
            stack_root = root / 'c030'
            stack_root.mkdir()
            stack = g.Stack(stack_root, capacity=1024, base_name='nt', owner_root=root)
            stack.start_dependencies()
            runner = c.local_runner(root, 30)
            runner._NATIVE_START_HEADROOM = headroom
            role = 'gateway'
            runner.run_arm(stack, root, role, CAMPAIGN / 'data/requests.jsonl', state, pilot=True)
            stackbase = stack.base
            g.acquire.close_role_stack(stack, role)
            stack = None
            batch = root / f'batches/c030-{role}'
            g.bench.final_resources(batch)
            g.acquire.final_role_resources(batch, stackbase)
            seal(batch)
            from dg22_c30_verify import verify
            result = verify(batch, CAMPAIGN / 'data/labels.jsonl', cap=6000, concurrency=30,
                            arm='l3', protocol=root / 'protocol.json')
            save(batch / 'matrix-integrity-verification.json', result)
            if not result['passed']:
                raise RuntimeError('Whole population integrity: ' + repr(result.get('issues')))
            closure = _C30_NATIVE_CLOSURE(batch)
            save(batch / 'native-observer-parent-closure.json', closure)
            from dg22_c30_verify import marker_verify
            marker = marker_verify(batch / 'artifacts/native-record-end-v1', result['expected_UUID_start'], expected_count=result['issued_count'])
            save(batch / 'record-end-observation-verification.json', marker)
            c.parent_gate.bind_parent_closure_to_gate(closure, marker)
            if not marker['passed']:
                raise RuntimeError('Native marker integrity')
            save(batch / 'native-processor-ownership-verification.json', c.processor_links(batch, result, marker))
            _C30_LAYOUT(batch, result, marker)
            physical = engine.cost.verify(batch, result, role)
            save(batch / 'backend-cost-verification.json', physical)
            if not physical.get('passed') or not physical.get('count_complete'):
                raise RuntimeError('Backend work integrity')
            archive_own_closed(root, stackbase)
            actual = sum(p.stat().st_size for p in root.rglob('*') if p.is_file())
            if actual > plan['closed_arm_bound_bytes']:
                raise RuntimeError('Closed storage forecast exceeded; stop next arm')
            state.update(state='complete', issued=result['issued_count'], closed_bytes=actual, finished=utc())
            save(root / 'result.json', state)
            print(json.dumps(state), flush=True)
        except BaseException as error:
            state.update(state='failed', failure=repr(error), traceback=traceback.format_exc())
            save(root / 'result.json', state)
            raise
        finally:
            if stack is not None:
                g.acquire.close_role_stack(stack, 'failed-owned-arm')
            g.bench.event(event='PHASE_CLOSED', phase=SCOPE, path=str(root), state=state['state'], failure=state.get('failure'))
