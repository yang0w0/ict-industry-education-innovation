"""Offline preparation / separately admitted production build, never native load.

650MiB is an operational reserve, not an observed compiler peak. All new cache,
TEMP, executables and logs stay beneath this counted preparation directory.
The root must explicitly admit execute; this module starts nothing on import.
"""
from pathlib import Path
import argparse
import contextlib
import ctypes
from ctypes import wintypes
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import threading
import time
import psutil

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
BASE = HERE.parent.parent
sys.path.insert(0, str(BASE))
import admission
import archive_replace
import storage_inventory as storage

SCOPE = 'DG22_existing_parser_overlay_production_build_v1'
ACTION = HERE/'controlled-build-01'
BUILDS = HERE/'builds'
PARSER = BASE/'dg22-cache-c30-followup-20261105/parser'
GO = BASE.parent/'tools/go127/bin/go.exe'
SOURCE_SEAL = BASE/'scheduler-followup-20261105/native-dg22/source-candidate.json'
SOURCE = Path(json.loads(SOURCE_SEAL.read_text('utf-8'))['source_root'])
MIB = 1024**2
RESERVE = 650*MIB
SCRATCH_CAP = 512*MIB
BINARY_CAP = 80*MIB
METADATA_CAP = 58*MIB
CONTROL_STOP = 600*MIB
EXPECTED_O = '8337d4dfa68ab23ee6bac1430409fa35c4d10c7c7aa32743a36155496aae09e2'
PATCH = {'semantic_question_fact.go': '2538ca9797adfabf4daf3be970c7ded2e02059a630a8f857fa3640ca1e335c9a',
         'semantic_embedding_question.go': 'ccc83befea432909f6492da9dd3b7a59c66ef6cc39d6ec6a3e271c68e5a011b9'}
ORIGINAL = {'semantic_question_fact.go': 'e3cd438fedc3221d2bfbbfd4b163d4d501becd9efa2af7bae787b1ac84361a9c',
            'semantic_embedding_question.go': '548d747fffbf3231551138a469d35e5ca5f98d3d585191a592c590cb768eaa77'}


def read(path):
    return json.loads(Path(path).read_text('utf-8'))


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def save(path, value):
    data = (json.dumps(value, ensure_ascii=False, indent=2)+'\n').encode('utf-8')
    if len(data) > 8*MIB:
        raise RuntimeError('Single build metadata exceeds reserved bound')
    with Path(path).open('xb') as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def identity(path):
    path = Path(path)
    value = path.stat(follow_symlinks=False)
    if getattr(value, 'st_file_attributes', 0)&0x400:
        raise RuntimeError('Reparse build input/output: '+str(path))
    return {'path': str(path), 'bytes': value.st_size, 'physical_id': [value.st_dev, value.st_ino],
            'mtime_ns': value.st_mtime_ns, 'links': value.st_nlink}


def binding(path):
    return dict(identity(path), sha256=sha(path))


def capture(argv, *, cwd=SOURCE):
    return subprocess.run([str(v) for v in argv], cwd=cwd, check=True, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, encoding='utf-8',
                          env={**os.environ, 'GIT_OPTIONAL_LOCKS': '0'}).stdout


def source_state():
    paths = sorted(p for p in SOURCE.rglob('*.go') if not p.name.endswith('_test.go') and '.git' not in p.parts)
    paths += [SOURCE/'go.mod', SOURCE/'go.sum']
    paths += [p for name in ('go.work', 'go.work.sum') if (p := SOURCE/name).exists()]
    files = {str(p): sha(p) for p in paths}
    return {'source_root': str(SOURCE), 'production_go_and_module_files': files,
            'HEAD': capture(['git', 'rev-parse', 'HEAD']).strip(),
            'status_porcelain': capture(['git', 'status', '--porcelain=v1', '--untracked-files=all']),
            'tracked_diff_sha256': hashlib.sha256(capture(['git', 'diff', '--no-ext-diff', '--binary', 'HEAD']).encode()).hexdigest()}


def inspect(output):
    output=Path(output).resolve()
    if output.parent!=HERE.resolve():raise ValueError('Input manifest must remain in prepare')
    if output.exists():
        raise FileExistsError('Do not overwrite a sealed input proposal')
    envkeys = ['GOROOT','GOMODCACHE','GOPATH','GOVERSION','GOOS','GOARCH','GOAMD64','GOEXPERIMENT','GOFLAGS','GOENV','GOWORK','GOTOOLCHAIN']
    environment = json.loads(capture([GO, 'env', '-json', *envkeys]))
    if environment['GOVERSION'] != 'go1.27.1' or environment['GOOS'] != 'windows' or environment['GOARCH'] != 'amd64':
        raise RuntimeError('Frozen compiler target changed')
    if environment['GOFLAGS'] or environment['GOWORK'] or environment['GOEXPERIMENT']:
        raise RuntimeError('Unexpected ambient GOFLAGS/workspace; review before building')
    overlays = {}
    for variant, directory, expected in [('O','original',ORIGINAL),('P','patched',PATCH)]:
        mapping = {}
        for name, digest in expected.items():
            original, replacement = SOURCE/'internal/cache'/name, PARSER/directory/name
            if sha(replacement) != digest or sha(original) != ORIGINAL[name]:
                raise RuntimeError('Only the already validated original/patch bytes may build')
            mapping[str(original)] = str(replacement)
        assert len(mapping) == 2 and all(not Path(v).name.endswith('_test.go') for v in mapping)
        path = HERE/f'production-overlay-{variant}.json'
        if path.exists():
            if read(path)!={'Replace':mapping}:raise RuntimeError('Existing production mapping changed')
        else:save(path, {'Replace': mapping})
        overlays[variant] = binding(path)
    goroot = Path(environment['GOROOT'])
    tools = [GO, *sorted((goroot/'pkg/tool/windows_amd64').glob('*.exe'))]
    # Capture all potentially selected standard-library production inputs too.
    tools += sorted(p for p in (goroot/'src').rglob('*') if p.is_file() and p.suffix in ('.go','.s','.h','.syso') and not p.name.endswith('_test.go'))
    manifest = {'schema':'DG22_existing_parser_production_build_inputs_v1', 'at_utc':storage.utc(),
      'source': source_state(), 'environment_observed': environment,
      'compiler_and_standard_library_sha256': {str(p): sha(p) for p in tools},
      'source_seal': binding(SOURCE_SEAL), 'overlays': overlays,
      'overlay_replacement_sha256': {str(PARSER/d/name): digest for d, expected in [('original',ORIGINAL),('patched',PATCH)] for name,digest in expected.items()},
      'expected_original_gateway_sha256': EXPECTED_O,
      'original_binary_metadata': {'binary':binding(BASE/'scheduler-followup-20261105/native-dg22/gateway-dg22.exe'),
           'go_version_m':capture([GO,'version','-m',BASE/'scheduler-followup-20261105/native-dg22/gateway-dg22.exe']),
           'go_tool_buildid_not_invoked':'go tool initializes a temporary work directory even for buildid; optional diagnostic omitted before build admission'},
      'output_paths': {variant: str(BUILDS/f'gateway-{variant}.exe') for variant in ('O','P')},
      'resource_policy': {'reserve_bytes':RESERVE,'scratch_cap_bytes':SCRATCH_CAP,'binary_cap_bytes':BINARY_CAP,
        'metadata_cap_bytes':METADATA_CAP,'stop_early_at_action_bytes':CONTROL_STOP,
        'forecasts_are_operational_bounds_not_measured_peaks':True,
        'native_forecast_not_concurrent':True, 'all_new_artifacts_beneath_counted_prepare':True},
      'module_cache_policy':'Use existing GOMODCACHE with -mod=readonly/GOPROXY=off/GOSUMDB=off; compare every preexisting path identity and reject additions/changes; no downloaded modules.',
      'production_build_flags':['build','-trimpath','-buildvcs=true','-p','4','-mod=readonly'],
      'script':binding(Path(__file__)), 'expected_O_mismatch_is_fatal':True,
      'state':'PREPARED_NOT_BUILT_NO_SERVICES_NO_CHARGE'}
    save(output, manifest)
    print(json.dumps({'inputs':str(output),'sha256':sha(output),
                      'production_files':len(manifest['source']['production_go_and_module_files']),
                      'compiler_stdlib_files':len(manifest['compiler_and_standard_library_sha256']),
                      'reserve_bytes':RESERVE,'built':False}))


def tree(path):
    return {str(p): identity(p) for p in sorted(Path(path).rglob('*')) if p.is_file()}


def unchanged_files(rows):
    for path, value in rows.items():
        if identity(path) != value:
            raise RuntimeError('Existing module-cache identity changed: '+path)


def precise_kill(owned):
    errors = []
    for pid, creation in reversed(list(owned.items())):
        try:
            process = psutil.Process(pid)
            if abs(process.create_time()-creation) < .001:
                process.kill()
                process.wait(timeout=10)
        except psutil.NoSuchProcess:
            pass
        except psutil.Error as error:
            errors.append({'pid':pid,'create_time':creation,'error':repr(error)})
    return errors


class Monitor:
    def __init__(self, baseline):
        self.baseline = baseline
        self.begin = time.monotonic()
        self.peak = {'action_bytes':0,'scratch_bytes':0,'binary_bytes':0,'metadata_bytes':0}
        self.owned = {}
        self.samples = []
        sectors=ctypes.c_ulong();sector_bytes=ctypes.c_ulong();free=ctypes.c_ulong();total=ctypes.c_ulong()
        disk=ctypes.WinDLL('kernel32',use_last_error=True).GetDiskFreeSpaceW
        disk.argtypes=[wintypes.LPCWSTR]+[ctypes.POINTER(wintypes.DWORD)]*4
        disk.restype=wintypes.BOOL
        if not disk(str(BASE.anchor),ctypes.byref(sectors),ctypes.byref(sector_bytes),ctypes.byref(free),ctypes.byref(total)):
            raise ctypes.WinError(ctypes.get_last_error())
        self.allocation_unit=sectors.value*sector_bytes.value
    def sample(self):
        def snapshot(root):
            rows=[]
            for path in root.rglob('*'):
                try:
                    if path.is_file():rows.append((path,path.stat().st_size))
                except FileNotFoundError:pass  # compiler-owned temporary removal
            return rows
        paths = snapshot(ACTION)
        binary_paths = snapshot(BUILDS)
        scratch = sum(size for p,size in paths if p.is_relative_to(ACTION/'scratch'))
        metadata = sum(size for p,size in paths if not p.is_relative_to(ACTION/'scratch'))
        binaries = sum(size for p,size in binary_paths)
        # New cache/temp normally contain no aliases. Allocation rounding is
        # included conservatively for every file rather than only logical bytes.
        rounding = self.allocation_unit*(len(paths)+len(binary_paths))
        values = {'action_bytes':scratch+metadata+binaries+rounding,
                  'scratch_bytes':scratch+self.allocation_unit*sum(p.is_relative_to(ACTION/'scratch') for p,size in paths),
                  'binary_bytes':binaries+self.allocation_unit*len(binary_paths),
                  'metadata_bytes':metadata+self.allocation_unit*sum(not p.is_relative_to(ACTION/'scratch') for p,size in paths),
                  'available_memory_bytes':psutil.virtual_memory().available,
                  'disk_free_bytes':psutil.disk_usage(BASE.anchor).free,'elapsed_seconds':time.monotonic()-self.begin}
        for key in self.peak:
            self.peak[key] = max(self.peak[key], values[key])
        if not self.samples or values['elapsed_seconds']-self.samples[-1]['elapsed_seconds'] >= 1:
            self.samples.append(values)
        if (values['action_bytes'] >= CONTROL_STOP or values['scratch_bytes'] >= 480*MIB or
            values['binary_bytes'] > BINARY_CAP or values['metadata_bytes'] >= 26*MIB or
            values['available_memory_bytes'] < int(7.5*1024**3) or
            values['disk_free_bytes'] < 32*1024**3+64*MIB or values['elapsed_seconds'] > 900):
            raise RuntimeError('Build fail-stop threshold reached: '+repr(values))
        return values
    def run(self, argv, name, env, output):
        # Only this admitted subprocess tree may be cancelled. No service or
        # unrelated compiler/application process is ever touched.
        log = ACTION/(name+'.log')
        record = {'argv':[str(v) for v in argv],'cwd':str(SOURCE),'env':{k:env[k] for k in ('CGO_ENABLED','GOROOT','GOPATH','GOOS','GOARCH','GOAMD64','GOEXPERIMENT','GOFLAGS','GOWORK','GOCACHE','GOCACHEPROG','GOENV','GOTMPDIR','TMP','TEMP','APPDATA','LOCALAPPDATA','GOMODCACHE','GOPROXY','GOSUMDB','GOTOOLCHAIN')},'started_at_utc':storage.utc()}
        process=job=None
        try:
            process = subprocess.Popen(record['argv'], cwd=SOURCE, env=env, stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP|0x4)
            parent = psutil.Process(process.pid)
            self.owned[parent.pid] = parent.create_time()
            record.update(pid=parent.pid, create_time=self.owned[parent.pid])
            job=BuildJob(process)
            record['owned_job_kill_on_controller_handle_close']=True
            record['created_suspended_job_assigned_before_first_instruction']=True
            save(ACTION/(name+'-started.json'),record)
            job.resume(process)
        except BaseException as error:
            if job is not None:job.close()
            if process is not None:
                if process.poll() is None:process.kill()
                process.wait(timeout=10)
                for pipe in (process.stdout,process.stderr):
                    if pipe is not None:pipe.close()
            save(ACTION/(name+'-start-failure.json'),dict(record,failure=repr(error)))
            raise
        errors=[]
        def drain(source, destination):
            try:
                with destination.open('xb') as stream:
                    while data := source.read(65536):
                        if stream.tell()+len(data) > 16*MIB:
                            raise RuntimeError('Compiler output record budget exceeded')
                        stream.write(data)
            except BaseException as error:
                errors.append(repr(error))
            finally:source.close()
        threads=[threading.Thread(target=drain,args=(process.stdout,output),daemon=True),
                 threading.Thread(target=drain,args=(process.stderr,log),daemon=True)]
        for thread in threads:thread.start()
        try:
            while process.poll() is None:
                try:
                    for child in parent.children(recursive=True):
                        self.owned[child.pid]=child.create_time()
                except psutil.NoSuchProcess:pass
                if errors:raise RuntimeError('Compiler log recorder failed: '+repr(errors))
                self.sample()
                time.sleep(.1)
            for thread in threads:thread.join(timeout=10)
            if any(thread.is_alive() for thread in threads) or errors:
                raise RuntimeError('Compiler complete-output drain failed: '+repr(errors))
            self.sample()
            record.update(exit_code=process.returncode,finished_at_utc=storage.utc(),stdout=binding(output),stderr=binding(log))
            save(ACTION/(name+'-command.json'),record)
            if process.returncode:raise RuntimeError('Production compiler command failed: '+name)
            return record
        except BaseException:
            precise_kill(self.owned)
            for thread in threads:thread.join(timeout=10)
            raise
        finally:job.close()


class BuildJob:
    """OS-owned descendant lifetime; closing cannot target another process tree."""
    def __init__(self, process):
        class Basic(ctypes.Structure):
            _fields_=[('process_time',ctypes.c_int64),('job_time',ctypes.c_int64),('flags',wintypes.DWORD),
                      ('min_ws',ctypes.c_size_t),('max_ws',ctypes.c_size_t),('active_limit',wintypes.DWORD),
                      ('affinity',ctypes.c_size_t),('priority',wintypes.DWORD),('scheduling',wintypes.DWORD)]
        class Limits(ctypes.Structure):
            _fields_=[('basic',Basic),('io',ctypes.c_uint64*6),('process_memory',ctypes.c_size_t),
                      ('job_memory',ctypes.c_size_t),('peak_process',ctypes.c_size_t),('peak_job',ctypes.c_size_t)]
        self.kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        self.kernel.CreateJobObjectW.argtypes=[ctypes.c_void_p,wintypes.LPCWSTR]
        self.kernel.CreateJobObjectW.restype=wintypes.HANDLE
        self.kernel.SetInformationJobObject.argtypes=[wintypes.HANDLE,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD]
        self.kernel.AssignProcessToJobObject.argtypes=[wintypes.HANDLE,wintypes.HANDLE]
        self.kernel.CloseHandle.argtypes=[wintypes.HANDLE]
        self.handle=self.kernel.CreateJobObjectW(None,None)
        try:
            if not self.handle:raise ctypes.WinError(ctypes.get_last_error())
            limits=Limits();limits.basic.flags=0x2000
            if not self.kernel.SetInformationJobObject(self.handle,9,ctypes.byref(limits),ctypes.sizeof(limits)):
                raise ctypes.WinError(ctypes.get_last_error())
            if not self.kernel.AssignProcessToJobObject(self.handle,int(process._handle)):
                raise ctypes.WinError(ctypes.get_last_error())
        except BaseException:
            process.kill();process.wait(timeout=10)
            self.close()
            raise
    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle=None
    def resume(self,process):
        # Popen retains this exact process handle; PID reuse cannot redirect it.
        api=ctypes.WinDLL('ntdll')
        api.NtResumeProcess.argtypes=[wintypes.HANDLE]
        api.NtResumeProcess.restype=ctypes.c_long
        status=api.NtResumeProcess(int(process._handle))
        if status!=0:raise RuntimeError('Cannot resume owned suspended compiler: '+hex(status&0xffffffff))


def json_stream(path):
    value=Path(path).read_text('utf-8'); decoder=json.JSONDecoder(); result=[]; offset=0
    while offset < len(value):
        if value[offset].isspace():offset+=1;continue
        row,end=decoder.raw_decode(value,offset);result.append(row);offset=end
    return result


def package_inputs(packages):
    paths=set()
    for package in packages:
        directory=Path(package['Dir'])
        for field in ('GoFiles','CgoFiles','CFiles','CXXFiles','MFiles','HFiles','FFiles','SFiles','SwigFiles','SwigCXXFiles','SysoFiles','EmbedFiles'):
            paths.update(directory/name for name in package.get(field,[]))
        module=package.get('Module') or {}
        if module.get('GoMod'):paths.add(Path(module['GoMod']))
    return {str(path):sha(path) for path in sorted(paths)}


def verify_inputs(manifest):
    if manifest['script']['sha256']!=sha(Path(__file__)):raise RuntimeError('Build input manifest predates final builder revision')
    if manifest['production_build_flags']!=['build','-trimpath','-buildvcs=true','-p','4','-mod=readonly']:
        raise RuntimeError('Production flags changed')
    if manifest['expected_original_gateway_sha256']!=EXPECTED_O:raise RuntimeError('Original production binary expectation changed')
    for variant,directory,expected in [('O','original',ORIGINAL),('P','patched',PATCH)]:
        path=Path(manifest['overlays'][variant]['path'])
        mapping={str(SOURCE/'internal/cache'/name):str(PARSER/directory/name) for name in expected}
        if path!=HERE/f'production-overlay-{variant}.json' or read(path)!={'Replace':mapping}:
            raise RuntimeError('Production overlay must have exactly the two approved production mappings')
        for name,digest in expected.items():
            if sha(PARSER/directory/name)!=digest or sha(SOURCE/'internal/cache'/name)!=ORIGINAL[name]:
                raise RuntimeError('Production parser bytes differ from the existing validated patch/original')
    if source_state()!=manifest['source']:raise RuntimeError('Production source/VCS/module inputs drifted')
    for section in ('compiler_and_standard_library_sha256','overlay_replacement_sha256'):
        for path,digest in manifest[section].items():
            if sha(path)!=digest:raise RuntimeError('Frozen build input drifted: '+path)
    for row in manifest['overlays'].values():
        if sha(row['path'])!=row['sha256']:raise RuntimeError('Production overlay mapping changed')


def cleanup_scratch():
    root=(ACTION/'scratch').resolve(strict=True)
    assert root == (HERE/'controlled-build-01/scratch').resolve() and root.is_relative_to(HERE.resolve())
    paths=sorted(root.rglob('*'),key=lambda p:len(p.parts),reverse=True)
    records=[]
    # Materialize and validate all targets first; delete only explicitly
    # enumerated newly created regenerable scratch, never a historical path.
    for path in paths:
        if not path.resolve(strict=True).is_relative_to(root):raise RuntimeError('Scratch cleanup escaped owned root')
        if getattr(path.stat(follow_symlinks=False),'st_file_attributes',0)&0x400:raise RuntimeError('Scratch cleanup reparse')
        if path.is_file():
            if path.stat().st_nlink!=1:raise RuntimeError('Scratch cleanup unexpected alias')
            records.append(identity(path))
    save(ACTION/'scratch-cleanup-exact-files.json',{'root':str(root),'files':records})
    for path in paths:
        if path.is_file():path.unlink()
        elif path.is_dir():path.rmdir()
    root.rmdir()
    return {'regenerable_scratch_removed_only_after_success':True,'exact_file_count':len(records),
            'mapping':binding(ACTION/'scratch-cleanup-exact-files.json')}


def execute(authorization,inputs_manifest):
    import bench
    inputs_manifest=Path(inputs_manifest).resolve()
    if inputs_manifest.parent!=HERE.resolve():raise ValueError('Inputs manifest must remain in prepare')
    manifest=read(inputs_manifest); permit=read(authorization)
    if permit.get('scope')!=SCOPE or permit.get('root_admitted') is not True:
        raise RuntimeError('Concrete root build admission required')
    for key,path in [('build_script_sha256',Path(__file__)),('build_inputs_sha256',inputs_manifest)]:
        if permit.get(key)!=sha(path):raise RuntimeError('Build authorization binding mismatch: '+key)
    if permit.get('reserve_bytes')!=RESERVE or permit.get('no_native_load') is not True:
        raise RuntimeError('Build reserve/zero-load contract changed')
    if ACTION.exists() or BUILDS.exists():raise FileExistsError('Never retry an admitted build in place')
    verify_inputs(manifest)
    modulecache=Path(manifest['environment_observed']['GOMODCACHE']).resolve(strict=True)
    modules_before=tree(modulecache)
    with bench.dispatch_guard(SCOPE):
        conflicts=[p.info for p in psutil.process_iter(['pid','name']) if (p.info['name'] or '').lower() in {'go.exe','compile.exe','link.exe','aiperf.exe','qdrant.exe','llama-server.exe','gateway.exe','gateway-o.exe','gateway-p.exe','mock.exe'}]
        if conflicts:raise RuntimeError('Conflicting build/load/services: '+repr(conflicts))
        if bench.charged()!=permit['charged_before']:raise RuntimeError('Latest ledger changed; fresh admission required')
        memory=[]
        for i in range(7):
            value=psutil.virtual_memory().available;memory.append({'at_utc':storage.utc(),'available_bytes':value})
            if value<int(13.5*1024**3):raise RuntimeError('Build prestart13.5GiB stable gate denied')
            if i<6:time.sleep(5)
        roots=storage.frozen_roots(BASE/'constraints-audit.json')
        if SOURCE not in roots:roots.append(SOURCE)
        stock=storage.inventory(roots)
        if stock['errors']:raise RuntimeError('Build fresh inventory incomplete: '+repr(stock['errors']))
        verdict=admission.check(logical_bytes=stock['logical_bytes'],allocated_bytes=stock['allocated_bytes'],
            projected_bytes=RESERVE,available_memory_bytes=psutil.virtual_memory().available,
            free_disk_bytes=psutil.disk_usage(BASE.anchor).free,charged_seconds=bench.charged(),
            reserved_seconds=1000+14640+1000,candidate_slots_consumed=2,candidate_slot=3)
        if stock['errors'] or not verdict['admitted']:raise RuntimeError('Build aggregate admission denied: '+repr(verdict))
        ACTION.mkdir(); BUILDS.mkdir(); (ACTION/'scratch').mkdir()
        cache=ACTION/'scratch/cache'; temp=ACTION/'scratch/tmp'; cache.mkdir();temp.mkdir()
        appdata=ACTION/'scratch/appdata';localappdata=ACTION/'scratch/localappdata'
        (appdata/'go/telemetry').mkdir(parents=True);localappdata.mkdir()
        (appdata/'go/telemetry/mode').write_text('off\n','ascii')
        save(ACTION/'admission.json',{'inventory':stock,'verdict':verdict,'stable_memory':memory,'authorization':binding(authorization),'at_utc':storage.utc(),'forecast_bytes':RESERVE,'no_native_charge':True})
        env={**os.environ,'CGO_ENABLED':'0','GOCACHE':str(cache),'GOTMPDIR':str(temp),'TMP':str(temp),'TEMP':str(temp),
             'GOMODCACHE':str(modulecache),'GOPROXY':'off','GOSUMDB':'off','GOTOOLCHAIN':'local','GOFLAGS':'','GOWORK':'off',
             'GOROOT':manifest['environment_observed']['GOROOT'],'GOPATH':manifest['environment_observed']['GOPATH'],
             'GOOS':'windows','GOARCH':'amd64','GOAMD64':manifest['environment_observed']['GOAMD64'],'GOEXPERIMENT':'',
             'APPDATA':str(appdata),'LOCALAPPDATA':str(localappdata),'GOENV':'off','GOCACHEPROG':''}
        monitor=Monitor(stock); result={'schema':'DG22_parser_pair_production_build_receipt_v1','state':'failed','scope':SCOPE,
          'build_inputs':binding(inputs_manifest),'source_before':manifest['source'],'compiler':binding(GO),
          'builds':{},'no_native_requests':True,'charged_seconds':0}
        try:
            with contextlib.ExitStack() as held:
                for path in manifest['source']['production_go_and_module_files']:
                    held.enter_context(archive_replace.LockedFile(path))
                for path in manifest['overlay_replacement_sha256']:
                    held.enter_context(archive_replace.LockedFile(path))
                inputs={};package_commands={}
                for variant in ('O','P'):
                    stream=ACTION/f'dependency-inputs-{variant}.jsonstream'
                    package_commands[variant]=monitor.run([GO,'list','-mod=readonly','-overlay',HERE/f'production-overlay-{variant}.json','-deps','-json','./cmd/gateway'],'dependency-inputs-'+variant,env,stream)
                    inputs.update(package_inputs(json_stream(stream)))
                    if tree(modulecache)!=modules_before:raise RuntimeError('Read-only module-cache policy violated by dependency enumeration')
                for path in inputs:
                    held.enter_context(archive_replace.LockedFile(path))
                save(ACTION/'resolved-package-inputs.json',{'sha256':inputs,'package_commands':package_commands})
                for variant in ('O','P'):
                    output=BUILDS/f'gateway-{variant}.exe'
                    overlay=HERE/f'production-overlay-{variant}.json'
                    argv=[GO,*manifest['production_build_flags'],'-overlay',overlay,'-o',output,'./cmd/gateway']
                    command=monitor.run(argv,'build-'+variant,env,ACTION/f'build-{variant}.stdout.log')
                    binary=binding(output)
                    if binary['bytes']>40*MIB:raise RuntimeError('Single gateway exe exceeds admitted40MiB')
                    if variant=='O' and binary['sha256']!=EXPECTED_O:
                        result['original_mismatch_binary']=binary
                        raise RuntimeError('Original production rebuild differs from frozen8337; stop before P, inspect build metadata/VCS/toolchain')
                    if variant=='P' and binary['sha256']==EXPECTED_O:raise RuntimeError('Patch production binary unexpectedly equals original')
                    result['builds'][variant]={'path':str(output),'sha256':binary['sha256'],'bytes':binary['bytes'],
                       'build_exit_code':0,'overlay':binding(overlay),'command':command,
                       'source_inputs_sha256':sha(ACTION/'resolved-package-inputs.json')}
                verify_inputs(manifest)
                for path,digest in inputs.items():
                    if sha(path)!=digest:raise RuntimeError('Resolved production package input drifted: '+path)
                if tree(modulecache)!=modules_before:raise RuntimeError('Existing module-cache changed; preserve and stop')
            result.update(source_after=source_state(),module_cache_unchanged=True,
                          all_production_input_sha_before_after_equal=True)
            if permit.get('cleanup_owned_regenerable_scratch_after_success') is True:
                result['cleanup']=cleanup_scratch()
            if bench.charged()!=permit['charged_before']:raise RuntimeError('Ledger changed during offline build')
            result['state']='complete'
        except BaseException as error:
            result['state']='failed'
            result['failure']=repr(error)
            result['owned_stop_errors']=precise_kill(monitor.owned)
            raise
        finally:
            result.update(finished_at_utc=storage.utc(),resource_peak=monitor.peak,resource_samples=monitor.samples,
                          allocation_unit_bytes=monitor.allocation_unit,
                          owned_PID_creation=[{'pid':pid,'create_time':ctime} for pid,ctime in monitor.owned.items()],
                          failed_scratch_still_present=result['state']!='complete' and (ACTION/'scratch').exists(),ledger_after=bench.charged())
            save(HERE/'build-receipt.json',result)
        print(json.dumps({'state':result['state'],'receipt':str(HERE/'build-receipt.json'),'sha256':sha(HERE/'build-receipt.json'),
                          'parser_gateway_binaries':{v:{k:r[k] for k in ('path','sha256')} for v,r in result['builds'].items()}}))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=('inspect','execute'));parser.add_argument('--authorization',type=Path)
    parser.add_argument('--inputs',type=Path,default=HERE/'build-inputs.json')
    args=parser.parse_args()
    if args.action=='inspect':inspect(args.inputs)
    else:
        if args.authorization is None:parser.error('--authorization required')
        execute(args.authorization,args.inputs)
