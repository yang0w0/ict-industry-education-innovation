"""Identical frozen pair/noise/quality evaluator for the clean followup report."""
from pathlib import Path

_SOURCE = Path(__file__).resolve().parent.parent/'dg22-cache-c30-20261105/evaluate.py'
exec(compile(_SOURCE.read_text('utf-8'),str(__file__)+'::unchanged-pair-gates','exec'),globals())
