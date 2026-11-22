"""Verify the persistent bank again after AIPerf, before creating its backup."""
import json
import runpy
import harness as h
from final_validate import fingerprint
before=json.loads((h.OUT/'final-v3-bank-before.json').read_text(encoding='utf-8'))
after=fingerprint(h.scroll('opt_n10000_v3'))
h.save(h.OUT/'post-aiperf-bank-fingerprint.json',dict(before=before,after=after,unchanged=before==after))
assert before==after,'AIPerf changed persistent knowledge'
runpy.run_path(str(h.OUT/'pool_metadata_audit.py'),run_name='__main__')
