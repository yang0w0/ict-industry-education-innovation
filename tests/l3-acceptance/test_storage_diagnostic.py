import json
import copy
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace
import tempfile
import threading
import unittest
from unittest.mock import patch

import semantic_perf as P
import storage_diagnostic as D
import full_payload as F
from test_full_payload import native_fixture


class StorageDiagnostic(unittest.TestCase):
    def startup_fixture(self,root):
        d,storage=self.wal_fixture(root);d.save(d.out/"runtime"/D.MARKER,d.owner)
        target=d.out/"runtime/qdrant-storage/collections/unit/0/temp_segments";target.mkdir()
        state={"exit":None};proc=SimpleNamespace(pid=os.getpid(),poll=lambda:state["exit"])
        with d.lock,patch.object(D,"popen_creation_time",return_value=(111,None)):
            prepared=d.prepare_qdrant_startup();d.register_process("qdrant-unit",proc);d.arm_qdrant_startup("qdrant-unit",proc,prepared)
        return d,target,proc,state

    def test_real_startup_parent_rmdir_persists_null_then_complete_only_inside_bound_window(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);d,target,proc,state=self.startup_fixture(root)
            trigger=target.parent/"!.trigger";trigger.write_bytes(b"trigger")
            original=P.allocated_file_bytes
            def allocation(path):
                if path==trigger and target.exists():target.rmdir()
                return original(path)
            with patch.object(P,"allocated_file_bytes",side_effect=allocation):self.assertIsNotNone(d.sample("monitor")["logical_bytes"])
            first=json.loads((d.out/"samples.jsonl").read_text(encoding="utf-8").splitlines()[0])
            self.assertIsNone(first["logical_bytes"]);self.assertIsNone(first["allocated_bytes"])
            detail=first["scan_error_details"][0];self.assertEqual(detail["operation"],"directory_walk");self.assertIsNone(detail["observed_type"])
            self.assertEqual(first["qdrant_startup_observation"]["creation_filetime"],111)
            event=next(json.loads(line)for line in(d.out/"events.jsonl").read_text(encoding="utf-8").splitlines()if json.loads(line)["event"]=="NONATOMIC_SCAN_RETRY")
            self.assertEqual(event["retry_kind"],"owned_qdrant_startup_temp_cleanup")
            self.assertTrue(d.owned_qdrant_startup_disappearance(detail));d.disarm_qdrant_startup(proc)
            self.assertFalse(d.owned_qdrant_startup_disappearance(detail))

    def test_startup_parent_matcher_rejects_other_paths_operations_identity_and_owner(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);d,target,proc,state=self.startup_fixture(root)
            valid=dict(path=str(target),operation="directory_walk",kind="disappeared",errno=2,winerror=3,observed_type=None)
            self.assertTrue(d.owned_qdrant_startup_disappearance(valid))
            for change in(dict(path=str(target/"child")),dict(path=str(target.parent.parent/"1/temp_segments")),dict(path=str(root/"temp_segments")),
                          dict(path=str(target.parents[2]/"other/0/temp_segments")),dict(path=str(target/"../temp_segments")),
                          dict(operation="directory_lstat"),dict(operation="file_lstat"),dict(operation="file_allocation"),dict(errno=13),dict(winerror=2),dict(winerror=5),
                          dict(kind="other"),dict(observed_type="regular_file"),dict(lstat_observed_type="symlink")):
                with self.subTest(change=change):self.assertFalse(d.owned_qdrant_startup_disappearance({**valid,**change}))
            state["exit"]=0;self.assertFalse(d.owned_qdrant_startup_disappearance(valid));state["exit"]=None
            d.process_instances[id(proc)]["creation_filetime"]=222;self.assertFalse(d.owned_qdrant_startup_disappearance(valid))
            d.process_instances[id(proc)]["creation_filetime"]=111;d.save(d.out/"runtime"/D.MARKER,{"unknown":"owner"})
            self.assertFalse(d.owned_qdrant_startup_disappearance(valid));d.disarm_qdrant_startup(proc)

    def test_startup_persistent_missing_and_mixed_unknown_remain_bounded_failures(self):
        for mixed in(False,True):
            with self.subTest(mixed=mixed),tempfile.TemporaryDirectory()as tmp:
                root=Path(tmp);d,target,proc,state=self.startup_fixture(root)
                details=[dict(path=str(target),operation="directory_walk",kind="disappeared",errno=2,winerror=3)]
                if mixed:details.append({**details[0],"path":str(target/"unknown-child")})
                data=dict(files=[],logical_bytes=None,allocated_bytes=None,partial_logical_bytes=12,scan_start_unix_ns=1,scan_end_unix_ns=2,scan_errors=["missing startup root"],scan_error_details=details)
                with patch.object(P,"storage_inventory",side_effect=lambda *args:copy.deepcopy(data))as scans,patch.object(d.finished,"wait"),patch.object(D.time,"monotonic",return_value=100):
                    with self.assertRaisesRegex(RuntimeError,"incomplete whole-root"):d.sample("monitor")
                self.assertEqual(scans.call_count,1 if mixed else 8);self.assertIsNone(d.maximum)
                d.fail("monitor_exception");first=copy.deepcopy(d.first_failure);d.fail("later");self.assertEqual(d.first_failure,first)
                d.disarm_qdrant_startup(proc)

    def test_startup_scope_clear_waits_for_inflight_scan_and_retry(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);d,target,proc,state=self.startup_fixture(root);entered=threading.Event();release=threading.Event();closed=threading.Event();errors=[];calls=[];original=P.storage_inventory
            missing=dict(files=[],logical_bytes=None,allocated_bytes=None,partial_logical_bytes=0,scan_start_unix_ns=1,scan_end_unix_ns=2,scan_errors=["missing"],
                         scan_error_details=[dict(path=str(target),operation="directory_walk",kind="disappeared",errno=2,winerror=3)])
            def inventory(*args):
                calls.append(1)
                if len(calls)==1:entered.set();release.wait(2);return copy.deepcopy(missing)
                return original(*args)
            def scan():
                try:d.sample("monitor")
                except Exception as exc:errors.append(exc)
            def clear():d.disarm_qdrant_startup(proc);closed.set()
            with patch.object(P,"storage_inventory",side_effect=inventory),patch.object(d.finished,"wait"):
                worker=threading.Thread(target=scan);worker.start();self.assertTrue(entered.wait(2));closer=threading.Thread(target=clear);closer.start()
                self.assertFalse(closed.wait(.05));self.assertIsNotNone(d.qdrant_startup_actor);release.set();worker.join(2);closer.join(2)
            self.assertFalse(worker.is_alive());self.assertFalse(closer.is_alive());self.assertEqual(errors,[]);self.assertEqual(len(calls),2);self.assertIsNone(d.qdrant_startup_actor)

    def test_startup_registration_and_linked_temp_root_are_refused(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);d,target,proc,state=self.startup_fixture(root);d.disarm_qdrant_startup(proc)
            with patch.object(D,"popen_creation_time",return_value=(222,None)),self.assertRaisesRegex(RuntimeError,"original process"):
                d.arm_qdrant_startup("qdrant-unit",proc,target)
            self.assertIsNone(d.qdrant_startup_actor);self.assertEqual(d.first_failure["reason"],"startup_process_identity_unconfirmed")
        for link in("junction","hardlink"):
            with self.subTest(link=link),tempfile.TemporaryDirectory()as tmp:
                root=Path(tmp);d,storage=self.wal_fixture(root);d.save(d.out/"runtime"/D.MARKER,d.owner)
                target=d.out/"runtime/qdrant-storage/collections/unit/0/temp_segments";shared=root/"shared";junction=False
                if link=="hardlink":shared.write_bytes(b"shared");os.link(shared,target)
                else:
                    shared.mkdir()
                    try:os.symlink(shared,target,target_is_directory=True)
                    except OSError:
                        if os.name!="nt":raise
                        subprocess.run(["cmd","/c","mklink","/J",str(target),str(shared)],check=True,capture_output=True);junction=True
                try:
                    with self.assertRaisesRegex(RuntimeError,"reparse|symlink|hardlink"):d.prepare_qdrant_startup()
                finally:
                    if junction:os.rmdir(target)

    def test_incomplete_partial_limit_observation_keeps_null_and_cannot_be_washed_by_retry(self):
        for partial in(D.EARLY_STOP,D.HARD_LIMIT):
            with self.subTest(partial=partial),tempfile.TemporaryDirectory()as tmp:
                root=Path(tmp);d,storage=self.wal_fixture(root);work=root/"temp/go-work";work.mkdir(parents=True)
                d.plan["registered_build_dirs"]=["temp/go-work"];d.begin_build_observation("partial-observation")
                detail=dict(path=str(work/"transient"),operation="directory_walk",kind="disappeared",errno=2,winerror=3)
                data=dict(files=[],logical_bytes=None,allocated_bytes=None,partial_logical_bytes=partial,partial_allocated_bytes=None,
                          scan_start_unix_ns=1,scan_end_unix_ns=2,scan_errors=["missing temporary directory"],scan_error_details=[detail])
                with patch.object(P,"storage_inventory",return_value=data)as scanner,patch.object(d.finished,"wait")as wait:
                    with self.assertRaisesRegex(RuntimeError,"partial file sum"):d.sample("monitor")
                self.assertEqual(scanner.call_count,1);wait.assert_not_called()
                first=json.loads((d.out/"samples.jsonl").read_text(encoding="utf-8").splitlines()[0])
                self.assertIsNone(first["logical_bytes"]);self.assertIsNone(first["allocated_bytes"]);self.assertEqual(first["partial_logical_bytes"],partial)
                self.assertEqual(d.first_failure["reason"],"incomplete_scan_partial_limit_observation")
                self.assertFalse(d.first_failure["detail"]["actual_instantaneous_hard_crossing_proven"])
                self.assertEqual(d.maximum_incomplete_partial,partial);self.assertIsNone(d.maximum)
                old=copy.deepcopy(d.first_failure);d.fail("later");self.assertEqual(d.first_failure,old)

    def test_go_build_slow_io_retries_eight_scans_but_unknown_stops_immediately(self):
        for outcome in("recovered","persistent","mixed_unknown"):
            with self.subTest(outcome=outcome),tempfile.TemporaryDirectory()as tmp:
                root=Path(tmp);d,storage=self.wal_fixture(root);work=root/"temp/go-work";work.mkdir(parents=True)
                d.plan["registered_build_dirs"]=["temp/go-work"];d.begin_build_observation("go-slow-scan")
                detail=dict(path=str(work/"TestTransient"),operation="directory_walk",kind="disappeared",errno=2,winerror=3)
                details=[detail]
                if outcome=="mixed_unknown":details.append({**detail,"path":str(root/"not-registered/TestTransient")})
                missing=dict(files=[],logical_bytes=None,allocated_bytes=None,partial_logical_bytes=12,partial_allocated_bytes=16,
                             scan_start_unix_ns=1,scan_end_unix_ns=4800000001,scan_errors=["missing compiler temp"],scan_error_details=details)
                original=P.storage_inventory;calls=[];clock=[100.]
                def slow_scan(*args):
                    calls.append(1);clock[0]+=4.8
                    return copy.deepcopy(missing)if outcome!="recovered"or len(calls)==1 else original(*args)
                with patch.object(P,"storage_inventory",side_effect=slow_scan),patch.object(D.time,"monotonic",side_effect=lambda:clock[0]),patch.object(d.finished,"wait")as waits:
                    if outcome=="recovered":self.assertIsNotNone(d.sample("monitor")["logical_bytes"])
                    else:
                        with self.assertRaisesRegex(RuntimeError,"incomplete whole-root"):d.sample("monitor")
                self.assertEqual(len(calls),2 if outcome=="recovered"else 8 if outcome=="persistent"else 1)
                self.assertEqual(waits.call_count,len(calls)-1)
                first=json.loads((d.out/"samples.jsonl").read_text(encoding="utf-8").splitlines()[0])
                self.assertIsNone(first["logical_bytes"]);self.assertEqual(first["partial_logical_bytes"],12)
                if outcome!="mixed_unknown":
                    event=next(json.loads(line)for line in(d.out/"events.jsonl").read_text(encoding="utf-8").splitlines()if json.loads(line)["event"]=="NONATOMIC_SCAN_RETRY")
                    self.assertTrue(event["scan_io_excluded_from_wait_budget"]);self.assertEqual(event["retry_scan_limit"],8)

    def test_fallback_exit_race_never_kills_a_numeric_pid(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);d,storage=self.wal_fixture(root)
            state={"code":None};killed=[]
            def signal(_):state["code"]=0;raise OSError("exited while signal was attempted")
            proc=SimpleNamespace(pid=12345,poll=lambda:state["code"],send_signal=signal,kill=lambda:killed.append(1))
            with patch.object(D,"popen_creation_time",return_value=(111,None)):d.register_process("unit",proc)
            row=d.stop(proc,"unit")
            self.assertEqual(killed,[]);self.assertFalse(row["forced"]);self.assertEqual(row["exit_code"],0);d.assert_cleanup_safe()

    def test_fallback_identity_mismatch_missing_and_original_handle_change_refuse_cleanup(self):
        for original,current in((111,222),(None,111),(222,111),(111,None)):
            with self.subTest(original=original,current=current),tempfile.TemporaryDirectory()as tmp:
                root=Path(tmp);d,storage=self.wal_fixture(root);state={"code":None};killed=[]
                def signal(_):raise OSError("signal unavailable")
                proc=SimpleNamespace(pid=12345,poll=lambda:state["code"],send_signal=signal,kill=lambda:killed.append(1))
                with patch.object(D,"popen_creation_time",return_value=(111,None)):d.register_process("unit",proc)
                observed={"processes":[dict(creation_filetime=current,error=None)]}
                with patch.object(D,"popen_creation_time",return_value=(original,None)),patch.object(D,"resource_observation",return_value=observed):
                    with self.assertRaisesRegex(RuntimeError,"forced termination refused"):d.stop(proc,"unit")
                self.assertEqual(killed,[]);self.assertEqual(d.first_failure["reason"],"process_instance_identity_unconfirmed")
                state["code"]=0
                with self.assertRaisesRegex(RuntimeError,"cleanup permanently refused"):d.assert_cleanup_safe()
                with self.assertRaisesRegex(RuntimeError,"cleanup permanently refused"):D.cleanup_owned(root,d.out/"runtime",d.owner,d.procs)
                self.assertTrue(storage.exists())

    def test_verified_original_handle_kill_is_attempted_but_descendants_block_cleanup(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);d,storage=self.wal_fixture(root);state={"code":None};killed=[]
            def signal(_):raise OSError("signal unavailable")
            def kill():killed.append("original handle");state["code"]=1
            proc=SimpleNamespace(pid=12345,poll=lambda:state["code"],send_signal=signal,kill=kill,wait=lambda timeout:state["code"])
            with patch.object(D,"popen_creation_time",return_value=(111,None)):d.register_process("unit",proc)
            observed={"processes":[dict(creation_filetime=111,error=None)]}
            with patch.object(D,"popen_creation_time",return_value=(111,None)),patch.object(D,"resource_observation",return_value=observed):row=d.stop(proc,"unit")
            self.assertEqual(killed,["original handle"]);self.assertTrue(row["forced"]);self.assertTrue(row["descendants_unconfirmed"])
            self.assertEqual(d.first_failure["reason"],"forced_descendants_unconfirmed")
            with self.assertRaisesRegex(RuntimeError,"cleanup permanently refused"):D.cleanup_owned(root,d.out/"runtime",d.owner,d.procs)

    def test_owned_build_window_is_explicit_and_real_unlink_keeps_null_first(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);d,storage=self.wal_fixture(root);work=root/"temp/go-work";work.mkdir(parents=True)
            target=work/"compiled.a";target.write_bytes(b"temporary compiler output")
            trigger=work/"!.trigger";trigger.write_bytes(b"trigger")
            detail=dict(path=str(target),operation="file_lstat",kind="disappeared",errno=2,winerror=2)
            self.assertFalse(d.owned_build_disappearance(detail))
            d.plan["registered_build_dirs"]=["temp/go-work"];d.begin_build_observation("go-unit")
            original=P.allocated_file_bytes
            def allocation(path):
                if path==trigger and target.exists():target.unlink()
                return original(path)
            with patch.object(P,"allocated_file_bytes",side_effect=allocation):self.assertIsNotNone(d.sample("monitor")["logical_bytes"])
            first=json.loads((d.out/"samples.jsonl").read_text(encoding="utf-8").splitlines()[0])
            self.assertIsNone(first["logical_bytes"]);self.assertIsNone(first["allocated_bytes"])
            event=next(json.loads(line)for line in(d.out/"events.jsonl").read_text(encoding="utf-8").splitlines()if json.loads(line)["event"]=="NONATOMIC_SCAN_RETRY")
            self.assertEqual(event["retry_kind"],"owned_go_build_temp_churn");self.assertEqual(event["build_observation_label"],"go-unit")
            for change in(dict(path=str(root/"unknown")),dict(errno=13),dict(winerror=5),dict(operation="unknown"),dict(operation="file_allocation")):
                with self.subTest(change=change):self.assertFalse(d.owned_build_disappearance({**detail,**change}))
            d.end_build_observation();self.assertFalse(d.owned_build_disappearance(detail))

    def test_inventory_delta_reconstructs_full_file_identity_and_nulls(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);d,storage=self.wal_fixture(root);d.plan["inventory_deltas"]=True
            target=storage/"retained";target.write_bytes(b"one");first=d.sample("base",full=True)
            target.write_bytes(b"changed");(storage/"added").write_bytes(b"two");second=d.sample("changed",full=True)
            entry=d.result["inventories"][-1];encoded=json.loads((d.out/entry["path"]).read_text(encoding="utf-8"))
            self.assertEqual(encoded["inventory_encoding"],"l3_inventory_delta_v1")
            rebuilt=D.read_inventory(d.out/entry["path"])
            self.assertEqual({f["path"]:f for f in rebuilt["files"]},{f["path"]:f for f in second["files"]})
            self.assertEqual(rebuilt["logical_bytes"],second["logical_bytes"])
            target.unlink();third=d.sample("removed",full=True);last=d.out/d.result["inventories"][-1]["path"]
            self.assertEqual({f["path"]:f for f in D.read_inventory(last)["files"]},{f["path"]:f for f in third["files"]})
            base=d.out/d.result["inventories"][0]["path"];base.write_text("tampered",encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError,"base SHA mismatch"):D.read_inventory(last)

    def test_native_keyword_combined_filters_cover_all_fields_and_beyond_one_page(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);d,storage=self.wal_fixture(root);d.full_source=native_fixture()
            expected=list(F.iter_points(d.full_source,1025));schema={field:dict(data_type="keyword",points=1025)for field in D.NATIVE_KEYWORDS}
            def request(method,route,body=None):
                if method=="GET":return {"result":dict(points_count=1025,payload_schema=schema,indexed_vectors_count=0)}
                matching=[p for p in expected if all(p["payload"][item["key"]]==item["match"]["value"]for item in body["filter"]["must"])]
                offset=body.get("offset",0);items=matching[offset:offset+256];following=offset+256 if offset+256<len(matching)else None
                return {"result":dict(points=[{"id":p["id"]}for p in items],next_page_offset=following)}
            with patch.object(d,"request",side_effect=request):report=d.verify_native_indexes(1025,"unit")
            self.assertEqual(len(report["filter_checks"]),12);self.assertTrue(any(row["pages"]>1 for row in report["filter_checks"][:4]))
            self.assertTrue(all(row["count"]==0 for row in report["filter_checks"][4:]))
            schema["extra_scope"]["data_type"]="integer"
            with patch.object(d,"request",side_effect=request),self.assertRaisesRegex(RuntimeError,"schema/count"):d.verify_native_indexes(1025,"bad")

    def test_native_host_floor_missing_refuses_action_and_keeps_first_failure(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);d,storage=self.wal_fixture(root);d.plan["native_index_bootstrap"]={"fixture":True}
            scan=dict(logical_bytes=0,volume_free_bytes=3*1073741824,resources=dict(host_available_physical_bytes=None))
            with patch.object(d,"sample",return_value=scan),self.assertRaisesRegex(RuntimeError,"host_resource_floor"):
                d.action("write",1,lambda:self.fail("unqualified action ran"))
            self.assertEqual(d.first_failure["reason"],"host_resource_floor")

    def test_retired_scope_uses_only_registered_shards_and_plain_collection_names(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);d,storage=self.wal_fixture(root)
            valid=dict(path=str(storage/"000153.sst"),operation="file_lstat",kind="disappeared",errno=2,winerror=2)
            unknown={**valid,"path":str(d.out/"runtime/qdrant-storage/collections/unit/1/segments/11111111-1111-4111-8111-111111111111/payload_index/000153.sst")}
            self.assertEqual(d.registered_shards,("0",));self.assertIsNone(d.owned_rocksdb_retired_file_kind(unknown))
            for collection in("C:","/",".","..","../unit","unit/extra",str(root)):
                d.collection=collection
                with self.subTest(collection=collection):self.assertIsNone(d.owned_rocksdb_retired_file_kind(valid));self.assertFalse(d.owned_atomicwrite_disappearance([valid]))
            for shards in([0],[True],["01"],["0","0"],["../0"],[]):
                with self.subTest(shards=shards),self.assertRaises(ValueError):D.Diagnostic(P,root,d.out,{"run_id":"unit","group":"bad-shards","registered_shards":shards})

    def test_retired_rocksdb_table_and_metadata_real_unlink_keep_null_then_complete(self):
        names={"000153.sst":"table","000224.log":"wal","MANIFEST-000002":"manifest","OPTIONS-000003":"options",
               "000004.dbtmp":"numeric_temp","000000.dbtmp":"identity_temp","OPTIONS-000005.dbtmp":"options_temp"}
        for name,kind in names.items():
            with self.subTest(name=name),tempfile.TemporaryDirectory()as tmp:
                root=Path(tmp);d,storage=self.wal_fixture(root);target=storage/name;target.write_bytes(b"managed file")
                (storage/"!.trigger").write_bytes(b"trigger");original=P.allocated_file_bytes
                def allocation(path):
                    if path.name=="!.trigger"and target.exists():target.unlink()
                    return original(path)
                with patch.object(P,"allocated_file_bytes",side_effect=allocation):scan=d.sample("monitor")
                self.assertIsNotNone(scan["logical_bytes"])
                samples=[json.loads(x)for x in(d.out/"samples.jsonl").read_text(encoding="utf-8").splitlines()]
                self.assertIsNone(samples[0]["logical_bytes"]);self.assertIsNone(samples[0]["allocated_bytes"])
                self.assertEqual(samples[0]["scan_error_details"][0]["operation"],"file_lstat")
                events=[json.loads(x)for x in(d.out/"events.jsonl").read_text(encoding="utf-8").splitlines()]
                retry=next(e for e in events if e["event"]=="NONATOMIC_SCAN_RETRY")
                self.assertEqual(retry["rocksdb_retired_file_kinds"],[kind])
                self.assertEqual(retry["retry_kind"],"owned_rocksdb_wal_rotation"if kind=="wal"else"owned_rocksdb_table_retirement"if kind=="table"else"owned_rocksdb_retired_file_lifecycle")

    def test_real_sst_allocation_open_enoent_retains_timed_regular_file_witness(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);d,storage=self.wal_fixture(root);target=storage/"000153.sst";target.write_bytes(b"table file")
            original=P.allocated_file_bytes
            def allocation(path):
                if path==target and target.exists():
                    target.unlink();return original(path)if os.name=="nt"else(None,"open_failed_2")
                return original(path)
            with patch.object(P,"allocated_file_bytes",side_effect=allocation):scan=d.sample("monitor")
            self.assertIsNotNone(scan["logical_bytes"])
            first=json.loads((d.out/"samples.jsonl").read_text(encoding="utf-8").splitlines()[0]);detail=first["scan_error_details"][0]
            self.assertIsNone(first["logical_bytes"]);self.assertIsNone(first["allocated_bytes"])
            self.assertEqual(detail["operation"],"file_allocation");self.assertEqual(detail["lstat_observed_type"],"regular_file")
            self.assertTrue(d.allocation_regular_file_witness(detail));self.assertEqual(d.owned_rocksdb_retired_file_kind(detail),"table")

    def test_retired_name_table_is_not_a_general_rocksdb_parser(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);d,storage=self.wal_fixture(root)
            valid=dict(path=str(storage/"000153.sst"),operation="file_lstat",kind="disappeared",errno=2,winerror=2)
            self.assertEqual(d.owned_rocksdb_retired_file_kind(valid),"table")
            self.assertFalse(d.owned_rocksdb_wal_disappearance([valid]))
            bad_names=("000000.sst","0000153.sst","000153.ldb","000153.blob","CURRENT","LOCK","IDENTITY","METADB-000153","LOG","LOG.old.123",
                       "MANIFEST-000000","MANIFEST-0000001","OPTIONS-000000","OPTIONS-000000.dbtmp","OPTIONS-0000001.dbtmp","0000001.dbtmp","000153.SST")
            for name in bad_names:
                with self.subTest(name=name):self.assertIsNone(d.owned_rocksdb_retired_file_kind({**valid,"path":str(storage/name)}))
            for change in(dict(operation="directory_walk"),dict(operation="directory_lstat"),dict(kind="other",errno=13),dict(winerror=5),dict(lstat_nlink=2),
                          dict(lstat_observed_type="directory"),dict(operation="file_allocation"),dict(path=str(storage.parent/"vector_index/000153.sst")),
                          dict(path=str(root/"000153.sst")),dict(path=str(storage/"../payload_index/000153.sst"))):
                with self.subTest(change=change):self.assertIsNone(d.owned_rocksdb_retired_file_kind({**valid,**change}))

    def test_sst_named_junction_and_hardlink_cannot_use_retirement_retry(self):
        for kind in("junction","hardlink"):
            with self.subTest(kind=kind),tempfile.TemporaryDirectory()as tmp:
                root=Path(tmp);d,storage=self.wal_fixture(root);target=storage/"000153.sst";junction=False
                if kind=="hardlink":
                    shared=root/"shared";shared.write_bytes(b"shared");os.link(shared,target)
                else:
                    shared=root/"shared";shared.mkdir();(shared/"keep").write_bytes(b"shared")
                    try:os.symlink(shared,target,target_is_directory=True)
                    except OSError:
                        if os.name!="nt":raise
                        subprocess.run(["cmd","/c","mklink","/J",str(target),str(shared)],check=True,capture_output=True);junction=True
                try:
                    with self.assertRaisesRegex(RuntimeError,"symlink|reparse|hardlink"):d.sample("monitor")
                finally:
                    if junction:os.rmdir(target)

    def test_persistent_sst_missing_and_mixed_unknown_never_pass(self):
        for mixed_unknown in(False,True):
            with self.subTest(mixed_unknown=mixed_unknown),tempfile.TemporaryDirectory()as tmp:
                root=Path(tmp);d,storage=self.wal_fixture(root)
                details=[dict(path=str(storage/"000153.sst"),operation="file_lstat",kind="disappeared",errno=2,winerror=2)]
                if mixed_unknown:details.append({**details[0],"path":str(storage/"CURRENT")})
                data=dict(files=[],logical_bytes=None,allocated_bytes=None,partial_logical_bytes=1,scan_start_unix_ns=1,scan_end_unix_ns=2,scan_errors=["missing table"],scan_error_details=details)
                with patch.object(P,"storage_inventory",side_effect=lambda *a:copy.deepcopy(data))as scans,patch.object(d.finished,"wait"):
                    with self.assertRaisesRegex(RuntimeError,"incomplete whole-root")as error:d.sample("monitor")
                self.assertEqual(scans.call_count,1 if mixed_unknown else 8);self.assertIsNone(d.maximum)
                d.fail("monitor_exception",str(error.exception));first=copy.deepcopy(d.first_failure);d.fail("cleanup_failed");self.assertEqual(d.first_failure,first)

    def test_mixed_approved_retired_file_kinds_have_separate_evidence_labels(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);d,storage=self.wal_fixture(root);original=P.storage_inventory;count=0
            details=[dict(path=str(storage/name),operation="file_lstat",kind="disappeared",errno=2,winerror=2)for name in("000153.sst","000224.log","MANIFEST-000003","OPTIONS-000004.dbtmp")]
            missing=dict(files=[],logical_bytes=None,allocated_bytes=None,scan_start_unix_ns=1,scan_end_unix_ns=2,scan_errors=["unit"],scan_error_details=details)
            def scan(*args):
                nonlocal count
                count+=1;return copy.deepcopy(missing)if count==1 else original(*args)
            with patch.object(P,"storage_inventory",side_effect=scan):self.assertIsNotNone(d.sample("monitor")["logical_bytes"])
            event=next(json.loads(x)for x in(d.out/"events.jsonl").read_text(encoding="utf-8").splitlines()if json.loads(x)["event"]=="NONATOMIC_SCAN_RETRY")
            self.assertEqual(event["retry_kind"],"owned_rocksdb_retired_file_lifecycle")
            self.assertEqual(event["rocksdb_retired_file_kinds"],["manifest","options_temp","table","wal"])

    def wal_fixture(self,root):
        out=root/"out";out.mkdir();(out/"inventory").mkdir()
        storage=out/"runtime/qdrant-storage/collections/unit/0/segments/11111111-1111-4111-8111-111111111111/payload_index"
        storage.mkdir(parents=True);d=D.Diagnostic(P,root,out,{"run_id":"unit","group":"wal"});d.collection="unit"
        return d,storage

    def test_real_owned_wal_unlink_retains_null_before_bounded_rescan(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);d,storage=self.wal_fixture(root);target=storage/"000224.log";target.write_bytes(b"wal data")
            (storage/"!.trigger").write_bytes(b"trigger");original=P.allocated_file_bytes
            def allocation(path):
                if path.name=="!.trigger"and target.exists():target.unlink()
                return original(path)
            with patch.object(P,"allocated_file_bytes",side_effect=allocation):scan=d.sample("monitor")
            self.assertIsNotNone(scan["logical_bytes"])
            first=json.loads((d.out/"samples.jsonl").read_text(encoding="utf-8").splitlines()[0]);self.assertIsNone(first["logical_bytes"]);self.assertIsNone(first["allocated_bytes"])
            self.assertEqual(first["scan_error_details"][0]["operation"],"file_lstat")
            events=[json.loads(x)for x in(d.out/"events.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual(next(e for e in events if e["event"]=="NONATOMIC_SCAN_RETRY")["retry_kind"],"owned_rocksdb_wal_rotation")

    def test_allocation_open_enoent_has_prior_regular_file_witness_and_retries_exact_scope(self):
        for kind in("wal","atomic"):
            with self.subTest(kind=kind),tempfile.TemporaryDirectory()as tmp:
                root=Path(tmp);d,storage=self.wal_fixture(root)
                target=storage/"000224.log"if kind=="wal"else d.out/"runtime/qdrant-storage/collections/unit/0/.atomicwriteABC123/tmpfile.tmp"
                target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(b"known transient")
                original=P.allocated_file_bytes
                def allocation(path):
                    if path==target and target.exists():
                        target.unlink()
                        return original(path)if os.name=="nt"else(None,"open_failed_2")
                    return original(path)
                with patch.object(P,"allocated_file_bytes",side_effect=allocation):scan=d.sample("monitor")
                self.assertIsNotNone(scan["logical_bytes"])
                first=json.loads((d.out/"samples.jsonl").read_text(encoding="utf-8").splitlines()[0]);detail=first["scan_error_details"][0]
                self.assertIsNone(first["logical_bytes"]);self.assertIsNone(first["allocated_bytes"])
                self.assertEqual(detail["operation"],"file_allocation");self.assertEqual(detail["lstat_observed_type"],"regular_file")
                self.assertLessEqual(detail["lstat_started_unix_ns"],detail["lstat_finished_unix_ns"])
                self.assertIsNone(detail["observed_type"])

    def test_wal_matcher_rejects_other_paths_names_types_permissions_and_unregistered_collections(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);d,storage=self.wal_fixture(root);target=storage/"000224.log"
            valid=dict(path=str(target),operation="file_lstat",kind="disappeared",errno=2,winerror=2)
            self.assertTrue(d.owned_rocksdb_wal_disappearance([valid]))
            bad_names=("000000.log","00022.log","0000224.log","000224.sst","000224.LOG","LOG","000224.log.old","١٢٣٤٥٦.log")
            changes=[dict(path=str(target.with_name(n)))for n in bad_names]+[
                dict(operation="directory_walk"),dict(operation="directory_lstat"),dict(errno=13,kind="other"),dict(winerror=5),
                dict(lstat_nlink=2),dict(lstat_observed_type="directory"),dict(operation="file_allocation"),
                dict(path=str(root/"000224.log")),dict(path=str(storage.parent/"vector_index/000224.log")),
                dict(path=str(d.out/"runtime/qdrant-storage/collections/another/0/segments/11111111-1111-4111-8111-111111111111/payload_index/000224.log")),
                dict(path=str(storage.parent.parent/"not-a-uuid/payload_index/000224.log")),dict(path=str(storage/"../payload_index/000224.log"))]
            for change in changes:
                with self.subTest(change=change):self.assertFalse(d.owned_rocksdb_wal_disappearance([{**valid,**change}]))
            witnessed={**valid,"operation":"file_allocation","lstat_observed_type":"regular_file","lstat_nlink":1,"lstat_started_unix_ns":1,"lstat_finished_unix_ns":2}
            self.assertTrue(d.owned_rocksdb_wal_disappearance([witnessed]))
            d.collection=None;self.assertFalse(d.owned_rocksdb_wal_disappearance([valid]))

    def test_persistent_wal_missing_retains_failure_and_check_waits_for_sample_lock(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);d,storage=self.wal_fixture(root)
            data=dict(files=[],logical_bytes=None,allocated_bytes=None,partial_logical_bytes=1,scan_start_unix_ns=1,scan_end_unix_ns=2,scan_errors=["missing WAL"],
                      scan_error_details=[dict(path=str(storage/"000224.log"),operation="file_lstat",kind="disappeared",errno=2,winerror=2)])
            with patch.object(P,"storage_inventory",side_effect=lambda *a:copy.deepcopy(data))as scans,patch.object(d.finished,"wait"):
                with self.assertRaisesRegex(RuntimeError,"incomplete whole-root")as error:d.sample("monitor")
            self.assertEqual(scans.call_count,8);self.assertIsNone(d.maximum)
            d.fail("monitor_exception",str(error.exception));original=copy.deepcopy(d.first_failure);d.fail("cleanup_failed")
            self.assertEqual(d.first_failure,original)
            fresh=D.Diagnostic(P,root,d.out,{"run_id":"unit","group":"gate"});entered=threading.Event();completed=threading.Event()
            def checker():entered.set();fresh.check();completed.set()
            with fresh.lock:
                thread=threading.Thread(target=checker);thread.start();self.assertTrue(entered.wait(1));self.assertFalse(completed.is_set())
            thread.join(1);self.assertTrue(completed.is_set())

    def test_wal_named_junction_is_rejected_before_retry(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);d,storage=self.wal_fixture(root);shared=root/"shared";shared.mkdir();(shared/"keep").write_bytes(b"shared");link=storage/"000224.log";junction=False
            try:
                try:os.symlink(shared,link,target_is_directory=True)
                except OSError:
                    if os.name!="nt":raise
                    subprocess.run(["cmd","/c","mklink","/J",str(link),str(shared)],check=True,capture_output=True);junction=True
                with self.assertRaisesRegex(RuntimeError,"symlink|reparse"):d.sample("monitor")
                self.assertEqual((shared/"keep").read_bytes(),b"shared")
            finally:
                if junction:os.rmdir(link)

    def test_allocation_permission_and_query_failure_are_not_relabelled_missing(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);(root/"value").write_bytes(b"abc")
            for error in("open_failed_5","allocation_query_failed_2"):
                with self.subTest(error=error),patch.object(P,"allocated_file_bytes",return_value=(None,error)):
                    sample=P.storage_inventory(root,"unit")
                self.assertEqual(sample["logical_bytes"],3);self.assertIsNone(sample["allocated_bytes"])
                self.assertEqual(sample["scan_error_details"],[]);self.assertEqual(sample["files"][0]["allocation_error"],error)

    def test_mixed_known_wal_and_atomic_errors_recover_but_unknown_errors_do_not(self):
        for unknown in(False,True):
            with self.subTest(unknown=unknown),tempfile.TemporaryDirectory()as tmp:
                root=Path(tmp);d,storage=self.wal_fixture(root);original=P.storage_inventory
                details=[dict(path=str(storage/"000224.log"),operation="file_lstat",kind="disappeared",errno=2,winerror=2),
                         dict(path=str(d.out/"runtime/qdrant-storage/collections/unit/0/.atomicwriteABC123/tmpfile.tmp"),operation="file_lstat",kind="disappeared",errno=2,winerror=2)]
                if unknown:details[-1]["path"]=str(storage/"ordinary.json")
                missing=dict(files=[],logical_bytes=None,allocated_bytes=None,scan_start_unix_ns=1,scan_end_unix_ns=2,scan_errors=["unit"],scan_error_details=details)
                count=0
                def scan(*args):
                    nonlocal count
                    count+=1
                    return copy.deepcopy(missing)if count==1 else original(*args)
                with patch.object(P,"storage_inventory",side_effect=scan):
                    if unknown:
                        with self.assertRaises(RuntimeError):d.sample("monitor")
                    else:self.assertIsNotNone(d.sample("monitor")["logical_bytes"])
                self.assertEqual(count,1 if unknown else 2)

    def test_real_atomicwrite_directory_commit_retains_null_before_rescan(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);out=root/"out";out.mkdir();(out/"inventory").mkdir();storage=out/"runtime/qdrant-storage/collections/unit/0";storage.mkdir(parents=True)
            temporary=storage/".atomicwriteABC123";temporary.mkdir();(temporary/"tmpfile.tmp").write_bytes(b"native config")
            d=D.Diagnostic(P,root,out,{"run_id":"unit","group":"atomic"});d.collection="unit";original=Path.lstat;moved=False
            def lstat(path,*args,**kwargs):
                nonlocal moved
                if path==temporary and not moved:
                    moved=True;(temporary/"tmpfile.tmp").rename(storage/"shard_config.json");os.rmdir(temporary)
                return original(path,*args,**kwargs)
            with patch.object(Path,"lstat",new=lstat):scan=d.sample("monitor")
            self.assertIsNotNone(scan["logical_bytes"]);self.assertIsNone(d.first_failure)
            samples=[json.loads(line)for line in(out/"samples.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertIsNone(samples[0]["logical_bytes"]);self.assertIsNone(samples[0]["allocated_bytes"])
            self.assertEqual(samples[0]["scan_error_details"][0]["operation"],"directory_lstat")
            self.assertEqual(samples[0]["scan_error_details"][0]["entry_classification"],"walk_directory")
            self.assertIsNone(samples[0]["scan_error_details"][0]["observed_type"])
            events=[json.loads(line)for line in(out/"events.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual(next(e for e in events if e["event"]=="NONATOMIC_SCAN_RETRY")["retry_kind"],"owned_qdrant_atomicwrite")

    def test_atomicwrite_scope_cannot_allow_ordinary_directories_permissions_or_other_files(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);out=root/"out";d=D.Diagnostic(P,root,out,{"run_id":"unit","group":"atomic"});d.collection="unit"
            path=out/"runtime/qdrant-storage/collections/unit/0/.atomicwriteABC123"
            valid=dict(kind="disappeared",errno=2,winerror=2,path=str(path),operation="file_lstat")
            self.assertTrue(d.owned_atomicwrite_disappearance([valid]))
            self.assertTrue(d.owned_atomicwrite_disappearance([{**valid,"operation":"directory_lstat"}]))
            self.assertTrue(d.owned_atomicwrite_disappearance([{**valid,"operation":"directory_walk"}]))
            self.assertTrue(d.owned_atomicwrite_disappearance([{**valid,"path":str(path/"tmpfile.tmp")}]))
            defects=[dict(path=str(path.with_name("ordinary-dir")),operation="directory_walk"),dict(errno=13,kind="other"),dict(winerror=5),
                     dict(path=str(path.with_name("ordinary.json"))),dict(path=str(root/"main/.atomicwriteABC123")),
                     dict(path=str(out/"runtime/qdrant-storage/collections/another/0/.atomicwriteABC123")),dict(path=None),
                     dict(path=str(path/"other.tmp")),dict(path=str(path/"tmpfile.tmp"),operation="directory_walk"),
                     dict(path=str(path.with_name(".atomicwriteTOOLONG"))),dict(path=str(path/"../escape/.atomicwriteABC123"))]
            for change in defects:
                with self.subTest(change=change):self.assertFalse(d.owned_atomicwrite_disappearance([{**valid,**change}]))

    def test_atomicwrite_named_junction_is_rejected_before_retry(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);out=root/"out";out.mkdir();(out/"inventory").mkdir();storage=out/"runtime/qdrant-storage/collections/unit/0";storage.mkdir(parents=True)
            shared=root/"shared";shared.mkdir();(shared/"keep").write_bytes(b"shared")
            link=storage/".atomicwriteABC123";junction=False
            try:
                try:os.symlink(shared,link,target_is_directory=True)
                except OSError:
                    if os.name!="nt":raise
                    subprocess.run(["cmd","/c","mklink","/J",str(link),str(shared)],check=True,capture_output=True);junction=True
                d=D.Diagnostic(P,root,out,{"run_id":"unit","group":"atomic"});d.collection="unit"
                with self.assertRaisesRegex(RuntimeError,"symlink|reparse"):d.sample("monitor")
                self.assertEqual((shared/"keep").read_bytes(),b"shared")
            finally:
                if junction:os.rmdir(link)

    def test_persistent_atomicwrite_missing_never_becomes_a_complete_budget(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);out=root/"out";out.mkdir();(out/"inventory").mkdir();d=D.Diagnostic(P,root,out,{"run_id":"unit","group":"atomic"});d.collection="unit"
            data=dict(files=[],logical_bytes=None,allocated_bytes=None,partial_logical_bytes=1,scan_start_unix_ns=1,scan_end_unix_ns=2,
                      scan_errors=["missing atomic file"],scan_error_details=[dict(kind="disappeared",errno=2,winerror=2,operation="file_lstat",path=str(out/"runtime/qdrant-storage/collections/unit/0/.atomicwriteABC123"))])
            with patch.object(P,"storage_inventory",side_effect=lambda *args:copy.deepcopy(data))as scans,patch.object(d.finished,"wait"):
                with self.assertRaisesRegex(RuntimeError,"incomplete whole-root"):d.sample("monitor")
            self.assertEqual(scans.call_count,8);self.assertIsNone(d.maximum)

    def test_tolerance_cannot_be_relaxed_after_observation(self):
        with tempfile.TemporaryDirectory()as tmp:
            for tolerance in (3e-6,1e-4,True):
                with self.subTest(tolerance=tolerance),self.assertRaisesRegex(ValueError,"frozen"):
                    D.Diagnostic(P,Path(tmp),Path(tmp),{"run_id":"unit","group":"unit","vector_tolerance":tolerance})

    def test_full_payload_stream_checks_beyond_1000_and_preserves_all_business_fields(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);source=native_fixture();actual=list(F.iter_points(source,1025));d=D.Diagnostic(P,root,root,{"run_id":"unit","group":"full"})
            d.full_source=source;d.url="http://unit.invalid";d.collection="unit"
            def post(url,json,timeout):
                start=json.get("offset",0);stop=min(start+256,len(actual))
                return SimpleNamespace(raise_for_status=lambda:None,json=lambda:{"result":{"points":actual[start:stop],"next_page_offset":stop if stop<len(actual)else None}})
            with patch.object(d,"get_info",return_value={"points_count":1025,"segments_count":1,"indexed_vectors_count":0,"payload_schema":{}}),patch.object(P.requests,"post",side_effect=post)as calls:
                report=d.verify_full_payload(1025,"points_1025")
            self.assertEqual(report["actual_count"],1025);self.assertEqual(report["unique_id_count"],1025);self.assertEqual(report["scroll_pages"],5)
            self.assertEqual(calls.call_count,5);self.assertEqual(report["actual_distribution"],report["expected_distribution"])
            self.assertEqual(report["actual_fingerprints"]["payloads_sha256"],report["expected_fingerprints"]["payloads_sha256"])
            actual[-1]["payload"]["expires_at"]+=1
            with patch.object(d,"get_info",return_value={"points_count":1025}),patch.object(P.requests,"post",side_effect=post):
                with self.assertRaisesRegex(RuntimeError,"full native payload differs"):d.verify_full_payload(1025,"tampered_tail")

    def test_full_payload_rejects_duplicate_ids_truncation_and_nonfinite_vectors(self):
        for defect in("duplicate","truncated","nan","tolerance"):
            with self.subTest(defect=defect),tempfile.TemporaryDirectory()as tmp:
                root=Path(tmp);source=native_fixture();actual=list(F.iter_points(source,4));d=D.Diagnostic(P,root,root,{"run_id":"unit","group":"full"})
                d.full_source=source;d.url="http://unit.invalid";d.collection="unit"
                if defect=="duplicate":actual[-1]["id"]=actual[0]["id"]
                elif defect=="truncated":actual.pop()
                elif defect=="nan":actual[-1]["vector"][0]=float("nan")
                else:actual[-1]["vector"][0]+=3e-6
                with patch.object(d,"get_info",return_value={"points_count":4}),patch.object(P,"iter_points",return_value=iter(actual)):
                    with self.assertRaises(RuntimeError):d.verify_full_payload(4,"unit")

    def test_resource_missing_stays_null_and_true_zero_cpu_is_preserved(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);d=D.Diagnostic(P,root,root,{"run_id":"unit","group":"resource"})
            base={"sample_unix_ns":1,"host_available_physical_bytes":None,"host_total_physical_bytes":None,"host_error":"unit_missing",
                  "processes":[dict(pid=1,label="unit",alive=True,creation_filetime=1,cpu_seconds=0.0,working_set_bytes=0,peak_working_set_bytes=0,error=None)]}
            second=copy.deepcopy(base);second["processes"][0]["cpu_seconds"]=.25
            with patch.object(D,"resource_observation",side_effect=[base,second]),patch.object(D.time,"monotonic_ns",side_effect=[1000000000,2000000000]):
                first=d.resources();later=d.resources()
            self.assertIsNone(first["host_available_physical_bytes"]);self.assertEqual(first["processes"][0]["cpu_seconds"],0.0)
            self.assertIsNone(first["processes"][0]["cpu_percent_one_core"]);self.assertEqual(later["processes"][0]["cpu_percent_one_core"],25.0)

    def plan(self, root):
        return dict(run_id="unit", group="baseline", collection="sdunit", seed_path=str(root/"seeds.json"),
                    qdrant_sha256=D.sha(root/"binary"), configuration={}, http_port=49610, grpc_port=49611,
                    collection_request={"vectors":{"size":512,"distance":"Cosine"}}, point_counts=[4],
                    estimates=dict(startup=10,create=10,write=10,index=10,settle=10,restart=10,delete=10))

    def fixture(self, root):
        (root/"binary").write_bytes(b"unit fixture; not executable")
        (root/"seeds.json").write_text(json.dumps(dict(points=[dict(id=i,vector=[1.0]+[0.0]*511,payload={"unit":True})for i in range(4)],
                                                     provenance={"unit_fixture":True})))
        return self.plan(root)

    def test_entire_root_includes_reports_outside_runtime_and_excludes_shared(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent=Path(tmp);root=parent/"owned";root.mkdir();(root/"main").mkdir();(root/"runs").mkdir()
            (root/"main/report").write_bytes(b"12345");(root/"runs/data").write_bytes(b"abc")
            (parent/"model").write_bytes(b"x"*100)
            scan=P.storage_inventory(root,"unit")
            self.assertEqual(scan["logical_bytes"],8)
            self.assertEqual(scan["file_count"],2)
            self.assertLessEqual(scan["scan_start_unix_ns"],scan["scan_end_unix_ns"])
            self.assertTrue(all(f["st_nlink"]==1 for f in scan["files"]))

    def test_directory_link_never_traversed(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent=Path(tmp);root=parent/"owned";root.mkdir();outside=parent/"shared";outside.mkdir()
            (outside/"keep").write_bytes(b"must survive")
            junction=False
            try:
                try:os.symlink(outside,root/"link",target_is_directory=True)
                except OSError:
                    if os.name!="nt":raise
                    subprocess.run(["cmd","/c","mklink","/J",str(root/"link"),str(outside)],check=True,capture_output=True)
                    junction=True
                with self.assertRaisesRegex(RuntimeError,"reparse|symlink"):
                    P.storage_inventory(root,"unit")
            finally:
                if junction:os.rmdir(root/"link")
            self.assertEqual((outside/"keep").read_bytes(),b"must survive")

    def test_real_hardlink_refuses_cleanup_and_remains_identified(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);runtime=root/"runtime";runtime.mkdir();data=runtime/"qdrant-storage";data.mkdir()
            shared=root/"external";shared.write_bytes(b"keep")
            os.link(shared,data/"linked")
            owner={"run_id":"unit"};P.save(runtime/D.MARKER,owner)
            scan=P.storage_inventory(root,"unit")
            links=[f for f in scan["files"]if f["st_nlink"]==2]
            self.assertEqual(len(links),2)
            self.assertEqual(len({f["file_id"]for f in links}),1)
            with self.assertRaisesRegex(RuntimeError,"hardlink"):
                D.cleanup_owned(root,runtime,owner,[])
            self.assertTrue((data/"linked").exists());self.assertEqual(shared.read_bytes(),b"keep")

    def test_missing_allocation_stays_null(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/"file").write_bytes(b"abc")
            with patch.object(P,"allocated_file_bytes",return_value=(None,"denied")):
                scan=P.storage_inventory(root,"unit")
            self.assertEqual(scan["logical_bytes"],3);self.assertIsNone(scan["allocated_bytes"])

    def test_unknown_runtime_or_owner_and_live_process_prevent_deletion(self):
        for kind in ("unknown","owner","live"):
            with self.subTest(kind=kind),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);runtime=root/"runtime";runtime.mkdir();data=runtime/"qdrant-storage";data.mkdir()
                (data/"keep").write_bytes(b"data")
                owner={"run_id":"unit"};P.save(runtime/D.MARKER,owner if kind!="owner" else {"run_id":"another"})
                if kind=="unknown":(runtime/"unknown").mkdir()
                procs=[("unit",SimpleNamespace(poll=lambda:None))]if kind=="live" else []
                with self.assertRaises(RuntimeError):D.cleanup_owned(root,runtime,owner,procs)
                self.assertTrue((data/"keep").exists())

    def test_cleanup_removes_only_registered_storage_after_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);runtime=root/"runtime";runtime.mkdir();(runtime/"qdrant-storage").mkdir()
            (runtime/"qdrant-storage/file").write_bytes(b"data");(runtime/"qdrant.yaml").write_bytes(b"config")
            owner={"run_id":"unit"};P.save(runtime/D.MARKER,owner)
            report=D.cleanup_owned(root,runtime,owner,[("unit",SimpleNamespace(poll=lambda:0))])
            self.assertEqual(report["removed"],["qdrant-storage"])
            self.assertFalse((runtime/"qdrant-storage").exists());self.assertTrue((runtime/"qdrant.yaml").exists())

    def test_first_budget_failure_survives_later_errors_and_callback_not_started(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);out=root/"out";out.mkdir();d=D.Diagnostic(P,root,out,{"run_id":"unit","group":"unit"})
            with patch.object(d,"sample",return_value={"logical_bytes":D.HARD_LIMIT-100}),patch.object(d,"event"),patch("builtins.print") as callback:
                with self.assertRaisesRegex(RuntimeError,"action_budget_refused"):
                    d.action("allocation",101,callback)
                callback.assert_not_called()
            original=d.first_failure.copy();d.fail("later_cleanup_error")
            self.assertEqual(d.first_failure,original)

    def test_monitor_exception_is_a_failure_not_a_silent_thread_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);out=root/"out";out.mkdir();d=D.Diagnostic(P,root,out,{"run_id":"unit","group":"unit","sample_interval_seconds":.001})
            with patch.object(d,"sample",side_effect=OSError("scan denied")):
                d.start_monitor();self.assertTrue(d.abort.event.wait(2));d.finished.set();d.monitor.join(2)
            self.assertEqual(d.first_failure["reason"],"monitor_exception")
            self.assertFalse(d.monitor.is_alive())

    def test_incomplete_logical_scan_cannot_pass_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);out=root/"out";out.mkdir();d=D.Diagnostic(P,root,out,{"run_id":"unit","group":"unit"})
            with patch.object(P,"storage_inventory",return_value={"files":[],"logical_bytes":None,"allocated_bytes":None,"scan_errors":["denied"],"scan_start_unix_ns":1,"scan_end_unix_ns":2}):
                with self.assertRaisesRegex(RuntimeError,"incomplete whole-root"):
                    d.sample("unit")

    def test_real_disappearance_is_retained_null_then_complete_before_next_action(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);out=root/"out";out.mkdir();(out/"inventory").mkdir()
            (root/"a").write_bytes(b"a");(root/"b").write_bytes(b"will be removed")
            d=D.Diagnostic(P,root,out,{"run_id":"unit","group":"unit"});d.transition_kind="delete";d.transition.set()
            original=P.allocated_file_bytes
            def allocation(path):
                if path.name=="a" and (root/"b").exists():(root/"b").unlink()
                return original(path)
            with patch.object(P,"allocated_file_bytes",side_effect=allocation):scan=d.sample("delete",full=True)
            self.assertIsNotNone(scan["logical_bytes"])
            samples=[json.loads(line)for line in (out/"samples.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertIsNone(samples[0]["logical_bytes"]);self.assertIsNone(samples[0]["allocated_bytes"])
            self.assertEqual(samples[0]["scan_error_details"][0]["errno"],2)
            self.assertEqual(samples[0]["scan_error_details"][0]["kind"],"disappeared")
            self.assertIsNotNone(samples[-1]["logical_bytes"])
            with self.assertRaisesRegex(RuntimeError,"new allocation action refused"):
                d.action("collection_created",1,lambda:self.fail("must not start"))
            self.assertIsNone(d.first_failure)

    def test_persistent_missing_and_other_error_are_never_successful_samples(self):
        for kind,errno in (("disappeared",2),("other",13)):
            with self.subTest(kind=kind),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);out=root/"out";out.mkdir();(out/"inventory").mkdir()
                d=D.Diagnostic(P,root,out,{"run_id":"unit","group":"unit"});d.transition_kind="delete";d.transition.set()
                data=dict(files=[],logical_bytes=None,allocated_bytes=None,partial_logical_bytes=17,scan_errors=["unit"],
                          scan_start_unix_ns=1,scan_end_unix_ns=2,scan_error_details=[dict(kind=kind,errno=errno,path="unit",operation="stat")])
                with patch.object(P,"storage_inventory",side_effect=lambda *a:copy.deepcopy(data))as inventory,patch.object(d.finished,"wait"):
                    with self.assertRaisesRegex(RuntimeError,"incomplete whole-root"):d.sample("delete",full=True)
                self.assertEqual(inventory.call_count,8 if kind=="disappeared"else 1)
                self.assertIsNone(d.maximum)
                samples=[json.loads(line)for line in (out/"samples.jsonl").read_text(encoding="utf-8").splitlines()]
                self.assertTrue(all(s["logical_bytes"]is None and s["allocated_bytes"]is None for s in samples))

    def test_early_stop_and_hard_limit_are_distinct_and_never_raised(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);out=root/"out";out.mkdir()
            with self.assertRaises(ValueError):D.Diagnostic(P,root,out,{"run_id":"unit","group":"unit","early_stop_bytes":D.EARLY_STOP+1})
            for size,reason in ((D.EARLY_STOP,"early_stop_threshold"),(D.HARD_LIMIT+1,"hard_budget_exceeded")):
                d=D.Diagnostic(P,root,out,{"run_id":"unit","group":"unit"})
                scan=dict(files=[],logical_bytes=size,allocated_bytes=None,scan_start_unix_ns=1,scan_end_unix_ns=2)
                with patch.object(P,"storage_inventory",return_value=scan):d.sample("unit")
                self.assertEqual(d.first_failure["reason"],reason)

    def test_final_event_failure_refuses_otherwise_complete_group(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);plan=self.fixture(root);out=root/"run";d=D.Diagnostic(P,root,out,plan)
            class Proc:
                pid=123456;code=None
                def poll(self):return self.code
                def send_signal(self,which):self.code=0
                def wait(self,timeout=None):return self.code
            group=SimpleNamespace(spawn=lambda *a,**kw:Proc())
            original=d.event
            def event(name,**fields):
                if name=="DIAGNOSTIC_FINAL":
                    with patch.object(Path,"open",side_effect=OSError("final write denied")):
                        return original(name,**fields)
                return original(name,**fields)
            with patch.object(P.H,"qdrant_binary",return_value=root/"binary"),patch.object(P.H,"ProcessGroup",return_value=group),\
                    patch.object(P.H.PortMap,"check_free"),patch.object(P.H,"wait_http"),patch.object(d,"start_monitor"),\
                    patch.object(D,"popen_creation_time",return_value=(111,None)),\
                    patch.object(d,"request",return_value={}),patch.object(d,"get_info"),patch.object(d,"settle"),patch.object(d,"recover"),patch.object(d,"event",side_effect=event):
                with self.assertRaisesRegex(RuntimeError,"event_write_failed"):d.run()
            summary=json.loads((out/"summary.json").read_text())
            self.assertTrue(summary["required_stages_complete"])
            self.assertFalse(summary["admitted"]);self.assertEqual(summary["first_failure"]["reason"],"event_write_failed")

    def test_single_point_batches_preserve_ids_payload_order_and_budget_each_put(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);plan=self.fixture(root);plan.update(write_batch_size=1,point_counts=[4,16]);out=root/"run";d=D.Diagnostic(P,root,out,plan)
            class Proc:
                pid=123456;code=None
                def poll(self):return self.code
                def send_signal(self,which):self.code=0
                def wait(self,timeout=None):return self.code
            group=SimpleNamespace(spawn=lambda *a,**kw:Proc());written=[]
            def request(method,route,body=None):
                if method=="PUT" and "/points?"in route:written.append(body["points"])
                return {}
            with patch.object(P.H,"qdrant_binary",return_value=root/"binary"),patch.object(P.H,"ProcessGroup",return_value=group),\
                    patch.object(P.H.PortMap,"check_free"),patch.object(P.H,"wait_http"),patch.object(d,"start_monitor"),\
                    patch.object(D,"popen_creation_time",return_value=(111,None)),\
                    patch.object(d,"request",side_effect=request),patch.object(d,"get_info"),patch.object(d,"settle"),patch.object(d,"recover"):
                result=d.run()
            self.assertTrue(result["admitted"]);self.assertEqual([batch[0]["id"]for batch in written],list(range(1,17)))
            self.assertTrue(all(len(batch)==1 for batch in written))
            self.assertEqual([batch[0]["payload"]["storage_replica_ordinal"]for batch in written],[i//4 for i in range(16)])
            events=[json.loads(line)for line in (out/"events.jsonl").read_text(encoding="utf-8").splitlines()]
            estimates=[e for e in events if e["event"]=="BUDGET_ESTIMATE"and "_batch_"in e["stage"]]
            self.assertEqual(len(estimates),16)
            self.assertTrue(all(e["needed_bytes"]==plan["estimates"]["write"]for e in estimates))

    def test_layout_capture_reuses_scan_limits_count_and_compact_preserves_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);out=root/"out";out.mkdir();(out/"inventory").mkdir()
            d=D.Diagnostic(P,root,out,{"run_id":"unit","group":"unit","capture_layout_changes":True,"layout_capture_limit":1,"compact_inventory":True})
            d.capture_active=True;d.last_layout=set()
            scans=[]
            for index in (1,2):
                file=dict(path=f"runtime/qdrant-storage/collections/c/0/segments/s{index}/data",logical_bytes=123,allocated_bytes=None,attributes=0,st_nlink=1)
                scans.append(dict(files=[file],logical_bytes=123,allocated_bytes=None,scan_start_unix_ns=index,scan_end_unix_ns=index+1))
            with patch.object(P,"storage_inventory",side_effect=scans)as scan:
                d.sample("monitor");d.sample("monitor")
            self.assertEqual(scan.call_count,2);self.assertEqual(d.capture_count,1);self.assertEqual(d.capture_dropped,1)
            path=out/d.result["inventories"][0]["path"];raw=path.read_text(encoding="utf-8")
            self.assertNotIn("\n",raw);self.assertEqual(json.loads(raw)["files"],scans[0]["files"])
            self.assertEqual(D.sha(path),d.result["inventories"][0]["sha256"])

    def test_green_without_real_vector_or_payload_index_cannot_finish_index_stage(self):
        for indexed,schema in ((0,{"question":{"data_type":"keyword"}}),(256,{})):
            with self.subTest(indexed=indexed,schema=schema),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);out=root/"out";out.mkdir()
                d=D.Diagnostic(P,root,out,{"run_id":"unit","group":"unit","flush_observation_seconds":0})
                info=dict(status="green",optimizer_status="ok",points_count=256,segments_count=2,indexed_vectors_count=indexed,payload_schema=schema)
                with patch.object(d,"get_info",return_value=info),patch.object(d,"event"),patch.object(d.finished,"wait"),\
                        patch.object(D.time,"monotonic",side_effect=[0,0,1,20]):
                    with self.assertRaisesRegex(RuntimeError,"did not reach"):
                        d.settle("indexed",require_index=True,payload_indexes={"question":"keyword"})

    def test_recovery_hashes_cover_all_points_and_keep_float_tolerance_explicit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);out=root/"out";out.mkdir();d=D.Diagnostic(P,root,out,{"run_id":"unit","group":"unit"});d.url="http://unit.invalid";d.collection="unit"
            expected=[dict(id=i,vector=[.5,1.0],payload={"source":i})for i in range(1,7)]
            actual=copy.deepcopy(expected);actual[-1]["vector"][0]+=.00000001
            with patch.object(d,"get_info",return_value={"points_count":6}),patch.object(P,"points",return_value=actual):d.recover(expected)
            report=json.loads((out/"recovery.json").read_text(encoding="utf-8"))
            self.assertEqual(report["expected_payload_ids_sha256"],report["actual_payload_ids_sha256"])
            self.assertNotEqual(report["expected_points_canonical_sha256"],report["actual_points_canonical_sha256"])
            self.assertLess(report["max_vector_absolute_error"],report["tolerance"]);self.assertTrue(report["all_points_compared"])
            actual[-1]["payload"]={"source":"wrong"}
            with patch.object(d,"get_info",return_value={"points_count":6}),patch.object(P,"points",return_value=actual):
                with self.assertRaisesRegex(RuntimeError,"identity/payload"):d.recover(expected)


if __name__=="__main__":unittest.main()
