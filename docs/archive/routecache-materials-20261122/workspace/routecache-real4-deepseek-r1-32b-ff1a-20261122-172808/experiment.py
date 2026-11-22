"""Run the new targeted gate before the unchanged benchmark campaign."""
from baseline_experiment import run as run_campaign
from targeted_preflight import verify


def run(owned, stack):
    verify(owned, stack)
    run_campaign(owned, stack)
