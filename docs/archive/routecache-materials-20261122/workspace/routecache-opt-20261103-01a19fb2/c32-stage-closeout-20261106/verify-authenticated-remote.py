"""Read authorized repository metadata/documents; never persist credentials."""
from pathlib import Path
import base64, hashlib, importlib.util, json, os, subprocess, urllib.request

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('_closeout_docs',HERE/'prepare_closeout.py')
prep=importlib.util.module_from_spec(spec);spec.loader.exec_module(prep)


def credential(repo,remote):
    env=dict(os.environ,GIT_TERMINAL_PROMPT='0',GCM_INTERACTIVE='never')
    process=subprocess.run(['git','-C',str(repo),'credential','fill'],
        input=f'protocol=https\nhost=github.com\npath={remote}.git\n\n',
        capture_output=True,text=True,encoding='utf-8',env=env,timeout=15)
    # Credential stdout/stderr and headers must never be logged or persisted.
    if process.returncode:
        return None
    values=dict(line.split('=',1) for line in process.stdout.splitlines() if '=' in line)
    return values.get('password')


def api(path,token):
    request=urllib.request.Request('https://api.github.com/'+path,headers={
        'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json',
        'User-Agent':'RouteCache-document-verification','X-GitHub-Api-Version':'2022-11-28'})
    with urllib.request.urlopen(request,timeout=25) as response:
        data=response.read(512*1024+1)
        assert len(data)<=512*1024,'Metadata byte cap'
        return json.loads(data),response.status


def main():
    pushed=prep.read(HERE/'git-push-receipt.json');results=[]
    for index,(repo,remote,branch) in enumerate(prep.REPOS):
        expected=pushed['repositories'][index]
        assert expected['repository']==remote
        commit=expected['commit']
        tree_checks=[]
        # Fresh authenticated fetch has already updated each origin branch.
        assert prep.git(repo,'rev-parse',f'origin/{branch}')==commit
        for file in expected['files']:
            content=subprocess.run(['git','-C',str(repo),'show',f"origin/{branch}:{file['repository_path']}"],
                                   check=True,capture_output=True).stdout
            assert len(content)==file['bytes'] and hashlib.sha256(content).hexdigest()==file['sha256']
            tree_checks.append(dict(repository_path=file['repository_path'],bytes=len(content),
                                    sha256=file['sha256'],authenticated_git_match=True))
        row=dict(repository=remote,branch=branch,commit=commit,authenticated_git_passed=True,
                 git_file_checks=tree_checks,anonymous_HTTP_result='404_PRESERVED_SEPARATELY',API_checks=[])
        token=credential(repo,remote)
        if token:
            try:
                metadata,status=api('repos/'+remote,token)
                row.update(API_status=status,visibility=metadata.get('visibility'),private=metadata.get('private'))
                actual,status=api(f'repos/{remote}/git/commits/{commit}',token)
                assert actual['sha']==commit
                row['authenticated_commit_API_status']=status
                row['authenticated_commit_URL']=actual.get('html_url')
                for file in expected['files']:
                    value,status=api(f"repos/{remote}/contents/{file['repository_path']}?ref={commit}",token)
                    assert value['encoding']=='base64'
                    content=base64.b64decode(value['content'])
                    matches=len(content)==file['bytes'] and hashlib.sha256(content).hexdigest()==file['sha256']
                    assert matches,'Authenticated remote document differs'
                    row['API_checks'].append(dict(repository_path=file['repository_path'],status=status,
                        bytes=len(content),sha256=file['sha256'],exact_bytes_match=matches,html_url=value.get('html_url')))
                row['authenticated_API_passed']=True
            except Exception as error:
                row.update(authenticated_API_passed=False,API_error=type(error).__name__,
                           API_HTTP_status=getattr(error,'code',None))
            finally:
                token=None
        else:
            row.update(authenticated_API_passed=False,API_status='NO_NONINTERACTIVE_CREDENTIAL_AVAILABLE',visibility='UNKNOWN')
        row['passed']=row['authenticated_git_passed'] and row.get('authenticated_API_passed',False)
        results.append(row)
    value=dict(passed=all(row['passed'] for row in results),repositories=results,
               credential_values_persisted=False,services_started=0,new_charge_seconds=0,new_reserved_seconds=0)
    prep.write_json(HERE/'authenticated-remote-verification.json',value)
    print(json.dumps(value,ensure_ascii=False))
    return 0 if value['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
