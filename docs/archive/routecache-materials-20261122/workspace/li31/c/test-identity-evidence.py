"""Pure-memory negative evidence tests; no temporary paths or sockets."""
import base64,copy,json,pathlib,threading,unittest
from types import SimpleNamespace
import verify_identity as V
from acceptance_runtime import AcceptanceRuntime
from identity_acceptance import capacity_provenance,baseline_changes
from native_bootstrap import configure_maintenance_builder

ROOT=pathlib.Path(__file__).parents[1]
LEGACY=json.loads((ROOT.parent/"lp31/sem4/native-semantic-seeds.json").read_text(encoding="utf-8"))["points"][0]
class NativeEvidence(unittest.TestCase):
 def native(self):
  p=copy.deepcopy(LEGACY);p["payload"]["profile_identity_version"]="v2";return p
 def test_absent_marker_remains_opaque_legacy(self):
  p=copy.deepcopy(LEGACY);identity=p["id"];self.assertEqual(V.point(p)["version"],"legacy");self.assertEqual(p["id"],identity)
 def test_v2_marker_is_scheme_not_uuid_version_bit(self):self.assertEqual(V.point(self.native(),expected_version="v2")["version"],"v2")
 def test_present_bad_marker_never_falls_back_to_legacy(self):
  for marker in(None,True,2,"","v1",{}):
   p=self.native();p["payload"]["profile_identity_version"]=marker
   with self.subTest(marker=marker),self.assertRaises(ValueError):V.point(p)
 def test_two_native_scopes_coexist_without_id_recomputation(self):
  a=self.native();b=copy.deepcopy(a);b["id"]="bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb";b["payload"]["extra_scope"]="unit-other-extra";x,y=V.assert_coexistence([a],[a,b],a["payload"]["question"]);self.assertEqual((x["id"],y["id"]),(a["id"],b["id"]))
 def test_same_id_overwrite_is_not_coexistence(self):
  a=self.native();b=copy.deepcopy(a);b["payload"]["extra_scope"]="unit-other-extra"
  with self.assertRaises(ValueError):V.assert_coexistence([a],[b],a["payload"]["question"])
 def test_update_requires_same_ids_and_complete_usage(self):
  a=self.native();b=copy.deepcopy(a);response=V.body(b);response["usage"]["completion_tokens"]+=1;b["payload"]["value"]=base64.b64encode(json.dumps(response).encode()).decode()
  self.assertEqual(V.assert_update([a],[b],a["id"],response)["id"],a["id"])
  with self.assertRaises(ValueError):V.assert_update([a],[b],a["id"],V.body(a))
 def test_same_scope_duplicate_id_is_not_an_update(self):
  a=self.native();b=copy.deepcopy(a);b["id"]="cccccccc-cccc-cccc-cccc-cccccccccccc"
  with self.assertRaises(ValueError):V.assert_update([a],[a,b],a["id"],V.body(a))
 def test_recovery_checks_full_payload_and_nonfinite_vectors(self):
  a=self.native();self.assertTrue(V.assert_recovery([a],[copy.deepcopy(a)]))
  for change in("payload","vector"):
   b=copy.deepcopy(a)
   if change=="payload":b["payload"]["future_native_field"]="not in original"
   else:b["vector"][0]=float("nan")
   with self.subTest(change=change),self.assertRaises(ValueError):V.assert_recovery([a],[b])
 def test_boolean_timestamp_and_vector_are_not_numeric_evidence(self):
  for change in("timestamp","vector"):
   p=self.native()
   if change=="timestamp":p["payload"]["expires_at"]=True
   else:p["vector"][0]=True
   with self.subTest(change=change),self.assertRaises(ValueError):V.point(p)
 def test_http200_exact_hit_cannot_stand_in_for_true_l3(self):
  with self.assertRaises(ValueError):V.assert_l3({"status":200,"cache_status":"HIT","cache_layer":"L2"},{"l3_diagnostic":{"stages":[]}},{},self.native())
 def test_recovery_cannot_hide_duplicate_ids(self):
  a=self.native()
  with self.assertRaisesRegex(ValueError,"duplicate IDs"):V.assert_recovery([a],[a,copy.deepcopy(a)])
 def test_response_rejects_missing_usage_and_empty_output(self):
  for change in("usage","content"):
   value=V.body(self.native())
   if change=="usage":value["usage"].pop("total_tokens")
   else:value["choices"][0]["message"]["content"]=""
   with self.subTest(change=change),self.assertRaises(ValueError):V.response(value)
 def test_capacity_provenance_matches_public_full_payload_freezer(self):
  import sys
  sys.path.insert(0,str(ROOT.parent/'ict-industry-education-innovation-develop/tests/l3-acceptance'))
  import full_payload as F
  points=json.loads((ROOT.parent/'lp31/sem4/native-semantic-seeds.json').read_text(encoding='utf-8'))['points'];captures=[{'source_id':p['id'],'http_response':V.body(p)}for p in points]
  provenance=capacity_provenance(captures);frozen=F.freeze_native_source(points,provenance)
  self.assertEqual(frozen['points'],points);self.assertEqual(frozen['provenance']['captures'],captures)
  with self.assertRaises(F.EvidenceError):F.freeze_native_source(points,captures)
 def test_candidate_restoration_preserves_observed_ids_and_full_sources(self):
  a=self.native();b=copy.deepcopy(a);b['payload']['future_native_field']='changed';extra=copy.deepcopy(a);extra['id']='dddddddd-dddd-dddd-dddd-dddddddddddd'
  removed,restore=baseline_changes([a],[b,extra]);self.assertEqual(removed,[extra['id']]);self.assertEqual(restore,[a]);self.assertEqual(baseline_changes([a],[copy.deepcopy(a)]),([],[]))
 def test_candidate_restoration_rejects_duplicate_ids(self):
  a=self.native()
  with self.assertRaisesRegex(ValueError,'duplicate native IDs'):baseline_changes([a],[a,copy.deepcopy(a)])
class DispatchGuard(unittest.TestCase):
 def test_private_native_maintenance_builder_scope_and_public_parameter(self):
  def original(*args,**kwargs):return args,kwargs
  rt=SimpleNamespace(external=True,plan={'combined_cap':0},original={'build':original});other=SimpleNamespace(original={'build':original})
  configure_maintenance_builder(rt,30000);args,kwargs=rt.original['build']('config',stage1_index_refresh_ms=3000,threshold=.55,margin=.05)
  self.assertEqual(args,('config',));self.assertEqual(kwargs,{'stage1_index_refresh_ms':30000,'threshold':.55,'margin':.05});self.assertIs(other.original['build'],original)
  for external,cap in((False,0),(True,1),(True,False)):
   target=SimpleNamespace(external=external,plan={'combined_cap':cap},original={'build':original})
   with self.subTest(external=external,cap=cap),self.assertRaises(RuntimeError):configure_maintenance_builder(target,30000)
   self.assertIs(target.original['build'],original)
  for value in(None,True,3000,60000):
   target=SimpleNamespace(external=True,plan={'combined_cap':0},original={'build':original})
   with self.subTest(value=value),self.assertRaises(ValueError):configure_maintenance_builder(target,value)
 def runtime(self):
  rt=AcceptanceRuntime.__new__(AcceptanceRuntime);rt.diag=SimpleNamespace(check=lambda:None);rt.driver=threading.current_thread();rt.depth=threading.local();rt.depth.value=1;rt.plan={"combined_cap":1};rt.http_context={};rt.ledger={"chat_attempts":0,"fixture_attempts":0,"python_http_counts":{},"business_raw":[],"fixture_records":[]};rt.original={"request":lambda *a,**k:SimpleNamespace(headers={},status_code=201,content=b'{}',json=lambda:{})};return rt
 def test_fixture_and_chat_share_one_pre_dispatch_cap(self):
  rt=self.runtime();rt._request(None,"POST","http://127.0.0.1:1/__test/cache/seed",json={})
  with self.assertRaisesRegex(RuntimeError,"allocation exhausted"):rt._request(None,"POST","http://127.0.0.1:1/v1/chat/completions",json={})
  self.assertEqual(rt.ledger["fixture_attempts"],1);self.assertEqual(rt.ledger["chat_attempts"],0)
 def test_direct_python_mutation_without_action_is_refused(self):
  rt=self.runtime();rt.depth.value=0
  with self.assertRaisesRegex(RuntimeError,"outside budgeted action"):rt._request(None,"PUT","http://127.0.0.1:1/collections/test/points",json={})
 def test_failed_stop_is_not_marked_exited(self):
  rt=self.runtime();rt.exited=set();proc=SimpleNamespace(poll=lambda:None)
  def fail(*args):raise RuntimeError("identity unconfirmed")
  rt.diag.stop=fail
  with self.assertRaisesRegex(RuntimeError,"identity unconfirmed"):rt.stop_process("unit",proc)
  self.assertNotIn(id(proc),rt.exited)
 def test_stop_requires_poll_exit_before_marking(self):
  rt=self.runtime();rt.exited=set();proc=SimpleNamespace(poll=lambda:None);rt.diag.stop=lambda *args:{}
  with self.assertRaisesRegex(RuntimeError,"did not confirm exit"):rt.stop_process("unit",proc)
  self.assertNotIn(id(proc),rt.exited)
if __name__=="__main__":unittest.main(verbosity=2)
