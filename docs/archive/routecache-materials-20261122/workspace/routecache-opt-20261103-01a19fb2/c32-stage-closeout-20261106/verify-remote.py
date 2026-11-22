"""Verify already-pushed commit URLs and exact small documentation bytes."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib, importlib.util, json, urllib.request

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('_closeout_docs',HERE/'prepare_closeout.py')
prep=importlib.util.module_from_spec(spec);spec.loader.exec_module(prep)


def fetch(job):
    request=urllib.request.Request(job['url'],method=job['method'],headers={'User-Agent':'RouteCache-document-verification'})
    try:
        with urllib.request.urlopen(request,timeout=25) as response:
            raw=response.read(256*1024+1) if job['method']=='GET' else b''
            assert len(raw)<=256*1024,'Document byte cap'
            row=dict(**job,status=response.status,final_url=response.url)
            if job['method']=='GET':
                row.update(actual_bytes=len(raw),actual_sha256=hashlib.sha256(raw).hexdigest())
                row['exact_bytes_match']=row['actual_bytes']==job['expected_bytes'] and row['actual_sha256']==job['expected_sha256']
            row['passed']=response.status==200 and row.get('exact_bytes_match',True)
            return row
    except Exception as error:
        return dict(**job,passed=False,error=repr(error))


def main():
    receipt=prep.read(HERE/'git-push-receipt.json');assert receipt['passed']
    jobs=[]
    for row in receipt['repositories']:
        jobs.append(dict(repository=row['repository'],method='HEAD',url=row['commit_url']))
        for file in row['files']:
            jobs.append(dict(repository=row['repository'],method='GET',
                url=f"https://raw.githubusercontent.com/{row['repository']}/{row['commit']}/{file['repository_path']}",
                expected_bytes=file['bytes'],expected_sha256=file['sha256']))
    with ThreadPoolExecutor(max_workers=5) as pool:
        results=list(pool.map(fetch,jobs))
    value=dict(passed=all(row['passed'] for row in results),requests=len(results),results=results,
        retries=0,services_started=0,new_charge_seconds=0,new_reserved_seconds=0)
    prep.write_json(HERE/'remote-verification.json',value)
    print(json.dumps(value,ensure_ascii=False))
    return 0 if value['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
