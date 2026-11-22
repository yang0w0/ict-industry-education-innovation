"""Owned benchmark bindings; no import or mutation of the other goal's harness."""
import ctypes
import os
from pathlib import Path
import subprocess
from types import SimpleNamespace
import httpx
from console_control_v5 import interrupt_owned_console

OUT = Path(__file__).resolve().parents[1]
ROOT = OUT / 'source'
MODEL = 'test-retrieval-opt'
KEY = 'sk-opt-test-main'
BASE = 'http://127.0.0.1:38090'
Q = 'http://127.0.0.1:38333'


def hidden_console():
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    info.wShowWindow = 0
    return dict(creationflags=subprocess.CREATE_NEW_CONSOLE, startupinfo=info)


owned = SimpleNamespace(hidden_console=hidden_console, interrupt_owned_console=interrupt_owned_console)


def count(collection):
    with httpx.Client(trust_env=False, timeout=120) as client:
        r = client.post(Q+f'/collections/{collection}/points/count', json={'exact': True})
        r.raise_for_status()
        return r.json()['result']['count']
