"""Prepare a new external-controller identity; no services or dispatch."""
from pathlib import Path

BASE = Path(__file__).resolve().parent


def write_new(name, text):
    with (BASE / name).open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(text)


def main():
    driver = (BASE / 'acquire_timeout_diagnostic_v3.py').read_text(encoding='utf-8')
    driver = driver.replace('_v3', '_v4').replace('-v3-plan', '-v4-plan')
    driver = driver.replace("diagnostic-acquire-003", "diagnostic-acquire-004")
    driver = driver.replace("CHARGE, FORMAL_HOLD, INHERITED_CHARGED = 500, 14640, 31512", "CHARGE, FORMAL_HOLD, INHERITED_CHARGED = 500, 14640, 32012")
    # A collector revision does not change the accepted real HTTP setup. Reuse
    # the immutable v3 functional evidence through its original exact bindings.
    start = driver.index('def verify_collector_auth_evidence():')
    end = driver.index('\ndef build_temp_state(', start)
    driver = driver[:start] + '''def verify_collector_auth_evidence():
    import acquire_timeout_diagnostic_v3 as original
    original_sha = '999bfb915469ab4e9af16e13a81f812cf435943a55759b43e763054cec1b74d8'
    if sha(BASE / 'acquire_timeout_diagnostic_v3.py') != original_sha:
        raise RuntimeError('Original accepted real HTTP setup implementation changed')
    original.verify_collector_auth_evidence()
    path = BASE / 'acquire-timeout-diagnostic-v4-plan.json'
    validation = read(path)['validation']
    if (validation.get('passed') is not True
            or validation.get('collector_driver_sha256') != sha(Path(__file__))
            or validation.get('fixture_sha256') != sha(BASE / 'test_acquire_timeout_diagnostic_v4.py')
            or validation.get('functional_parent_plan_sha256') != sha(BASE / 'acquire-timeout-diagnostic-v3-plan.json')):
        raise RuntimeError('New collector offline validation is not bound to accepted functional parent')
    return sha(path)

''' + driver[end:]
    driver = driver.replace("'connection_diagnostic.py', 'diagnostic_runner.py')", "'live_inventory_retry_v2.py', 'test_live_inventory_retry_v2.py',\n               'connection_diagnostic.py', 'diagnostic_runner.py')")
    driver = driver.replace('for name in NEW_SCRIPTS[:4]', 'for name in NEW_SCRIPTS[:6]')
    driver = driver.replace("        runner.ROOT = root\n", "        runner.ROOT = root\n        runner.reset_live_inventory_action(root)\n")
    driver = driver.replace("        'native_cli': argv,", "        'live_inventory_policy': {'scope': 'active Qdrant witnessed atomic temporary regular files only', 'attempts': 3, 'synchronous_retry_budget_seconds': 45, 'hard_OS_IO_deadline': False, 'all_failed_attempts_durable': True, 'fresh_resources_after_scan': True, 'aggregate_high_water_across_roles': True, 'wrapper_review': read(root / 'controller-review.json').get('wrapper_review')},\n        'native_cli': argv,")
    write_new('acquire_timeout_diagnostic_v4.py', driver)
    runner = (BASE / 'acquire_timeout_diagnostic_runner_v3.py').read_text(encoding='utf-8')
    runner = runner.replace('from storage_inventory import inventory, frozen_roots', 'from storage_inventory import frozen_roots\nfrom live_inventory_retry_v2 import LiveInventory, LiveInventoryFailure')
    position = runner.index('\ndef run_arm(')
    runner = runner[:position] + '''
_aggregate_collector = None
_action_root = None


def reset_live_inventory_action(root):
    global _aggregate_collector, _action_root
    root = Path(root).resolve(strict=True)
    if _action_root is not None:
        raise RuntimeError('Live inventory action already initialized; never reset high-water')
    _action_root, _aggregate_collector = root, None


def live_collectors(root, out, stack):
    global _aggregate_collector
    if _action_root != Path(root).resolve(strict=True):
        raise RuntimeError('No matching explicit inventory action')
    active_storage = (Path(stack.base) / 'dependencies/qdrant-storage').resolve(strict=True)
    active_storage.relative_to(Path(stack.base).resolve(strict=True))
    own = LiveInventory([out, stack.base], out / 'live-inventory-history.jsonl',
                        allowed_retry_roots=[active_storage])
    if _aggregate_collector is None:
        _aggregate_collector = LiveInventory(frozen_roots(Path(__file__).with_name('constraints-audit.json')),
            root / 'aggregate-live-inventory-history.jsonl', allowed_retry_roots=[active_storage])
    else:
        _aggregate_collector.set_allowed_retry_roots([active_storage])
    return own, _aggregate_collector


def collect_live_resources(own_collector, aggregate_collector):
    own = own_collector.collect()
    aggregate = aggregate_collector.collect()
    return own, aggregate

''' + runner[position:]
    runner = runner.replace("        aggregate_bytes, inventory_errors = 0, []", "        aggregate_bytes, inventory_errors = 0, []\n        own_collector, aggregate_collector = live_collectors(root, out, stack)")
    runner = runner.replace("                    owned = inventory([out, stack.base])\n                    global_inventory = inventory(frozen_roots(Path(__file__).with_name('constraints-audit.json')))", "                    owned, global_inventory = collect_live_resources(own_collector, aggregate_collector)")
    runner = runner.replace("                    last_disk_check = elapsed", "                    elapsed = time.monotonic() - begin\n                    last_disk_check = elapsed  # Recheck end-to-end timeout after synchronous scans.")
    runner = runner.replace("    except Exception as error:\n        window.update(state='failed'", "    except Exception as error:\n        if isinstance(error, LiveInventoryFailure):\n            save(out / 'live-inventory-failure.json', {'reason': error.reason, 'attempts': error.attempts,\n                'high_water': error.high_water, 'last_snapshot': error.last_snapshot, 'original_history_retained': True})\n        window.update(state='failed'", 1)
    write_new('acquire_timeout_diagnostic_runner_v4.py', runner)
    verifier = (BASE / 'acquire_timeout_diag_verify_v3.py').read_text(encoding='utf-8')
    write_new('acquire_timeout_diag_verify_v4.py', verifier)
    fixture = (BASE / 'test_acquire_timeout_diagnostic_v3.py').read_text(encoding='utf-8').replace('_v3', '_v4')
    write_new('test_acquire_timeout_diagnostic_v4.py', fixture)


if __name__ == '__main__':
    main()
