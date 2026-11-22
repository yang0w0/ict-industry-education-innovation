"""Supported stdlib logging + real native formatter, no HTTP/profile/services."""
from pathlib import Path
import copy,hashlib,importlib.util,io,json,logging,os,shutil,subprocess,sys,tempfile,time,unittest
from unittest.mock import patch
BASE=Path(__file__).resolve().parents[1];SHIM=BASE/'phase-log-tap-v1/io_shim_v2'

def module():
 spec=importlib.util.spec_from_file_location('_phase_tap_fixture_'+str(time.perf_counter_ns()),SHIM/'native_phase_log_tap.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def native_messages():
 from aiperf.common.models import CreditPhaseStats
 from aiperf.timing.phase.runner import PhaseRunner
 stats=CreditPhaseStats(phase='profiling',phase_name='profiling',phase_kind='profiling',phase_index=0,profiling_index=0,start_ns=1000000000,sent_end_ns=61000000000,requests_end_ns=61100000000,total_expected_requests=8,expected_duration_sec=60,requests_sent=8,requests_completed=8,requests_cancelled=0,request_errors=0,final_requests_sent=8,final_requests_completed=8,final_requests_cancelled=0,final_request_errors=0,sent_sessions=8,completed_sessions=8,final_sent_sessions=8,final_completed_sessions=8,final_cancelled_sessions=0,timeout_triggered=True)
 runner=PhaseRunner.__new__(PhaseRunner)
 return [runner._format_phase_started(stats),runner._format_phase_sending_complete(stats),runner._format_phase_complete(stats)]

class PhaseTap(unittest.TestCase):
 def setUp(self):
  self.parent=BASE/'phase-log-tap-v1/fixtures';self.parent.mkdir(exist_ok=True)
  self.root=Path(tempfile.mkdtemp(prefix='logging-',dir=self.parent)).resolve();self.artifacts=self.root/'artifacts';self.artifacts.mkdir()
  self.m=module();self.previous=logging.getLogRecordFactory();self.tap=None
 def tearDown(self):
  logging.setLogRecordFactory(self.previous)
  if self.tap:
   for stream in (self.tap.stream,self.tap.status_stream):
    if stream is not None:
     try:stream.close()
     except Exception:pass
  root=self.root.resolve();parent=self.parent.resolve()
  if root==parent or parent not in root.parents or not parent.is_relative_to(BASE):raise RuntimeError('Fixture cleanup escaped BASE')
  self.m.reject_reparse(root);shutil.rmtree(root)
 def activate(self):
  with patch.dict(os.environ,{self.m.ENV:'1'}):self.tap=self.m.install(self.artifacts)
  return self.tap
 def emit(self,text):return logging.getLogRecordFactory()('PhaseRunner',25,__file__,1,text,(),None)
 def status(self):return json.loads(self.tap.status_path.read_text())
 def test_defaultoff_and_old_gzip_prefix_bytes_unchanged(self):
  with patch.dict(os.environ,{self.m.ENV:'0'}):self.assertIsNone(self.m.install(self.artifacts))
  self.assertIs(logging.getLogRecordFactory(),self.previous);self.assertFalse((self.artifacts/'native-phase-log-v1').exists())
  self.assertTrue((SHIM/'sitecustomize.py').read_bytes().startswith((BASE/'io_shim/sitecustomize.py').read_bytes()));self.assertEqual((SHIM/'artifact_gzip_io.py').read_bytes(),(BASE/'io_shim/artifact_gzip_io.py').read_bytes())
 def test_same_record_same_dict_handlers_and_original_output_bytes(self):
  created=[]
  def previous(*args,**kw):
   record=self.previous(*args,**kw);created.append((record,dict(record.__dict__)));return record
  logging.setLogRecordFactory(previous);handlers=list(logging.root.handlers);self.activate()
  outputs=[]
  for text in native_messages():
   record=self.emit(text);self.assertIs(record,created[-1][0]);self.assertEqual(record.__dict__,created[-1][1]);outputs.append(logging.Formatter('%(name)s|%(levelno)d|%(message)s').format(record))
  self.assertEqual(logging.root.handlers,handlers);self.assertEqual(outputs,['PhaseRunner|25|'+x for x in native_messages()])
  state=self.status();self.assertEqual(state['errors'],[]);self.assertTrue(state['ready_for_parent_closed_gate']);self.assertEqual(state['records_written'],3)
 def test_full_native_messages_and_fixed_fileids(self):
  self.activate();identities=[]
  for text in native_messages():
   self.emit(text);identities.append((self.tap.path.stat().st_ino,self.tap.status_path.stat().st_ino))
  self.assertEqual(len(set(identities)),1);rows=[json.loads(x) for x in self.tap.path.read_text().splitlines()]
  self.assertEqual([r['msg'] for r in rows],native_messages());self.assertEqual([r['event'] for r in rows],['started','sending_complete','complete']);self.assertEqual([r['seq'] for r in rows],[1,2,3]);self.assertEqual(self.status()['bytes_written'],self.tap.path.stat().st_size)
 def test_missing_duplicate_extra_and_linecap_invalid(self):
  self.activate();texts=native_messages();self.emit(texts[0]);self.assertFalse(self.status()['ready_for_parent_closed_gate']);self.emit(texts[1]);self.emit(texts[2]);self.assertTrue(self.status()['ready_for_parent_closed_gate']);self.emit(texts[2]);self.assertIn('record_cap',self.status()['errors']);self.assertFalse(self.status()['ready_for_parent_closed_gate']);self.assertEqual(len(self.tap.path.read_text().splitlines()),3)
 def test_oversized_native_line_and_IO_failure_do_not_change_record_output(self):
  self.activate();record=self.emit('Phase profiling (profiling) started | '+'x'*9000);self.assertTrue(record.msg.endswith('x'*9000));self.assertIn('line_cap',self.status()['errors']);self.assertFalse(self.status()['ready_for_parent_closed_gate'])
  self.tap.status_stream.close();record=self.emit(native_messages()[1]);self.assertEqual(record.msg,native_messages()[1]);self.assertTrue(self.tap.path.with_suffix('.invalid').exists() or self.tap.status_path.stat().st_size==0)
 def test_fsync_failure_cannot_leave_ready_status(self):
  self.activate();texts=native_messages();self.emit(texts[0]);self.emit(texts[1])
  original_fsync=self.m.os.fsync
  def fail_ready(fd):
   if fd==self.tap.status_stream.fileno() and b'"ready_for_parent_closed_gate":true' in self.tap.status_path.read_bytes():raise OSError('fixture fsync failure')
   return original_fsync(fd)
  with patch.object(self.m.os,'fsync',side_effect=fail_ready):record=self.emit(texts[2])
  self.assertEqual(record.msg,texts[2]);self.assertTrue(self.tap.status_path.stat().st_size==0 or self.tap.path.with_suffix('.invalid').exists())
 def test_factory_survives_actual_native_logging_setup(self):
  from aiperf.common.logging import setup_child_process_logging
  from types import SimpleNamespace
  from aiperf.plugin.enums import UIType
  saved=list(logging.root.handlers);saved_level=logging.root.level;self.activate();factory=logging.getLogRecordFactory()
  try:
   run=SimpleNamespace(cfg=SimpleNamespace(logging=SimpleNamespace(level='NOTICE'),runtime=SimpleNamespace(ui=UIType.SIMPLE),artifacts=SimpleNamespace(dir=self.artifacts)))
   setup_child_process_logging(service_id='timing_manager_fixture',run=run);self.assertIs(logging.getLogRecordFactory(),factory)
   for text in native_messages():self.emit(text)
   self.assertTrue(self.status()['ready_for_parent_closed_gate'])
  finally:
   for handler in list(logging.root.handlers):
    logging.root.removeHandler(handler)
    if handler not in saved:handler.close()
   for handler in saved:logging.root.addHandler(handler)
   logging.root.setLevel(saved_level)
 def test_real_spawn_sitecustomize_per_PID_and_original_output_same(self):
  output=self.root/'outputs';output.mkdir();code="""import json,logging,os,sys\nfrom pathlib import Path\nsys.path.insert(0,sys.argv[1])\nfrom test_phase_log_tap_v1 import native_messages\np=Path(sys.argv[2])/('original-'+str(os.getpid())+'.txt')\nhandler=logging.FileHandler(p,encoding='utf-8');handler.setFormatter(logging.Formatter('%(name)s|%(levelno)d|%(message)s'))\nlogger=logging.getLogger('PhaseRunner');logger.handlers=[handler];logger.propagate=False;logger.setLevel(25)\nfor message in native_messages():logger.log(25,message)\nhandler.close()\nprint(json.dumps({'pid':os.getpid(),'output':str(p)}))\n"""
  def env(active):
   value=os.environ.copy();value.update(PYTHONPATH=str(SHIM),PYTHONUTF8='1',ROUTECACHE_NATIVE_PHASE_LOG_V1='1' if active else '0',AIPERF_ARTIFACT_GZIP_ROOT=str(self.artifacts));return value
  baseline=subprocess.run([sys.executable,'-B','-c',code,str(BASE/'phase-log-tap-v1'),str(output)],env=env(False),capture_output=True,text=True,check=True)
  expected=Path(json.loads(baseline.stdout.strip())['output']).read_bytes();self.assertFalse((self.artifacts/'native-phase-log-v1').exists())
  workers=[subprocess.Popen([sys.executable,'-B','-c',code,str(BASE/'phase-log-tap-v1'),str(output)],env=env(True),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) for _ in range(2)]
  pids=[]
  for process in workers:
   stdout,stderr=process.communicate(timeout=30);self.assertEqual(process.returncode,0,stderr);item=json.loads(stdout.strip());pids.append(item['pid']);self.assertEqual(Path(item['output']).read_bytes(),expected)
  paths=list((self.artifacts/'native-phase-log-v1').glob('*.jsonl'));self.assertEqual(len(paths),2);self.assertEqual({json.loads(p.read_text().splitlines()[0])['pid'] for p in paths},set(pids))
  for p in paths:self.assertTrue(json.loads(p.with_suffix('.status.json').read_text())['ready_for_parent_closed_gate']);self.assertEqual(len(p.read_text().splitlines()),3)

if __name__=='__main__':unittest.main(verbosity=2)
