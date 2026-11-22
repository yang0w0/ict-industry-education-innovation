"""Static documentation/link/scope validation only; no runtime or tests."""
from pathlib import Path
import hashlib, importlib.util, json, re, subprocess
from urllib.parse import unquote, urlsplit

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('_closeout_docs',HERE/'prepare_closeout.py')
prep=importlib.util.module_from_spec(spec);spec.loader.exec_module(prep)


def main():
    receipts=[]
    for repo,remote,branch in prep.REPOS:
        changed=prep.git(repo,'diff','--name-only').splitlines()
        new=prep.git(repo,'ls-files','--others','--exclude-standard').splitlines()
        assert set(changed+new)==set(prep.ALLOWLIST),(changed,new)
        assert not prep.git(repo,'diff','--cached','--name-only'),'Unexpected pre-existing staged changes'
        diff=subprocess.run(['git','-C',str(repo),'diff','--check'],capture_output=True,text=True,encoding='utf-8')
        assert diff.returncode==0,diff.stdout+diff.stderr
        links=[]
        for name in ('README.md',prep.STAGE):
            path=repo/name;text=path.read_text(encoding='utf-8')
            # Existing structurecheck separately validates anchors and repository structure.
            for match in re.finditer(r'(?<!!)\[[^\]\n]*\]\(([^)\n]+)\)',text):
                destination=match.group(1).strip().split(' "')[0].strip('<>')
                if urlsplit(destination).scheme or destination.startswith('#'):continue
                relative=unquote(urlsplit(destination).path)
                target=(path.parent/relative).resolve()
                assert target.is_relative_to(repo.resolve()),(name,destination)
                assert target.exists(),(name,destination)
                links.append(dict(from_file=name,destination=destination))
        for name in prep.ALLOWLIST:
            text=(repo/name).read_text(encoding='utf-8')
            assert not re.search(r'\b[A-Za-z]:[\\/]',text),(name,'Machine path in published document')
            if name!='README.md':
                assert (repo/name).stat().st_size<=64*1024,(name,'Unexpectedly large new evidence file')
                assert all(line.rstrip()==line for line in text.splitlines()),(name,'Trailing whitespace')
        index=prep.read(repo/prep.INDEX)
        local=prep.read(repo/prep.LOCATORS)
        assert len(local['archives'])==23 and [row['rank'] for row in local['archives']]==list(range(1,24))
        assert index['default_baseline']=='B24' and index['online_epochs']=='UNVERIFIED_NOT_DEFAULT'
        assert index['real_diagnostic']=='FAIL' and index['ABBA']=='NOT_RUN' and index['execution_decision']=='NO_GO'
        assert index['budget']['charged_seconds']==64912 and index['budget']['unreserved_seconds']==5848
        assert index['local_materials_index']['sha256']==prep.ident(repo/prep.LOCATORS)['sha256']
        for row in index['public_repository_evidence']:
            actual=prep.ident(repo/row['repository_path'])
            assert all(actual[key]==row[key] for key in ('bytes','sha256')),row
        rows=[dict(repository_path=name,**{key:value for key,value in prep.ident(repo/name).items() if key!='path'})
              for name in prep.ALLOWLIST]
        receipts.append(dict(repository=remote,branch=branch,base=prep.git(repo,'rev-parse','HEAD'),
            allowlist=list(prep.ALLOWLIST),files=rows,relative_links_checked=len(links),
            public_evidence_checked=len(index['public_repository_evidence']),archive_locators=23,
            links=links,diff_check='PASS',machine_paths_in_public_docs=0,
            candidate_or_control_source_staged=False,raw_payloads_included=False))
    prep.write_json(HERE/'precommit-manifest.json',dict(passed=True,repositories=receipts,
        new_charge_seconds=0,new_reserved_seconds=0,services_started=0,legacy_tests_rerun=0))
    print(json.dumps(dict(passed=True,repositories=[{key:value for key,value in row.items()
         if key not in ('links','files')} for row in receipts]),ensure_ascii=False))


if __name__=='__main__':main()
