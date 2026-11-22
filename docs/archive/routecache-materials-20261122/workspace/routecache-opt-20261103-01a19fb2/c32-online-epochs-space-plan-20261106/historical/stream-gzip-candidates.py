"""Count reproducible gzip and verify streaming roundtrip, never save archives."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
import argparse, csv, gzip, hashlib, io, json, math, os, platform, time, zlib
import psutil
from inspect_large import HERE,ROOTS,handle_info

def sha(path):
 with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

class CounterSink:
 def __init__(self):
  self.count=0;self.sha=hashlib.sha256();self.inflate=zlib.decompressobj(31);self.restored=hashlib.sha256();self.restored_bytes=0
 def write(self,data):
  self.count+=len(data);self.sha.update(data)
  raw=self.inflate.decompress(data);self.restored.update(raw);self.restored_bytes+=len(raw)
  return len(data)
 def flush(self):pass

def references():
 source={};index=[];expected={}
 for root in ROOTS:
  manifest=root/'SHA256SUMS'
  if manifest.exists():
   for n,line in enumerate(manifest.read_text(encoding='utf-8-sig').splitlines(),1):
    pair=line.split('  ',1)
    if len(pair)==2:expected[str(root/Path(pair[1]))]={'sha256':pair[0],'manifest':str(manifest),'line':n}
  for p in root.iterdir():
   if p.suffix.lower() not in {'.py','.md','.json'} or not p.is_file():continue
   try:lines=p.read_text(encoding='utf-8-sig').splitlines()
   except UnicodeError:continue
   for n,line in enumerate(lines,1):
    for name in ('profile_export_raw.jsonl','profile_export.jsonl','gateway.stdout.log','mock.stderr.log'):
     if name not in line:continue
     item={'id':len(index),'path':str(p),'line':n,'basename':name,'snippet':line[:400],'kind':'historical_analysis_or_evidence_reference' if p.name in {'REPORT.md','summary.json','verification.json','report-audit.json'} or 'report' in p.name or 'verify' in p.name else 'historical_controller_dependency'}
     index.append(item)
     source.setdefault((str(root),name),[]).append(item['id'])
 (HERE/'reference-index.json').write_text(json.dumps({'references':index,'scope':'root-level reports/manifests/scripts of only the two authorized historical roots; not a global repository reference scan'},ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 return source,expected

def process_snapshot(paths):
 target={os.path.normcase(str(Path(p).resolve())) for p in paths};found=[];errors=[];scanned=0
 for proc in psutil.process_iter(['pid','name','create_time']):
  try:
   files=proc.open_files();scanned+=1
   for f in files:
    if os.path.normcase(str(Path(f.path).resolve())) in target:found.append({'process':proc.info,'path':f.path})
  except (psutil.AccessDenied,psutil.NoSuchProcess,OSError) as e:errors.append({'pid':proc.pid,'error':type(e).__name__})
 return {'at_unix_ns':time.time_ns(),'processes_open_files_read':scanned,'candidate_open_file_hits':found,'errors':errors,'scope':'read-only best-effort process snapshot, not a proof against future opens or inaccessible processes'}

def measure(row,refs,expected,ceiling):
 path=Path(row['path']);before=handle_info(path);st=path.stat();start=time.perf_counter()
 result={**row,'exclusive_share0_read_probe_before':handle_info(path,True),'started_unix_ns':time.time_ns(),'reference_ids':refs.get((row['root'],path.name),[]),'existing_manifest_identity':expected.get(str(path))}
 with path.open('rb') as f:magic=f.read(2)
 if magic==b'\x1f\x8b':return {**result,'eligible':False,'skip_reason':'already_gzip_magic'}
 if before['hardlink_count']!=1:return {**result,'eligible':False,'skip_reason':'multiple_hardlinks_no_single_path_reclaim'}
 sink=CounterSink();original=hashlib.sha256();crc=0;count=0
 with path.open('rb') as source,gzip.GzipFile(filename='',mode='wb',fileobj=sink,compresslevel=6,mtime=0) as output:
  while chunk:=source.read(1024*1024):
   count+=len(chunk)
   if count>ceiling:raise ValueError('explicit stream byte ceiling exceeded')
   original.update(chunk);crc=zlib.crc32(chunk,crc);output.write(chunk)
 restored_tail=sink.inflate.flush();sink.restored.update(restored_tail);sink.restored_bytes+=len(restored_tail)
 after=handle_info(path);after_stat=path.stat()
 unchanged=before==after and st.st_mtime_ns==after_stat.st_mtime_ns and st.st_size==after_stat.st_size
 digest=original.hexdigest();roundtrip=sink.inflate.eof and not sink.inflate.unused_data and sink.restored_bytes==count and sink.restored.hexdigest()==digest
 expected_sha=expected.get(str(path),{}).get('sha256')
 compressed_allocation=(sink.count+4095)//4096*4096
 netlogical=count-sink.count;netallocated=before['allocated_bytes']-compressed_allocation
 parent=path.parents[1] if path.parent.name in {'artifacts','native'} else None
 window=None
 if parent and (parent/'window.json').is_file():
  w=json.loads((parent/'window.json').read_text(encoding='utf-8-sig'))
  window={'path':str(parent/'window.json'),'sha256':sha(parent/'window.json'),'state':w.get('state'),'exit_code':w.get('exit_code'),'keys':list(w)}
 result.update({'eligible':unchanged and roundtrip and (not expected_sha or expected_sha==digest),'source_sha256':digest,'source_crc32':f'{crc&0xffffffff:08x}','compressed_bytes':sink.count,'compressed_sha256':sink.sha.hexdigest(),'compressed_allocated_upper_bytes':compressed_allocation,
 'net_logical_bytes':netlogical,'net_allocated_bytes':netallocated,'net_safe_bytes':max(0,min(netlogical,netallocated)),'single_file_extra_transient_logical_bytes':sink.count,'single_file_extra_transient_allocated_bytes':compressed_allocation,
 'roundtrip_sha256':sink.restored.hexdigest(),'roundtrip_bytes':sink.restored_bytes,'streaming_roundtrip_passed':roundtrip,'source_identity_unchanged':unchanged,'existing_manifest_matches':None if not expected_sha else expected_sha==digest,
 'exclusive_share0_read_probe_after':handle_info(path,True),'elapsed_seconds':time.perf_counter()-start,'window':window,'restore_original_exact_path':str(path),'archive_destination':'TENTATIVE under existing-root evidence-archives/online-epochs-space-v1; root assigns filename; no directory/archive created by this script',
 'use_classification':'sealed historical native request evidence/log; original path required by historical analysis/manifest tools; not a model/cache/runtime dependency'})
 return result

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--max-files',type=int,default=27);ap.add_argument('--workers',type=int,default=2);args=ap.parse_args()
 meta=json.loads((HERE/'large-files.json').read_text(encoding='utf8'))
 candidates=[r for r in meta['files'] if 'traces' not in Path(r['path']).parts][:args.max_files]
 refs,expected=references();snapshot=process_snapshot([r['path'] for r in candidates])
 (HERE/'process-use-snapshot.json').write_text(json.dumps(snapshot,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 results=[];errors=[]
 with ThreadPoolExecutor(max_workers=args.workers) as pool:
  futures={pool.submit(measure,r,refs,expected,512*1024**2):r['path'] for r in candidates}
  for future in as_completed(futures):
   try:r=future.result();results.append(r);print(json.dumps({'completed':len(results),'path':r['path'],'safe_net':r.get('net_safe_bytes'),'gzip':r.get('compressed_bytes'),'eligible':r.get('eligible')},ensure_ascii=False),flush=True)
   except Exception as e:errors.append({'path':futures[future],'error':repr(e)});print(json.dumps(errors[-1]),flush=True)
 results.sort(key=lambda r:r.get('net_safe_bytes',0),reverse=True)
 selections={}
 for target in (3_000_000_000,3_300_000_000,4_000_000_000):
  selected=[];total=0
  for r in results:
   if not r.get('eligible'):continue
   selected.append(r['path']);total+=r['net_safe_bytes']
   if total>=target:break
  selections[str(target)]={'met':total>=target,'file_count':len(selected),'net_safe_bytes':total,'paths':selected,'max_single_step_extra_allocated_bytes':max((r['compressed_allocated_upper_bytes'] for r in results if r['path'] in selected),default=0)}
 output={'schema':'read_only_gzip_counter_roundtrip_v1','recipe':{'api':'gzip.GzipFile(filename="",mode="wb",fileobj=counter,compresslevel=6,mtime=0)','source_chunk_bytes':1048576,'source_stream_byte_ceiling':536870912,'python':platform.python_version(),'zlib':zlib.ZLIB_RUNTIME_VERSION,'archive_files_created':0,'original_files_modified':0,'threads':args.workers},'metadata_input_sha256':sha(HERE/'large-files.json'),'process_snapshot':'process-use-snapshot.json','files':results,'errors':errors,'minimal_selections':selections,'allocation_rule':'conservative future gzip allocation ceil(compressed_bytes/4096)*4096; safe reclaim min(logical_delta, allocated_delta), nlink1 only; not actual reclaimed bytes','new_load_seconds':0,'new_budget_charge':0}
 (HERE/'gzip-candidates.json').write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(json.dumps({'finished':len(results),'errors':errors,'selections':{k:{p:v for p,v in value.items() if p!='paths'} for k,value in selections.items()}},ensure_ascii=False),flush=True)
if __name__=='__main__':main()
