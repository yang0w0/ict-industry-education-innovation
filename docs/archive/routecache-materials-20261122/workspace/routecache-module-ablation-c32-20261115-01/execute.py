"""Run the frozen primary sequence and independent phase diagnostics to closure."""
import os,subprocess,sys,time
from prepare import R,save

def main():
    started=time.monotonic();events=[]
    for name in ['run.py','diagnostics.py','analyze.py','analyze_diagnostics.py','analyze_routing.py','report.py','verify.py']:
        t=time.monotonic()
        result=subprocess.run([sys.executable,str(R/name)],cwd=R,env=dict(os.environ,PYTHONUTF8='1',PYTHONIOENCODING='utf-8'))
        events.append(dict(script=name,seconds=time.monotonic()-t,exit_code=result.returncode))
        save('execution.json',dict(elapsed_seconds=time.monotonic()-started,stages=events))
        if result.returncode:raise SystemExit(result.returncode)

if __name__=='__main__':main()
