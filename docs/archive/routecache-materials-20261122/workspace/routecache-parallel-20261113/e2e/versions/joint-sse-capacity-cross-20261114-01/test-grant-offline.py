"""Cross ticket binding controls; no native operations or authority issuance."""
import copy,time
from prepare import ROOT,read,save
import controller as c
now=time.time();g=read(ROOT/'GRANT.template.json')
g.update(state='GRANTED',nonce='SYNTHETIC_NO_AUTHORITY',not_before_unix=now-1,expires_unix=now+1000,
 peer_registry_path='SYNTHETIC',peer_registry_sha256='SYNTHETIC',continuation_path='SYNTHETIC',continuation_sha256='SYNTHETIC')
assert c.validate_grant(g,now)
negative=[]
for label,key,value in [('wrong owner','owner_thread','OTHER'),('wrong coordinator','granted_by_thread','OTHER'),('not granted','state','REQUESTED'),('reusable ticket','single_use',False),
 ('wrong scope','scope','joint-product-amplification-target-public-e2e-w1r2'),('short lifetime','expires_unix',now+659),
 ('old product map','product_source_map_sha256','a7795759ad72a2b90750b8b5b1cd10c8e89ed493acee33585b19bfe5ced57e64'),
 ('product900 map as staged903','source_map_sha256',g['product_source_map_sha256']),('wrong Go519 map','Go_map_sha256','0'*64),
 ('source map as composition','composition_sha256',g['source_map_sha256']),('DEFAULT instead of cross CFG','config_sha256','25b09f2c669af2be6117d4d8c3cc07e97be913d03322b506b01c101a35b639dc'),
 ('wrong controller','controller_sha256','0'*64),('wrong support','support_manifest_sha256','0'*64),('wrong request','request_sha256','0'*64),
 ('P06 qualification overclaim','original_P069_roots_NOT_RUN',False),('services authority','services_authorized',True),('race authority','actual_race_authorized',True),('discovery omitted','module_discovery_before_test',False)]:
    bad=copy.deepcopy(g);bad[key]=value
    try:c.validate_grant(bad,now)
    except AssertionError:negative.append(label)
    else:raise AssertionError('invalid cross grant admitted: '+label)
req,identity=c.verify_inputs()
assert identity['product_files']==900 and identity['derived_source_files']==903 and identity['Go_module_entries']==519
assert not any((ROOT/'bin').iterdir()) and not any((ROOT/'runs').iterdir())
save(ROOT/'GRANT-OFFLINE-CONTROLS.json',{'status':'PASS_SYNTHETIC_AUTHORITY_REAL_FILE_PINS','positive_grant_synthetic':True,'negative_controls_rejected':negative,'actual_Go_HTTP_Job':'NOT_RUN','real_ticket_issued_or_consumed':False})
print('PASS:18 grant controls and actual900/903/519 pins; native NOT_RUN')
