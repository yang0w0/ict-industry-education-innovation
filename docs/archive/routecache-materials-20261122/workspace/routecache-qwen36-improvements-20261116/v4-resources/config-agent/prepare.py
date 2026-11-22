"""Prepare an isolated C32 resource candidate; never starts a service."""
from pathlib import Path
import hashlib
import json
import shutil
import sys

root = Path(__file__).resolve().parent
delivery = root.parents[1] / 'v3-delivery'
repo = Path(sys.argv[1]).resolve()
source = (delivery / 'campaign.py').read_text(encoding='utf-8')
parser = '''def model_slots(raw):
    if not isinstance(raw, str) or not raw.isascii() or not raw.isdecimal():
        raise ValueError("ROUTECACHE_MODEL_SLOTS must be a decimal integer in 1..64")
    value = int(raw)
    if not 1 <= value <= 64:
        raise ValueError("ROUTECACHE_MODEL_SLOTS must be in 1..64 (complete workflow limit)")
    return value


'''
source = source.replace('ROOT = pathlib.Path(__file__).resolve().parent', parser + 'ROOT = pathlib.Path(__file__).resolve().parent', 1)
source = source.replace('SERVICE_LIMITS = os.getenv("ROUTECACHE_SERVICE_LIMITS", "0,0")', '''SERVICE_LIMITS = os.getenv("ROUTECACHE_SERVICE_LIMITS", "0,0")
if SERVICE_LIMITS != "0,0":
    raise ValueError("This shared-slot comparison requires ROUTECACHE_SERVICE_LIMITS=0,0")
MODEL_SLOTS = model_slots(os.getenv("ROUTECACHE_MODEL_SLOTS", "16"))''', 1)
source = source.replace('str(ROOT) + "\\0" + SERVICE_LIMITS', 'str(ROOT) + "\\0" + SERVICE_LIMITS + "\\0" + str(MODEL_SLOTS)', 1)
source = source.replace('def configure(original, folder, suffix):', '''def resource_profile():
    return {"shared_model_slots": model_slots(str(MODEL_SLOTS)),
            "complete_workflow_limit": 64, "vector_search_slots": 32,
            "service_limits": service_limits(SERVICE_LIMITS)}


def configure(original, folder, suffix):''', 1)
source = source.replace('    cfg = copy.deepcopy(original)\n    limits = service_limits(SERVICE_LIMITS)', '    profile = resource_profile()\n    cfg = copy.deepcopy(original)\n    limits = profile["service_limits"]', 1)
source = source.replace('    cfg["cache"]["l3"].update(enabled=True, mode="enforce", complete_lookup=True, overlap_upstream=True)', '''    cfg["cache"]["l3"].update(enabled=True, mode="enforce", complete_lookup=True, overlap_upstream=True,
                                max_concurrent_queries=profile["shared_model_slots"],
                                complete_lookup_max_workflows=profile["complete_workflow_limit"])
    cfg["cache"]["l3"]["vector_store"]["search_concurrency"] = profile["vector_search_slots"]''', 1)
source = source.replace('"service_limits": service_limits(SERVICE_LIMITS), "gateway_source_snapshot_sha256"', '"service_limits": service_limits(SERVICE_LIMITS), "resource_profile": resource_profile(), "gateway_source_snapshot_sha256"', 1)
source = source.replace('def main():\n    service_limits(SERVICE_LIMITS)', 'def main():\n    resource_profile()', 1)
source = source.replace('"concurrency_levels": [32, 64], "seconds_per_arm": 60, "main_windows": 4', '"concurrency_levels": [32], "seconds_per_arm": 60, "main_windows": 2, "resource_profile": resource_profile()', 1)
compile(source, 'campaign.py', 'exec')
(root / 'campaign.py').write_text(source, encoding='utf-8')
for name in ['seed_quality.py', 'analyze_results.py', 'test_seed_quality.py', 'test_campaign_quality.py']:
    shutil.copy2(delivery / name, root / name)

example = (repo / 'config/config.l3-complete.example.yaml').read_text(encoding='utf-8')
example = example.replace('# L3 complete-decision experiment. Opt-in; production defaults are unchanged.', '''# C32 shared-model-capacity candidate. Opt-in; production defaults are unchanged.
# The real-server campaign overlays its existing config: model slots 4 -> 16,
# workflows 64, vector slots 32, service limits 0/0; all correctness gates remain.
# This standalone mock example does not replace the real model configuration.''', 1)
example = example.replace('complete_lookup_max_workflows: 64 # includes callers waiting for the unchanged model slots', 'complete_lookup_max_workflows: 64 # remains bounded while model slots increase', 1)
example = example.replace('max_concurrent_queries: 16', 'max_concurrent_queries: 16 # candidate; use 4 only in a separate control run', 1)
example = example.replace('search_concurrency: 16', 'search_concurrency: 32', 1)
destination = repo / 'config/config.l3-c32-resource.example.yaml'
if destination.exists():
    raise RuntimeError('Refusing to replace an existing resource example')
destination.write_text(example, encoding='utf-8')
receipt = {'source_campaign_sha256': hashlib.sha256((delivery/'campaign.py').read_bytes()).hexdigest(),
           'candidate_campaign_sha256': hashlib.sha256((root/'campaign.py').read_bytes()).hexdigest(),
           'profile': {'default_shared_model_slots': 16, 'control_shared_model_slots': 4,
                       'complete_workflow_limit': 64, 'vector_search_slots': 32, 'service_limits': [0,0],
                       'concurrency': 32, 'seconds_per_arm': 60, 'main_windows': 2},
           'server_accessed': False, 'traffic_generated': False,
           'binary_sha256': '90902ae175b2d8e0a49afcd58cceb555629b503b18723f6168fb3397ceaa49ad'}
(root/'receipt.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
print(json.dumps(receipt))
