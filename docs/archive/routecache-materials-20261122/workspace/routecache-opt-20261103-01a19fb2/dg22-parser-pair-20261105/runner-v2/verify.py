"""No process/traffic entry; verify frozen identities and admissions only."""
from pathlib import Path
import importlib.util
import json
spec=importlib.util.spec_from_file_location('parser_pair_frozen_verification',Path(__file__).with_name('run.py'))
runtime=importlib.util.module_from_spec(spec);spec.loader.exec_module(runtime)
if __name__=='__main__':print(json.dumps({'frozen':bool(runtime.verify_frozen()),'scope':runtime.SCOPE}))
