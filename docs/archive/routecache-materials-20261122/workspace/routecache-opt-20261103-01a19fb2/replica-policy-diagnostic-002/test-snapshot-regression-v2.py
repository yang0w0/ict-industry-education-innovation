"""Execute the actual generated snapshot block, including backend-child dicts; no services."""
import ast,types,unittest
import controller as c
import replica_stack_v1 as owned

def sampling_block(source):
    node=next(n for n in ast.walk(ast.parse(source)) if isinstance(n,ast.For) and isinstance(n.target,ast.Name) and n.target.id=='pid' and 'stack.live_pids()' in ast.unparse(n.iter))
    return compile(ast.Module(body=[node],type_ignores=[]),'<actual-generated-snapshot-block>','exec')
def snapshot_namespace():
    records=[{'name':name,'pid':10+i,'create_time':float(10+i),'children':[]} for i,name in enumerate(['qdrant','embedding','reranker','mock','mock-2','mock-3','gateway'])]
    records[4]['children']=[{'pid':31,'create_time':31.0}]
    times={r['pid']:r['create_time'] for r in records};times.update({31:31.0,100:100.0,101:101.0,50:50.0})
    class Process:
        def __init__(self,pid):self.pid=pid
        def create_time(self):return times[self.pid]
        def cpu_times(self):return types.SimpleNamespace(user=1.0,system=.5)
        def memory_info(self):return types.SimpleNamespace(rss=100000+self.pid)
    class NoSuchProcess(Exception):pass
    stack=types.SimpleNamespace(processes=records,live_pids=lambda:[r['pid'] for r in records]+[31])
    return {'os':types.SimpleNamespace(getpid=lambda:50),'proc':types.SimpleNamespace(pid=100),'children':{101:101.0},'stack':stack,'psutil':types.SimpleNamespace(Process=Process,NoSuchProcess=NoSuchProcess),'sample':{'processes':[]},'_OWNERSHIP':owned.ownership,'native_created':100.0,'controller_created':50.0}
class ActualSnapshotRegression(unittest.TestCase):
    def test_old_failure_then_fixed_actual_generated_block_keeps_Process_object(self):
        oldfile=c.BASE/'replica-policy-diagnostic-001/controller.py';source=oldfile.read_text('utf-8');node=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=='runner_source');ns={'BASE':c.BASE,'parent':c.parent,'SCOPE':c.SCOPE};exec(compile(ast.Module(body=[node],type_ignores=[]),str(oldfile)+'::read-only-runner','exec'),ns)
        with self.assertRaisesRegex(AttributeError,'memory_info'):exec(sampling_block(ns['runner_source']()),snapshot_namespace())
        fixed=snapshot_namespace();exec(sampling_block(c.runner_source()),fixed);rows=fixed['sample']['processes'];self.assertEqual(len(rows),11)
        for r in rows:self.assertEqual(r['rss'],100000+r['pid']);self.assertIsNotNone(r['ownership']['kind']);self.assertEqual(r['cpu_seconds'],1.5)
        child=next(r for r in rows if r['pid']==31);self.assertEqual(child['role'],'mock-2_owned_child');self.assertEqual(child['ownership']['kind'],'backend_descendant');self.assertEqual(child['ownership']['root_pid'],14)
if __name__=='__main__':unittest.main()
