"""Same frozen no-service execution fixture; only module-local target changes to v4."""
from pathlib import Path
import importlib
import importlib.util
import os
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('_same_freshness_case_v4',HERE/'oo-freshness-execution-fixture.py')
fixture=importlib.util.module_from_spec(spec)
with patch.dict(os.environ,{'OO_FRESHNESS_VERSION':'v3'}):spec.loader.exec_module(fixture)
fixture.VERSION='v4'
fixture.controller=importlib.import_module('overlap_oo_controller_v4')
fixture.c=fixture.controller.c
if __name__=='__main__':raise SystemExit(fixture.main())
