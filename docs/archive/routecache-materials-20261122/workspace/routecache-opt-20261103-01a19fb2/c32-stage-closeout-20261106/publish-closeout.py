"""Explicitly authorized, allowlisted documentation commits and normal pushes."""
from pathlib import Path
import importlib.util, json, subprocess

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('_closeout_docs',HERE/'prepare_closeout.py')
prep=importlib.util.module_from_spec(spec);spec.loader.exec_module(prep)


def main():
    manifest=prep.read(HERE/'precommit-manifest.json')
    assert manifest['passed']
    assert prep.read(HERE/'doc-review.json')['passed']
    expected_ledger=prep.read(HERE/'status-audit.json')['budget']['ledger']
    receipts=[]
    for index,(repo,remote,branch) in enumerate(prep.REPOS):
        output=HERE/f'push-{branch}.json'
        assert not output.exists(),'Refuse duplicate publication; inspect prior receipt'
        expected=manifest['repositories'][index]
        assert expected['repository']==remote and expected['branch']==branch
        assert prep.git(repo,'branch','--show-current')==branch
        assert prep.git(repo,'rev-parse','HEAD')==expected['base']
        assert prep.git(repo,'remote','get-url','origin')==f'https://github.com/{remote}.git'
        head=prep.git(repo,'ls-remote','--exit-code','origin',f'refs/heads/{branch}').split()[0]
        assert head==expected['base'],'Remote moved; preserve and reconcile before publishing'
        assert not prep.git(repo,'diff','--cached','--name-only'),'Preserve another staged change'
        ledger=prep.ident(expected_ledger['path'])
        assert all(ledger[key]==expected_ledger[key] for key in ('bytes','sha256'))
        for row in expected['files']:
            actual=prep.ident(repo/row['repository_path'])
            assert all(actual[key]==row[key] for key in ('bytes','sha256'))
        prep.git(repo,'add','--',*prep.ALLOWLIST)
        names=prep.git(repo,'diff','--cached','--name-only').splitlines()
        assert set(names)==set(prep.ALLOWLIST),names
        prep.git(repo,'diff','--cached','--check')
        summary=prep.git(repo,'diff','--cached','--stat')
        commit_log=prep.git(repo,'commit','-m','docs: close RouteCache stage with verified C32 scope')
        commit=prep.git(repo,'rev-parse','HEAD')
        assert prep.git(repo,'rev-parse','HEAD^')==expected['base']
        changed=prep.git(repo,'diff-tree','--no-commit-id','--name-only','-r',commit).splitlines()
        assert set(changed)==set(prep.ALLOWLIST)
        committed=HERE/f'commit-{branch}.json'
        prep.write_json(committed,dict(repository=remote,branch=branch,commit=commit,parent=expected['base'],
            committed_files=changed,diff_stat=summary,commit_log=commit_log,pushed=False,
            commit_url=f'https://github.com/{remote}/commit/{commit}'))
        pushed=subprocess.run(['git','-C',str(repo),'push','origin',f'HEAD:refs/heads/{branch}'],
                              capture_output=True,text=True,encoding='utf-8')
        with (HERE/f'push-{branch}.log').open('x',encoding='utf-8') as stream:
            stream.write(pushed.stdout+pushed.stderr)
        assert pushed.returncode==0,dict(repository=remote,commit=commit,push_failed=True)
        remote_head=prep.git(repo,'ls-remote','--exit-code','origin',f'refs/heads/{branch}').split()[0]
        assert remote_head==commit,'Remote head changed; inspect actual remote state'
        assert not prep.git(repo,'status','--porcelain'),'Unexpected remaining delivery worktree change'
        row=dict(repository=remote,branch=branch,parent=expected['base'],commit=commit,remote_head=remote_head,
            commit_url=f'https://github.com/{remote}/commit/{commit}',pushed=True,force_push=False,
            worktree_clean=True,changed_files=changed,diff_stat=summary,
            source_or_runtime_changed=False,files=expected['files'],new_charge_seconds=0,new_reserved_seconds=0)
        prep.write_json(output,row);receipts.append(row)
        print(json.dumps({key:value for key,value in row.items() if key not in ('files','diff_stat')},ensure_ascii=False),flush=True)
    prep.write_json(HERE/'git-push-receipt.json',dict(passed=True,repositories=receipts,new_charge_seconds=0,new_reserved_seconds=0))


if __name__=='__main__':main()
