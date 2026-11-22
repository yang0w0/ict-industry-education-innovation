"""Continue this task after the supplemental run, then verify and render."""
import json,os,subprocess,sys,time
from pathlib import Path
from prepare import R

def run(name):
    result=subprocess.run([sys.executable,str(R/name)],cwd=R,env=dict(os.environ,PYTHONUTF8='1',PYTHONIOENCODING='utf-8'))
    if result.returncode:raise SystemExit(result.returncode)

def main():
    deadline=time.monotonic()+420
    while not (R/'supplement-closed.json').exists():
        if time.monotonic()>deadline:raise TimeoutError('supplement did not finish')
        time.sleep(1)
    assert json.loads((R/'supplement-closed.json').read_text('utf-8'))['all_ports_free']
    for name in ['diagnostics.py','analyze.py','analyze_diagnostics.py','report.py','verify.py']:run(name)

if __name__=='__main__':main()
