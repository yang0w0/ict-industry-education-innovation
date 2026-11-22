"""Reproducible failed-A1 analysis; refuses to overwrite an existing receipt.

The complete implementation and exact filtering are in finish.partial_analysis.
This entrypoint starts no service, inventory, benchmark or ledger action.
"""
import sys
sys.dont_write_bytecode = True
from finish import partial_analysis

if __name__ == '__main__':
    partial_analysis()
