"""Registered go -exec helper: retain/hash the fresh binary before its only run."""
from pathlib import Path
import os,shutil,subprocess,sys,time
from prepare import ROOT,read,sha,save

def run_test_binary(argv,timeout=95):
    # Explicit handles connect the real child to Go's native JSON converter
    # when Windows CREATE_NO_WINDOW suppresses console handle inheritance.
    return subprocess.run(argv,stdout=sys.stdout,stderr=sys.stderr,timeout=timeout,creationflags=subprocess.CREATE_NO_WINDOW)

def main():
    request=read(ROOT/'MACHINE-REQUEST-CROSS.json');out=ROOT/'runs/cross-01'
    assert os.environ['RC_ORD_CANDIDATE_MANIFEST_SHA256']==request['product_source_map_sha256']
    assert os.environ['RC_ORD_FIXTURE_MANIFEST_SHA256']==request['composition_sha256']==sha(ROOT/'COMPOSITION.json')
    original=Path(sys.argv[1]).resolve();args=sys.argv[2:]
    assert original.is_relative_to((ROOT/'runtime/gotmp').resolve()),'unexpected Go test binary origin'
    assert original.is_file()
    with original.open('rb') as header:assert header.read(2)==b'MZ'
    assert '-test.run=^TestJointCapacityOrdinaryDoCleanup$' in args
    assert '-test.count=1' in args and '-test.v=test2json' in args
    assert any(a in ['-test.timeout=1m30s','-test.timeout=90s'] for a in args)
    assert all(a.startswith('-test.') for a in args),'unexpected wrapper argv'
    assert not any(a.startswith(('-test.bench','-test.fuzz','-test.shuffle')) for a in args)
    marker=out/'BINARY-WRAPPER-SINGLE-USE.json'
    with marker.open('x',encoding='utf-8') as f:f.write('{"single_use":true}')
    binary=ROOT/'bin/api-cross.test.exe'
    with original.open('rb') as source,binary.open('xb') as dest:shutil.copyfileobj(source,dest)
    assert sha(binary)==sha(original)
    go=request['go_executable'];assert sha(go)==request['toolchain_pins'][go]
    info_argv=[go,'version','-m',str(binary)];start=time.time()
    with (out/'TEST-BINARY-BUILDINFO.stdout.log').open('xb') as stdout,(out/'TEST-BINARY-BUILDINFO.stderr.log').open('xb') as stderr:
        info=subprocess.run(info_argv,stdout=stdout,stderr=stderr,timeout=15,creationflags=subprocess.CREATE_NO_WINDOW)
    assert info.returncode==0,'test binary buildinfo failed'
    receipt={'state':'FRESH_NATIVE_TEST_BINARY_RETAINED_BEFORE_EXECUTION','source_identity':read(ROOT/'SOURCE-IDENTITY.json'),
      'composition_sha256':sha(ROOT/'COMPOSITION.json'),'wrapper_sha256':sha(Path(__file__)),
      'original_Go_built_path':str(original),'private_binary':str(binary),'binary_sha256':sha(binary),
      'buildinfo_argv':info_argv,'buildinfo_exit_code':info.returncode,'buildinfo_started_unix':start,'buildinfo_ended_unix':time.time(),
      'buildinfo_stdout_sha256':sha(out/'TEST-BINARY-BUILDINFO.stdout.log'),'actual_test_argv':[str(binary),*args],
      'product_manifest_sha256':os.environ['RC_ORD_CANDIDATE_MANIFEST_SHA256'],'fixture_manifest_sha256':os.environ['RC_ORD_FIXTURE_MANIFEST_SHA256']}
    save(out/'TEST-BINARY-RECEIPT.json',receipt)
    start=time.time()
    result=run_test_binary([str(binary),*args],timeout=95)
    save(out/'TEST-BINARY-EXIT.json',{'actual_exit_code':result.returncode,'started_unix':start,'ended_unix':time.time(),'binary_sha256_after':sha(binary)})
    assert sha(binary)==receipt['binary_sha256'],'binary changed across actual test'
    return result.returncode
if __name__=='__main__':raise SystemExit(main())
