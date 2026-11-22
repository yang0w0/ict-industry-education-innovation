"""Reuse the frozen full/off gates under the new experiment scope only."""
from pathlib import Path

_BASE = Path(__file__).resolve().parents[2]
_OLD = _BASE/'dg22-cache-c30-20261105/runner/verify.py'
_SOURCE = _OLD.read_text('utf-8')
_BEFORE = "SCOPE = 'native_C30_w4_RP2_B24_DG22_cache_factorial_v1'"
assert _SOURCE.count(_BEFORE) == 1
_SOURCE = _SOURCE.replace(_BEFORE, "SCOPE = 'native_C30_w4_RP2_B24_DG22_cache_followup_v1'")
exec(compile(_SOURCE, str(__file__)+'::unchanged-full-off-gates-new-scope', 'exec'), globals())
