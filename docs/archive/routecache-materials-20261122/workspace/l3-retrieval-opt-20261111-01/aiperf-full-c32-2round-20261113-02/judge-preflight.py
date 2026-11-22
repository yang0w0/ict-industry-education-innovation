"""Own a fresh judge, GET health/status only, then close with exact console signal."""
import sys
import traceback
import run


def main():
    a=run.a
    if a.sha(run.JUDGE)!=a.sha(run.ORIGINAL_JUDGE):raise ValueError('judge bytes differ from sealed EDU script')
    if (run.RUN/'judge-preflight').exists() or (run.RUN/'judge-preflight-validation.json').exists():
        raise FileExistsError('retain preflight evidence; a fresh attempt directory is required')
    command=[sys.executable,'-B','-u',str(run.JUDGE),'--host','127.0.0.1','--port','29115','--output',str(run.RUN/'judge-preflight')]
    process=log=None
    receipt=dict(all_checks_pass=False,judge_sha256=a.sha(run.JUDGE),original_judge_sha256=a.sha(run.ORIGINAL_JUDGE),
         command=command,decision_requests_sent=0,main_judge_directory_created=False)
    try:
        process,log=run.start_owned('judge-preflight',command,'http://127.0.0.1:29115/health',[29115])
        status=run.judge_status();run.save('judge-preflight-status.json',status)
        if status['received']!=0 or status['completed']!=0 or status['inflight']!=0:raise RuntimeError('preflight consumed a decision')
        receipt['health_and_status_pass']=True
    except BaseException as error:
        receipt.update(error=str(error),traceback=traceback.format_exc());raise
    finally:
        if process is not None:
            closed_path=run.RUN/'judge-preflight-closed.json'
            a.close_owned(process,log,closed_path)
            closed=a.read(closed_path);judge=a.read(run.RUN/'judge-preflight/closed.json')
            receipt.update(process_close=closed,judge_close=judge,
                 main_judge_directory_created=(run.RUN/'judge').exists())
            receipt['all_checks_pass']=bool(receipt.get('health_and_status_pass')) and not closed['forced'] and closed['exit_code']==0 and judge['all_checks_pass'] is True and judge['counters']['received']==0 and judge['counters']['completed']==0 and not (run.RUN/'judge').exists()
        run.save('judge-preflight-validation.json',receipt)
    if not receipt['all_checks_pass']:raise RuntimeError('judge preflight failed; retain all receipts')
    print('Judge health/status/owned close PASS; 0 decision requests; main judge phase remains fresh.')


if __name__=='__main__':main()
