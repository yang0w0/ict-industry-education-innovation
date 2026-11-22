"""Short structural controls, without creating a Job or executing Go/GCC."""
from pathlib import Path
import copy,json,sys,time
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT.parent))
from prepare import read,save
import race_controller as c
now=time.time();g=read(ROOT/'GRANT.template.json')
g.update(state='GRANTED',nonce='SYNTHETIC_OFFLINE_NOT_AUTHORIZATION',not_before_unix=now-1,expires_unix=now+700,peer_registry_path='SYNTHETIC',peer_registry_sha256='SYNTHETIC',continuation_path='SYNTHETIC',continuation_sha256='SYNTHETIC')
assert c.validate(g,now)
negative=[]
for label,key,value in [('CGO0 forbidden','CGO_ENABLED','0'),('wrong issuer','granted_by_thread','other'),('no new grant','state','REQUEST_ONLY'),('old source','source_zip_sha256','0'*64),('old controller','controller_sha256','0'*64),('wrong scope','scope','e2e'),('reused','single_use',False),('expired','expires_unix',now-1),('mixed900','E2E900_authorized_by_this_ticket',True),('changed command','commands',[]),('discovery changed','module_discovery_command',[]),('discovery disabled','module_discovery_before_tests',False),('identity drift','root_identity_policy','PID_ONLY'),('settle expanded','natural_job_settle_max_seconds',3)]:
    bad=copy.deepcopy(g);bad[key]=value
    try:c.validate(bad,now)
    except AssertionError:negative.append(label)
    else:raise AssertionError('admitted: '+label)
save(ROOT/'OFFLINE-CONTROLS.json',{'status':'PASS_PURE_OFFLINE_RACE_STRUCTURE_ONLY','positive':1,'negative_rejected':negative,'Job_created':False,'Go_GCC_HTTP_race':'NOT_RUN','no_grant_issued':True})
print(json.dumps({'status':'PASS_OFFLINE_ONLY','positive':1,'negative':len(negative),'Go_GCC_race':'NOT_RUN'}))
