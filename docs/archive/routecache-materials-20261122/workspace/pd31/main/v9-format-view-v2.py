"""Append-only offline identity view; original six plans and business runners unchanged."""
import copy,hashlib,json
from pathlib import Path
B=Path(__file__).resolve().parents[1]
def read(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def load_view(base_path,correction_path,correction_sha):
 assert sha(correction_path)==correction_sha
 correction=read(correction_path);assert correction['offline_only'] is True
 assert Path(base_path).resolve()==Path(correction['base_series']['path']).resolve()
 assert sha(base_path)==correction['base_series']['sha256']=='a4102db37cbdf64492e53070c42a848d4a4e8e951c32ebce571286acf60e0c70'
 base=read(base_path);supp=correction['serialization_supplement'];assert sha(supp['path'])==supp['sha256']=='c8625770907bc5a6d894e9dcdd536b12a1903ea303075ab400827ec286ffe536'
 document=read(supp['path']);assert document['base_series']==correction['base_series'];rows={x['name']:x for x in document['faces']};assert len(rows)==len(document['faces'])==6 and set(rows)=={x['name'] for x in base['faces']}
 for key in ('dispatcher_entry','audit_wrapper_entry','policy_contract_entry','adjudicator_entry','guarded_policy_entry','queue_policy_entry','independent_entry'):
  entry=base[key];assert sha(entry['path'])==entry['sha256']
 for face in base['faces']:
  row=rows[face['name']];p=Path(face['plan_path']);assert row['run_id']==face['run_id'] and Path(row['registered_plan_path']).resolve()==p.resolve()
  assert sha(p)==row['registered_plan_sha256']==face['plan_sha256'] and p.stat().st_size==row['registered_plan_bytes']
  plan=read(p);expected=json.dumps(plan,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf8')
  assert len(expected)==row['expected_runtime_plan_bytes'] and hashlib.sha256(expected).hexdigest()==row['expected_runtime_plan_sha256']
  assert Path(row['runtime_plan_path']).resolve()==(Path(plan['out'])/'frozen-plan.json').resolve()
  assert sha(row['writer_path'])==row['writer_sha256']
  assert any(Path(k).resolve()==Path(row['writer_path']).resolve() and v==row['writer_sha256'] for k,v in plan['source_hashes'].items())
  assert all(sha(k)==v for k,v in plan['source_hashes'].items())
 helpers=correction['helpers'];assert set(helpers)=={'format_loader_entry','policy_contract_entry','audit_wrapper_entry','adjudicator_entry','dispatcher_entry','resume_preflight_entry'}
 assert Path(helpers['format_loader_entry']['path']).resolve()==Path(__file__).resolve()
 for entry in helpers.values():assert sha(entry['path'])==entry['sha256']
 view=copy.deepcopy(base);view.update(helpers);view['runtime_plan_identities']=rows;view['serialization_supplement_entry']=supp;view['validation_correction_entry']={'path':str(correction_path),'sha256':correction_sha};return view
