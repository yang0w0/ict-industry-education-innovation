"""Prepare private sealed copies and bindings. Offline only; does not compile."""
import shutil
import sys
import zipfile
from common import ROOT, digest, read, save, verify_seal
from runner import bind
from types import SimpleNamespace

def main():
    verify_seal()
    cache=ROOT.parents[1]/'l3-lifecycle-goal-20261113-01'
    export=read(cache/'handoff/v7-functional-gate-repro-02/EXPORT.json')
    source=cache/'handoff/v7-functional-gate-repro-02/source.zip'
    binary=cache/'qualified/v7-functional-gate/gateway.exe'
    assert digest(source.read_bytes())==export['candidate_source_zip_sha256']
    assert digest(binary.read_bytes())==export['candidate_binary_sha256']
    folder=ROOT/'source-gate';folder.mkdir(exist_ok=True)
    src=folder/'source'
    if not src.exists():
        src.mkdir()
        with zipfile.ZipFile(source) as archive:
            for member in archive.infolist():
                target=(src/member.filename).resolve()
                if not target.is_relative_to(src.resolve()) or member.filename.startswith(('/', '\\')):
                    raise ValueError('unsafe archive path')
            archive.extractall(src)
    qualification=read(cache/'qualified/v7-functional-gate/QUALIFIED.json')
    expected=qualification['source_sha256']
    for relative,sha in expected.items():
        assert digest((src/relative).read_bytes())==sha,relative
    assert len(expected)==829
    test=src/'internal/cache/zz_independent_sealed_holdout_test.go'
    shutil.copyfile(ROOT/'source_gate_test.go',test)
    save(folder/'SOURCE-v4.json',dict(source_zip_sha256=digest(source.read_bytes()),source_files_verified=len(expected),
        production_unchanged=True,added_evaluator_test_sha256=digest(test.read_bytes())))
    for name,enabled in [('functional4-G0',False),('functional4-v7-guard',True)]:
        path=folder/(name+'.json')
        save(path,dict(AnswerGuard=enabled,ScoreThreshold=.7,ScoreMargin=.06,ExpectedQueries=576,
            scope='SOURCE_FUNCTIONAL_ONLY',builder_sha256=digest((ROOT/'source_gate_test.go').read_bytes()),
            dependencies='one isolated private seed; controlled embed/rerank; memory vector store; no reviewer, no origin',
            full_configuration='Exact native Options builder is frozen by builder_sha256; effective options also recorded at runtime. Not a full gateway config nomination.'))
        bind(SimpleNamespace(name=name,source=str(source),binary=str(binary),config=str(path),
            expected_source=export['candidate_source_zip_sha256'],expected_binary=export['candidate_binary_sha256'],
            kind='source_functional',version='v7-functional-gate',nomination='Evaluator-owned interface comparison, not final owner nomination'))

if __name__=='__main__':main()
