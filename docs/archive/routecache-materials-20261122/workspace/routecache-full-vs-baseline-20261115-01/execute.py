import os,subprocess,sys,time
from prepare import R,save

def main():
    t=time.monotonic();stages=[]
    for name in ['run.py','analyze.py','report.py','verify.py']:
        start=time.monotonic()
        p=subprocess.run([sys.executable,str(R/name)],cwd=R,env=dict(os.environ,PYTHONUTF8='1',PYTHONIOENCODING='utf-8'))
        stages.append(dict(script=name,seconds=time.monotonic()-start,exit_code=p.returncode))
        save('execution.json',dict(stages=stages,elapsed_seconds=time.monotonic()-t))
        if p.returncode:raise SystemExit(p.returncode)

if __name__=='__main__':main()
