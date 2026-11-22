"""Final grant/target/cap validation; synthetic authority only, no native work."""
import copy,time,threading
from prepare import ROOT,read,save,sha
import controller as c
import phase_budget as pb
now=time.time();g=read(ROOT/'GRANT.template.json')
g.update(state='GRANTED',nonce='SYNTHETIC_ONLY_NOT_AUTHORITY',not_before_unix=now-1,expires_unix=now+2000,
 peer_registry_path='SYNTHETIC',peer_registry_sha256='SYNTHETIC',continuation_path='SYNTHETIC',continuation_sha256='SYNTHETIC')
assert c.validate_grant(g,now)
negative=[]
for label,key,value in [
 ('old900 lifetime','expires_unix',now+1000),('not granted','state','REQUESTED'),('wrong signer','granted_by_thread','OTHER'),
 ('wrong owner','owner_thread','OTHER'),('reused ticket','single_use',False),('wrong sourceZIP','source_zip_sha256','0'*64),
 ('wrong sourceMap','source_map_sha256','0'*64),('wrong controller','controller_sha256','0'*64),('wrong request','request_sha256','0'*64),
 ('wrong selection','target_selection_sha256','0'*64),('wrong budget','budget_contract_sha256','0'*64),
 ('target ordering disabled','target_before_fresh_build_and_services',False),('race authority','race600_authorized_by_this_ticket',True),
 ('PID-only identity','root_identity_policy','PID_ONLY'),('settle extension','natural_job_settle_max_seconds',3),
]:
    bad=copy.deepcopy(g);bad[key]=value
    try:c.validate_grant(bad,now)
    except AssertionError:negative.append(label)
    else:raise AssertionError('invalid grant admitted: '+label)
class Engine:
    deadline=95
    def __init__(self):self.failure={'reason':'ORIGINAL_FIRST_FAILURE'};self.finished=threading.Event();self.finished.set()
    def fail(self,reason):raise AssertionError('closed Job must not be called')
class Timer:
    def __init__(self,*args):pass
    def start(self):pass
    def cancel(self):pass
    def join(self,timeout):assert timeout==2
    def is_alive(self):return False
old_save=pb.save;pb.save=lambda *a:None
try:
    e=Engine()
    with pb.phase(e,ROOT,'cleanup',clock=lambda:100,timer_factory=Timer):pass
    assert e.failure['reason']=='ORIGINAL_FIRST_FAILURE'
    negative.append('exhausted cleanup retains failure and allows receipt persistence without closed Job call')
finally:pb.save=old_save
identity,_=c.verify_inputs()
assert identity['files']==900 and identity['go_module_entries']==516
assert not any((ROOT/'bin').iterdir()) and not any((ROOT/'runs').iterdir())
save(ROOT/'BOUND-OFFLINE-CONTROLS.json',{'status':'PASS_SYNTHETIC_GRANT_CONTROLS_REAL_FILE_HASHES','negative_controls_rejected':negative,'positive_grant_synthetic':True,
 'final_source_files':900,'Go_module_entries':516,'actual_native_Go_HTTP_Job':'NOT_RUN','real_ticket_consumed':False})
print('PASS: final900/516/private inputs;16 grant/cleanup controls; no native execution')
