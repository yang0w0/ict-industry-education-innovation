"""Actual registration/peer code with fake files only; no Job/Go/socket/ticket use."""
import copy,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import controller
from protocol import read,sha

class RegistrationContract(unittest.TestCase):
    def setUp(self):
        base=Path(__file__).resolve().parent/'offline-registration-temp'
        base.mkdir(exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=base)
        self.root=Path(self.temp.name).resolve()
        assert self.root.is_relative_to(base.resolve())
        self.addCleanup(self.temp.cleanup)
        fixtures=Path(__file__).resolve().parent.parent/'fixtures/registration'
        self.ticket=read(fixtures/'grant.template.json')
        self.registry=read(fixtures/'registration.template.json')
        self.grant=self.root/'grant.json';self.registration=self.root/'delegated-window.json'
        self.local=self.root/'performance-window.json';self.peer=self.root/'peer.json'
        self.write(self.grant,self.ticket)
        self.registry.update(grant=str(self.grant),grant_sha256=sha(self.grant))
        self.write(self.registration,self.registry)
        self.write(self.local,{'state':'RELEASED'});self.write(self.peer,{'state':'RELEASED'})
        self.binding={'root_lease':str(self.local),'lease_paths':[str(self.local),str(self.peer)],
            'coordinator_registration':{'path':str(self.registration),
                'states':{p:'GRANTED' for p in ('entry','running','finalize')}}}

    def write(self,path,data):path.write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')

    def context(self):
        return controller.registration_context(self.binding,self.ticket,self.grant,sha(self.grant))

    def check(self,context,phase):
        return controller.leases(self.binding,phase=='running',self.ticket['run_id'],context,phase)

    def test_same_ticket_entry_running_finalize_keep_register_read_only(self):
        before=self.registration.read_bytes()
        context=self.context()
        self.assertEqual(self.check(context,'entry')[0]['state'],'GRANTED')
        context.update(actor_pid=os.getpid(),actor_create_time=12.25)
        local={'state':'ACTIVE','thread_id':controller.OWNER,'run_id':self.ticket['run_id'],
            'pid':os.getpid(),'create_time':12.25,'ticket_sha256':sha(self.grant)}
        self.write(self.local,local)
        self.assertEqual(self.check(context,'running')[0]['phase'],'running')
        local['state']='HELD_FOR_CONTROLLER_EXIT';self.write(self.local,local)
        self.assertEqual(self.check(context,'finalize')[0]['phase'],'finalize')
        self.assertEqual(self.registration.read_bytes(),before)

    def test_other_registered_owner_ticket_signer_run_or_path_refused(self):
        for field,value in [('owner','other-run'),('owner_thread','other-owner'),
                ('ticket_id','other-ticket'),('granted_by_thread','other-signer'),
                ('run_id','other-run'),('grant',str(self.root/'other-grant.json')),
                ('grant_sha256','0'*64),('nonce','other-nonce')]:
            with self.subTest(field=field):
                altered=dict(self.registry,**{field:value});self.write(self.registration,altered)
                with self.assertRaises(ValueError):self.context()
        self.write(self.registration,self.registry)

    def test_external_grant_SHA_mismatch_refused(self):
        with self.assertRaisesRegex(ValueError,'external signed grant SHA'):
            controller.registration_context(self.binding,self.ticket,self.grant,'0'*64)

    def test_signed_owner_signer_ID_nonce_and_withdrawal_refused(self):
        for field,value in [('owner_thread','other-owner'),('owner','other-run'),('run_id','other-run'),
                ('granted_by_thread','other-signer'),('ticket_id',''),('nonce',''),('state','REVOKED')]:
            with self.subTest(field=field):
                altered=dict(self.ticket,**{field:value});self.write(self.grant,altered)
                registry=dict(self.registry,grant_sha256=sha(self.grant))
                # Even a matching registration cannot authorize a foreign signer/owner or empty unique ID.
                for key in ('owner','owner_thread','ticket_id','granted_by_thread'):
                    registry[key]=altered[key]
                self.write(self.registration,registry)
                with self.assertRaises(ValueError):
                    controller.registration_context(self.binding,altered,self.grant,sha(self.grant))

    def test_context_unique_ID_nonce_or_ticket_SHA_mismatch_refused(self):
        for key,value in [('ticket_id','different'),('nonce','different'),('ticket_sha256','0'*64)]:
            with self.subTest(key=key):
                context=self.context();context[key]=value
                with self.assertRaises(ValueError):self.check(context,'running')

    def test_running_registration_change_and_withdrawal_always_refused(self):
        context=self.context()
        for phase in ('running','finalize'):
            for change in ({'state':'RELEASED'},{'state':'REVOKED'},{'owner':'other'},
                           {'ticket_id':'other'},{'timestamp_unix':123}):
                with self.subTest(phase=phase,change=change):
                    self.write(self.registration,dict(self.registry,**change))
                    with self.assertRaisesRegex(ValueError,'registration changed or withdrawn'):
                        self.check(context,phase)
                    self.write(self.registration,self.registry)

    def test_running_grant_mutation_or_missing_registration_refused(self):
        context=self.context();self.write(self.grant,dict(self.ticket,state='REVOKED'))
        with self.assertRaises(ValueError):self.check(context,'running')
        self.registration.unlink()
        with self.assertRaises(FileNotFoundError):self.check(context,'running')

    def test_peer_GRANTED_and_ACTIVE_refused_in_all_phases(self):
        context=self.context()
        for phase in ('entry','running','finalize'):
            for state in ('GRANTED','ACTIVE'):
                with self.subTest(phase=phase,state=state):
                    self.write(self.peer,{'state':state,'pid':os.getpid(),
                        'owner_thread':controller.OWNER,'run_id':self.ticket['run_id']})
                    with self.assertRaisesRegex(ValueError,'unreturned peer lease'):self.check(context,phase)

    def test_registry_cannot_be_added_to_peers_or_accepted_without_context(self):
        context=self.context();self.binding['lease_paths'].append(str(self.registration))
        with self.assertRaisesRegex(ValueError,'classified as peer'):self.check(context,'entry')
        self.binding['lease_paths'].pop()
        with self.assertRaisesRegex(ValueError,'context required'):self.check(None,'entry')

    def test_preexisting_released_registry_and_wrong_local_ticket_refused(self):
        self.write(self.registration,dict(self.registry,state='RELEASED'))
        with self.assertRaisesRegex(ValueError,'not granted'):self.context()
        self.write(self.registration,self.registry);context=self.context()
        self.write(self.local,{'state':'ACTIVE','thread_id':controller.OWNER,'run_id':self.ticket['run_id'],
            'pid':os.getpid(),'ticket_sha256':'wrong'})
        with self.assertRaisesRegex(ValueError,'unreturned peer lease'):self.check(context,'running')

    def test_registration_replacement_during_validation_refused(self):
        context=self.context();real_sha=controller.sha
        def changed_during_read(path):
            value=real_sha(path)
            if Path(path)==self.grant:self.write(self.registration,dict(self.registry,state='REVOKED'))
            return value
        with patch.object(controller,'sha',side_effect=changed_during_read):
            with self.assertRaisesRegex(ValueError,'changed during validation'):self.check(context,'running')

if __name__=='__main__':unittest.main()
