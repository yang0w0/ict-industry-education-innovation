import base64
import copy
from email.message import Message
from email.utils import formatdate
import gzip
import hashlib
import io
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
import tempfile
import threading
import time
import unittest
from unittest import mock
from types import SimpleNamespace

import perf_day_sources as S


def body(text="full answer", created=1700000000):
    return dict(id="real-origin-id", model="test-model", object="chat.completion", created=created,
        choices=[dict(index=0, message=dict(role="assistant", content=text), finish_reason="stop")],
        usage=dict(prompt_tokens=3, completion_tokens=77, total_tokens=80))


def identity(index, stage="source"):
    return dict(run_id="run", batch_id="batch", arm="O", stage=stage, client_id="original-client",
                trace_index=index, original_trace_i=index, intent_id="S1")


def point(value=None):
    value = body() if value is None else value
    now = int(time.time())
    payload = dict(entry_kind="routecache_semantic", profile_identity_version="v2", question="a real question",
        evidence="", session="", slots={}, content_type="application/json", stored_at=now-1, expires_at=now+600,
        value=base64.b64encode(S.canonical(value)).decode(), provider_extra={"retained": True})
    payload.update({key: "actual-" + key for key in S.NATIVE_SCOPES})
    return dict(id="4e7bca7b-3439-4356-8af6-737894d35590", payload=payload, vector=[1.0] + [0.0]*511)


def limits():
    return S.SourceLimits(32, 32, 32, 64, 256, 32, 2097152, 8388608, 512)


def consumer():
    return S.NativeCaptureConsumer(limits(), collection="owned", code_edge_policy="unique_normal_store_enqueue_value_scope_plus_frozen_worker_path")


class Records:
    def __init__(self):
        self.rows, self.sequence = [], 0
        self.started = time.time_ns()

    def record(self, kind, operation, **fields):
        self.sequence += 1
        row = dict(schema="perf_day_native_capture_v1", clock_id="actual-proxy-clock", sequence_id=self.sequence,
            event_id=f"actual-proxy-clock:{self.sequence}", kind=kind, operation_id=operation,
            event_monotonic_ns=self.sequence*1000, event_unix_ns=self.started+self.sequence*1000000, **fields)
        self.rows.append(row)
        return row["event_id"]

    def operation(self, method, path, request, response, status=200):
        op = "op" + str(self.sequence)
        def entity(value):
            raw = S.canonical(value)
            return dict(headers=[], body_base64=base64.b64encode(raw).decode(), body_bytes=len(raw), body_sha256=hashlib.sha256(raw).hexdigest())
        req = self.record("native_request", op, method=method, target_path=path, **entity(request))
        resp = self.record("native_response", op, request_event_id=req, status=status, **entity(response))
        self.record("native_transport_closed", op, request_event_id=req, response_event_id=resp, error=None)
        return resp

    def summary(self):
        return dict(clock_id="actual-proxy-clock", capture_valid=True, closed=True, events=self.sequence,
                    written=self.sequence, events_dropped=0, first_failure=None)


def observe_origin(ledger, p, records, origin_id="origin1", request_id=0):
    raw = base64.b64decode(p["payload"]["value"])
    scopes = {key:p["payload"][key] for key in S.NATIVE_SCOPES}
    lookup = {key: "actual-"+key for key in S.LOOKUP_INPUTS}
    enqueue = dict(full_value_sha256=hashlib.sha256(raw).hexdigest(), value_bytes=len(raw), queue_input_scopes=scopes,
                   accepted=True, value_available_before_queue_unix_ns=records.started-1000,
                   persisted=None, visible=None, actual_point_id=None)
    ledger.observe_origin(origin_id=origin_id, request_identity=identity(request_id), body=S.json_value(raw),
                          lookup_inputs=lookup, diagnostic_enqueue=enqueue, evidence_ref="actual-gateway-log-row")
    return lookup


def selected(p, snapshot):
    return dict(actual_point_id=p["id"], value_sha256=hashlib.sha256(base64.b64decode(p["payload"]["value"])).hexdigest(),
        selected_scopes={key:p["payload"][key] for key in S.NATIVE_SCOPES}, query_scopes={key:p["payload"][key] for key in S.NATIVE_SCOPES},
        stored_at_unix_ns=p["payload"]["stored_at"]*1000000000, expires_at_unix_ns=p["payload"]["expires_at"]*1000000000,
        snapshot_check_unix_ns=snapshot, unexpired_at_snapshot=True, eligibility_checked_at_unix_ns=None,
        selected_session_observed=False, selected_session_sha256=None)


class ParserTests(unittest.TestCase):
    def test_real_null_empty_role_created_sequence_and_max512(self):
        chunks = [dict(id="origin", model="test-model", created=101, choices=[dict(index=0,delta=dict(role="assistant",content=None),finish_reason=None)]),
            dict(id="origin", model="test-model", created=102, choices=[dict(index=0,delta=dict(role="",content="完整答案"),finish_reason=None)]),
            dict(id="origin", model="test-model", created=102, choices=[dict(index=0,delta=dict(role="",content=None),finish_reason="stop")]),
            dict(id="origin", model="test-model", created=102,choices=[], usage=body()["usage"], provider_unknown={"kept":True})]
        wire = b"".join(b"data: "+S.canonical(chunk)+b"\n\n" for chunk in chunks)+b"data: [DONE]\n\n"
        result = S.parse_complete_sse(wire, limit=10000, max_output_units=512)
        self.assertEqual(result["body"]["created"], 102)
        self.assertEqual(result["body"]["choices"][0]["message"]["content"], "完整答案")
        self.assertEqual(result["role_sequence"], ["assistant", "", ""])
        self.assertEqual(result["null_delta_content_frames"], 2)
        self.assertTrue(result["metadata_sequence"][-1]["provider_unknown"]["kept"])
        self.assertEqual(result["raw_sha256"], hashlib.sha256(wire).hexdigest())
        for broken in (wire[:-1], wire.replace(b"data: [DONE]\n\n",b""), wire+b"data: {}\n\n", wire.replace(b'"content":null',b'"content":42',1)):
            with self.subTest(broken=hashlib.sha256(broken).hexdigest()), self.assertRaises(S.SourceError):
                S.parse_complete_sse(broken, limit=10000, max_output_units=512)
        with self.assertRaises(S.SourceError):
            S.parse_complete_sse(wire, limit=10000, max_output_units=64)

    def test_replay_projection_preserves_source_and_complete_usage(self):
        original = body()
        original["unknown_provider_field"] = {"retained":True}
        replay = body(created=1700000100)
        self.assertNotEqual(S.fingerprint(original),S.fingerprint(replay))
        self.assertEqual(S.replay_projection(original,max_output_units=512), S.replay_projection(replay,max_output_units=512))
        replay["usage"]["completion_tokens"] = 76
        replay["usage"]["total_tokens"] = 79
        self.assertNotEqual(S.replay_projection(original,max_output_units=512),S.replay_projection(replay,max_output_units=512))
        self.assertTrue(original["unknown_provider_field"]["retained"])

    def test_wire_gzip_and_encoding_failure_are_explicit(self):
        raw = gzip.compress(b'{"status":"ok"}',mtime=0)
        record=dict(schema="perf_day_native_capture_v1",headers=[["Content-Encoding","gzip"]],body_base64=base64.b64encode(raw).decode(),body_bytes=len(raw),body_sha256=hashlib.sha256(raw).hexdigest())
        decoded=S.decode_capture_body(record,limit=1000)
        self.assertEqual(decoded["value"],{"status":"ok"})
        self.assertNotEqual(decoded["raw_sha256"],decoded["decoded_sha256"])
        for encoding in ("br","unknown"):
            bad=copy.deepcopy(record);bad["headers"]=[["Content-Encoding",encoding]]
            with self.assertRaises(S.SourceError):S.decode_capture_body(bad,limit=1000)
        bad=copy.deepcopy(record);broken=raw[:-5];bad.update(body_base64=base64.b64encode(broken).decode(),body_bytes=len(broken),body_sha256=hashlib.sha256(broken).hexdigest())
        with self.assertRaises(S.SourceError):S.decode_capture_body(bad,limit=1000)
        with self.assertRaises(S.SourceError):S.json_value(b'{"id":1,"id":2}')


class NativeConsumerTests(unittest.TestCase):
    def scenario(self,status=200):
        records,ledger,p=Records(),consumer(),point()
        records.operation("PUT","/collections/owned/points?wait=true",{"points":[p]},{"status":"ok","result":{"status":"completed"}},status=status)
        returned=copy.deepcopy(p);returned["vector"][0]+=1e-7
        read=records.operation("POST","/collections/owned/points/query",{"with_payload":True,"with_vector":True},{"result":{"points":[returned]}})
        for record in records.rows:ledger.observe(record)
        lookup=observe_origin(ledger,p,records)
        return records,ledger,p,lookup,read

    def test_origin_before_client_terminal_ack_failure_actual_read_proves_visibility(self):
        records,ledger,p,lookup,read=self.scenario(status=500)
        ledger.close_capture(records.summary());ledger.close_origins()
        verdict=ledger.validate_selected(selected=selected(p,ledger.events[read]["event_unix_ns"]+1000),client_body=body(created=1700000200),request_identity=identity(5,"formal"),lookup_inputs=lookup)
        self.assertEqual(verdict["state"],"valid_native_source")
        operation=next(op for op in ledger.operations.values() if op["method"]=="PUT")
        self.assertFalse(operation["write_succeeded"])
        version=next(iter(ledger.versions.values()))
        self.assertEqual(len(version["readback_vectors"]),1)
        self.assertIsNone(verdict["eligibility_checked_at_unix_ns"])
        self.assertNotEqual(verdict["source_created"],verdict["replay_created"])

    def test_late_duplicate_enqueue_is_unproven_not_first_seen_winner(self):
        records,ledger,p,lookup,read=self.scenario()
        self.assertEqual(ledger.validate_selected(selected=selected(p,time.time_ns()),client_body=body(),request_identity=identity(5,"formal"),lookup_inputs=lookup)["state"],"pending")
        observe_origin(ledger,p,records,origin_id="late-duplicate",request_id=9)
        ledger.close_capture(records.summary());ledger.close_origins()
        verdict=ledger.validate_selected(selected=selected(p,ledger.events[read]["event_unix_ns"]+1000),client_body=body(),request_identity=identity(5,"formal"),lookup_inputs=lookup)
        self.assertEqual(verdict["state"],"source_unproven")
        self.assertEqual(len(verdict["candidate_origins"]),2)

    def test_future_read_cannot_prove_past_selection(self):
        records,ledger,p,lookup,read=self.scenario()
        ledger.close_capture(records.summary());ledger.close_origins()
        verdict=ledger.validate_selected(selected=selected(p,ledger.events[read]["event_unix_ns"]-1),client_body=body(),request_identity=identity(5,"formal"),lookup_inputs=lookup)
        self.assertEqual(verdict["state"],"source_unproven")

    def test_same_id_later_update_does_not_replace_actual_selected_old_version(self):
        records,ledger,p,lookup,read=self.scenario()
        snapshot=ledger.events[read]["event_unix_ns"]+1000
        newer=point(body("later origin"));newer["id"]=p["id"]
        previous=len(records.rows)
        records.operation("PUT","/collections/owned/points?wait=true",{"points":[newer]},{"status":"ok","result":{"status":"completed"}})
        for row in records.rows[previous:]:ledger.observe(row)
        observe_origin(ledger,newer,records,origin_id="new-origin",request_id=9)
        ledger.close_capture(records.summary());ledger.close_origins()
        verdict=ledger.validate_selected(selected=selected(p,snapshot),client_body=body(),request_identity=identity(5,"formal"),lookup_inputs=lookup)
        self.assertEqual(verdict["origin_id"],"origin1")
        self.assertEqual(len(ledger.versions),2)

    def test_seven_scopes_vector_and_closed_watermark_are_strict(self):
        records,ledger,p,lookup,read=self.scenario()
        with self.assertRaises(S.SourceError):ledger.close_capture(dict(records.summary(),written=1))
        ledger.close_capture(records.summary());ledger.close_origins()
        bad=selected(p,time.time_ns());bad["query_scopes"]["extra_scope"]="different"
        with self.assertRaises(S.SourceError):ledger.validate_selected(selected=bad,client_body=body(),request_identity=identity(5,"formal"),lookup_inputs=lookup)
        native=point();native["vector"][0]=True
        with self.assertRaises(S.SourceError):S.inspect_native_point(native,wall_ns=time.time_ns(),max_output_units=512)
        ledger2=consumer()
        with self.assertRaises(S.SourceError):ledger2.observe(dict(records.rows[0],sequence_id=2))


class StackTests(unittest.TestCase):
    def test_qdrant_spawn_register_and_arm_use_same_original_instance_under_lock(self):
        import perf_day_stack as K
        calls=[];lock=threading.RLock();proc=SimpleNamespace(pid=123)
        def registered(label,p):
            self.assertTrue(lock._is_owned());self.assertIs(p,proc);calls.append("register")
        def armed(label,p,target):
            self.assertTrue(lock._is_owned());self.assertIs(p,proc);calls.append("arm")
        diag=SimpleNamespace(lock=lock,out=Path("owned"),prepare_qdrant_startup=lambda:Path("exact-temp-segments"),register_process=registered,arm_qdrant_startup=armed,event=lambda *a,**kw:None)
        group=K.RegisteredGroup.__new__(K.RegisteredGroup);group.diag=diag;group.env={};group.commands={"qdrant":["qdrant"]}
        with mock.patch.object(K.H.ProcessGroup,"spawn",side_effect=lambda *a,**kw:(calls.append("spawn") or proc)):
            self.assertIs(group.spawn("qdrant",["qdrant"]),proc)
        self.assertEqual(calls,["spawn","register","arm"])

    def test_readiness_uses_global_remaining_and_abort(self):
        import perf_day_stack as K
        stack=K.NativeStack.__new__(K.NativeStack);stack.deadline=time.monotonic()+.2
        stack.diag=SimpleNamespace(check=lambda:None)
        observed=[]
        fake=SimpleNamespace(get=lambda url,timeout:(observed.append(timeout) or SimpleNamespace(status_code=200)))
        with mock.patch.object(K.H,"requests",fake):stack._wait_http("http://owned/readyz",timeout=300)
        self.assertEqual(len(observed),1);self.assertLessEqual(observed[0],.2)
        stack.diag.check=lambda:(_ for _ in ()).throw(RuntimeError("abort"))
        with self.assertRaisesRegex(RuntimeError,"abort"):stack._wait_http("http://owned/readyz",timeout=300)

    def test_one_stop_error_does_not_skip_other_original_services_or_close_live_gateway_proxy(self):
        import perf_day_stack as K
        class Proc:
            def __init__(self,pid):self.pid=pid;self.code=None
            def poll(self):return self.code
        gateway,qdrant=Proc(1),Proc(2);stopped=[]
        def stop(proc,label):
            stopped.append(label)
            if label=="gateway-business":raise RuntimeError("identity unconfirmed")
            proc.code=0
        stack=K.NativeStack.__new__(K.NativeStack);stack.stopped=None;stack.close_errors=[];stack.native_summary=None
        stack.gzip_closed_gateway_logs=False
        stack.gateway_shutdown_receipts={};stack.gateway_log_gzip=None;stack.shutdown_drain_seconds=0
        stack.group=SimpleNamespace(_procs=[("qdrant",qdrant),("gateway-business",gateway)],log_path=lambda label:Path(label+".log"))
        stack.native_proxy=SimpleNamespace(close=mock.Mock(),paths={"events":Path("capture")})
        stack.diag=SimpleNamespace(stop=stop,assert_cleanup_safe=lambda:(_ for _ in ()).throw(RuntimeError("alive")),cleanup_blocked="identity",process_instances={})
        stack.out=mock.Mock();stack.out.exists.return_value=False;stack.prepared=None;stack.runtime_paths=[]
        result=stack.stop()
        self.assertEqual(stopped,["gateway-business","qdrant"])
        stack.native_proxy.close.assert_not_called()
        self.assertTrue(result["cleanup_blocked"]);self.assertFalse(result["all_original_instances_exited"])


class FinalDeltaTests(unittest.TestCase):
    def test_source_readback_explicit_gzip_only_on_capture_preparation(self):
        import perf_day_stack as K
        stack=K.NativeStack.__new__(K.NativeStack)
        stack.diag=SimpleNamespace(check=lambda:None,http_counts={},event=lambda *a,**kw:None)
        stack.qdrant_url="http://127.0.0.1:40080";stack.native_proxy=SimpleNamespace(url="http://127.0.0.1:40086")
        stack.remaining=lambda:20
        session=mock.MagicMock();session.__enter__.return_value=session
        session.request.return_value=SimpleNamespace(status_code=200,raise_for_status=lambda:None,json=lambda:{"result":[]})
        with mock.patch.object(K.requests,"Session",return_value=session):
            stack._request("POST","/collections/owned/points",{"ids":["actual-id"]},via_capture=True)
            self.assertEqual(session.request.call_args.kwargs["headers"],{"Accept-Encoding":"gzip"})
            self.assertFalse(session.trust_env)
            stack._request("GET","/collections/owned")
            self.assertNotIn("headers",session.request.call_args.kwargs)

    def test_actual_tenant_uses_access_and_actual_key_not_tenant_set_or_null_equality(self):
        mapping={"key-a":"test-a","key-b":"test-b"}
        valid=S.actual_tenant_binding({"tenant":"test-b"},mapping,["client","-key","key-b"])
        self.assertEqual(valid["tenant"],"test-b");self.assertEqual(valid["state"],"actual_tenant_bound")
        for access,argv in ((None,["client","-key","key-b"]),({"tenant":"test-a"},["client","-key","key-b"]),({"tenant":"test-b"},[])):
            bad=S.actual_tenant_binding(access,mapping,argv)
            self.assertEqual(bad["state"],"source_unproven");self.assertIsNone(bad["tenant"])
        self.assertNotIn("key-b",S.canonical(valid).decode())

    def test_replay_created_actual_envelope_and_missing_fields(self):
        snapshot=1793432514250000000
        index=dict(http_started_at="2026-10-31T07:41:54.1000000Z",terminal_at="2026-10-31T07:41:54.9500000Z")
        headers={"Date":formatdate(snapshot//1000000000,usegmt=True)}
        result=S.validate_replay_created(replay_created=1793432514,snapshot_check_unix_ns=snapshot,response_headers=headers,client_index=index)
        self.assertEqual(result["state"],"valid_replay_created")
        with self.assertRaises(S.SourceError):S.validate_replay_created(replay_created=1793432513,snapshot_check_unix_ns=snapshot,response_headers=headers,client_index=index)
        for missing in ({},None):
            result=S.validate_replay_created(replay_created=1793432514,snapshot_check_unix_ns=snapshot,response_headers={} if missing=={} else headers,client_index=index if missing=={} else None)
            self.assertEqual(result["state"],"source_unproven")

    def test_zero_event_cache_off_capture_has_real_clock_and_no_source(self):
        ledger=consumer()
        ledger.close_capture(dict(clock_id="actual-empty-g-clock",capture_valid=True,closed=True,events=0,written=0,events_dropped=0,first_failure=None))
        ledger.close_origins()
        self.assertEqual(ledger.clock_id,"actual-empty-g-clock")
        self.assertFalse(ledger.versions);self.assertFalse(ledger.origins)

    def test_source_phase_only_one_retrieve_with_actual_observed_ids(self):
        import io
        import perf_day_stack as K
        ledger=consumer();points=[];clients=[]
        for ordinal in range(4):
            actual=point(body("source"+str(ordinal)));actual["id"]=f"4e7bca7b-3439-4356-8af6-737894d3559{ordinal}"
            observed=S.inspect_native_point(actual,wall_ns=time.time_ns(),max_output_units=512)
            key=S.fingerprint(actual);ledger.versions[key]=dict(point=actual,observed=observed)
            ledger.operations[str(ordinal)]=dict(write_succeeded=True,visible_via_ack=True,version_ids=[key])
            points.append(actual);clients.append(dict(http_status=200,body=observed["body"],body_sha256=observed["body_sha256"],run_id="actual-client",trace_index=ordinal,raw_entity_sha256="actual-raw"))
        stack=K.NativeStack.__new__(K.NativeStack);stack.business={"cache":{"enabled":True,"l3":{"enabled":True}}}
        stack.plan={"collection":"owned"};stack.deadline=time.monotonic()+60;stack.consumer_lock=threading.RLock();stack.native_consumer=ledger
        stack.resource_floor=lambda stage:None;stack.remaining=lambda:60;stack.poll_native=lambda:0
        stack.out=mock.MagicMock();destination=io.BytesIO();stack.out.__truediv__.return_value.open.return_value=destination
        calls=[]
        stack._request=lambda method,path,value,**kw:(calls.append((method,path,value,kw)) or {"result":points})
        with mock.patch("gzip.open",return_value=io.BytesIO(b"{}\n"*4)),mock.patch.object(K,"parse_loadgen_record",side_effect=clients):
            result=stack.verify_source_phase(Path("owned-source"),[{"max_tokens":512}]*4)
        self.assertEqual(result["extra_http_calls"],1);self.assertEqual(len(calls),1)
        self.assertEqual(calls[0][0],"POST");self.assertEqual(calls[0][1],"/collections/owned/points")
        self.assertEqual(set(calls[0][2]["ids"]),{p["id"] for p in points});self.assertTrue(calls[0][3]["via_capture"])


class NativeProxyHTTPTests(unittest.TestCase):
    """Explicit window only: exactly three synthetic backend requests."""
    def test_three_request_gzip_keepalive_capture_and_exit(self):
        root=Path(os.environ["PERF_DAY_BUDGET_ROOT"])
        actual_temp=Path(tempfile.mkdtemp(prefix="native-http-",dir=os.environ["PERF_DAY_TEST_ROOT"]))
        folder=Path(os.environ["PERF_DAY_CAPTURE_ARTIFACT_DIR"]);folder.mkdir()
        # Wrapper retains this tree until all services/monitor exit, then audits cleanup.
        p=point();received=[];response_wires=[];workers=[]
        class Handler(BaseHTTPRequestHandler):
            protocol_version="HTTP/1.1"
            def setup(self):
                super().setup();workers.append(threading.current_thread())
            def log_message(self,*_):pass
            def handle_one(self):
                raw=self.rfile.read(int(self.headers.get("Content-Length",0)))
                received.append(dict(method=self.command,path=self.path,body=raw,peer_port=self.client_address[1],api_key=self.headers.get("api-key")))
                if self.command=="POST":value={"result":{"points":[p]}}
                elif self.command=="GET":value={"result":{"payload_schema":{key:{"data_type":"keyword"} for key in S.NATIVE_SCOPES}}}
                else:value={"status":"ok","result":{"status":"completed"}}
                encoded=gzip.compress(S.canonical(value),mtime=0);response_wires.append(encoded)
                self.send_response(200);self.send_header("Content-Encoding","gzip");self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(encoded)));self.end_headers();self.wfile.write(encoded);self.wfile.flush()
            do_PUT=handle_one;do_POST=handle_one;do_GET=handle_one
        server=ThreadingHTTPServer(("127.0.0.1",0),Handler);server.daemon_threads=True
        thread=threading.Thread(target=lambda:server.serve_forever(poll_interval=.01),daemon=True);thread.start()
        proxy=S.NativeCaptureProxy(root=root,directory=folder,upstream_url=f"http://127.0.0.1:{server.server_address[1]}",collection="owned",
            limits=S.CaptureLimits(128,2097152,8388608,64,4194304,4,2)).start()
        connection=HTTPConnection("127.0.0.1",int(proxy.url.rsplit(":",1)[1]),timeout=3)
        try:
            for method,path,value in (("PUT","/collections/owned/points?wait=true",{"points":[p]}),
                    ("POST","/collections/owned/points/query",{"with_payload":True,"with_vector":True}),
                    ("GET","/collections/owned",None)):
                raw=b"" if value is None else S.canonical(value)
                connection.request(method,path,body=raw,headers={"Content-Type":"application/json","api-key":"test-only-key"})
                response=connection.getresponse();self.assertEqual(response.status,200)
                self.assertEqual(response.getheader("Content-Encoding"),"gzip")
                self.assertEqual(response.read(),response_wires[-1])
            connection.close()
            summary=proxy.close()
            self.assertTrue(summary["capture_valid"],summary)
            rows=proxy.poll(128)
            self.assertEqual(len(rows),9)
            self.assertEqual(len(received),3)
            self.assertEqual(len({row["peer_port"] for row in received}),1)
            self.assertEqual(received[0]["body"],S.canonical({"points":[p]}))
            self.assertTrue(all(row["api_key"]=="test-only-key" for row in received))
            self.assertTrue(all("test-only-key" not in S.canonical(row).decode() for row in rows))
            ledger=consumer()
            for row in rows:ledger.observe(row)
            ledger.close_capture(summary)
            self.assertEqual(len(ledger.versions),1)
            self.assertEqual(len(ledger.reads),1)
            self.assertEqual(summary["upstream_retry_count"],0)
            with gzip.open(proxy.paths["events"],"rb") as source:
                self.assertEqual([S.json_value(line) for line in source],rows)
            with socket.socket() as check:
                if hasattr(socket,"SO_EXCLUSIVEADDRUSE"):check.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
                check.bind(("127.0.0.1",int(proxy.url.rsplit(":",1)[1])))
        finally:
            connection.close()
            if not proxy.closed:proxy.close()
            server.shutdown();server.server_close();thread.join(3)
            self.assertFalse(thread.is_alive())
            for worker in workers:worker.join(3)
            self.assertTrue(all(not worker.is_alive() for worker in workers))
            (folder/"http-fixture-receipt.json").write_bytes(S.canonical(dict(backend_requests=len(received),
                backend_methods=[row["method"] for row in received],backend_thread_exited=not thread.is_alive(),
                backend_handler_threads_exited=all(not worker.is_alive() for worker in workers),
                proxy_closed=proxy.closed,proxy_first_failure=proxy.first_failure,actual_mkdtemp=str(actual_temp),
                tempfile_gettempdir=tempfile.gettempdir(),real_gateway_chat_count=0,real_native_fixture_count=0)))


class NativeConnectionPolicyTests(unittest.TestCase):
    """Pure handler/HTTPConnection doubles; no sockets, threads or files."""
    def proxy(self, keepalive=None):
        values = {} if keepalive is None else {"upstream_keepalive": keepalive}
        limits = S.CaptureLimits(128, 2097152, 8388608, 64, 4194304, 4, 2, **values)
        folder = mock.MagicMock()
        folder.__truediv__.side_effect = lambda _: SimpleNamespace(exists=lambda: False)
        with mock.patch.object(S, "_checked_directory", return_value=(Path("owned"), folder)):
            return S.NativeCaptureProxy(root="owned", directory="owned/capture",
                upstream_url="http://127.0.0.1:1", collection="owned", limits=limits)

    def handler(self):
        raw = S.canonical({"query": [0.0] * 512, "limit": 20})
        headers = Message()
        for key, value in (("Content-Length", str(len(raw))), ("Content-Type", "application/json"),
                           ("Connection", "keep-alive")):
            headers[key] = value
        return SimpleNamespace(command="POST", path="/collections/owned/points/query", headers=headers,
            connection=mock.Mock(), rfile=io.BytesIO(raw), wfile=io.BytesIO(), close_connection=False,
            send_response_only=mock.Mock(), send_header=mock.Mock(), end_headers=mock.Mock(), send_error=mock.Mock())

    def factory(self, created, fail=False):
        class Response:
            status, reason, will_close = 200, "OK", False
            def __init__(self): self.length = len(S.canonical({"result": {"points": []}}))
            def getheaders(self): return [("Content-Type", "application/json")]
            def read(self, _): self.length = 0; return S.canonical({"result": {"points": []}})
        class Connection:
            def __init__(self, *_, **__): self.calls = []; self.closed = 0; created.append(self)
            def request(self, method, path, *, body, headers):
                self.calls.append((method, path, body, dict(headers)))
                if fail: raise ConnectionAbortedError(10053, "synthetic write failure")
            def getresponse(self): return Response()
            def close(self): self.closed += 1
        return Connection

    def test_fresh_each_rpc_closes_and_retains_original_headers(self):
        proxy, created = self.proxy(False), []
        with mock.patch.object(S, "HTTPConnection", self.factory(created)):
            for _ in range(2):
                handler = self.handler(); proxy._handle(handler)
                self.assertFalse(handler.close_connection)
                self.assertEqual(handler.headers["Connection"], "keep-alive")
        rows = proxy.poll(128); closed = [r for r in rows if r["kind"] == "native_transport_closed"]
        self.assertIsNone(proxy.first_failure); self.assertEqual(len(created), 2)
        self.assertEqual([c.closed for c in created], [1, 1]); self.assertTrue(proxy.upstream_pool.empty())
        self.assertEqual((proxy.upstream_new, proxy.upstream_reuse, proxy.upstream_closed, proxy.upstream_attempts), (2, 0, 2, 2))
        self.assertEqual(len({r["upstream_attempt"]["connection_id"] for r in closed}), 2)
        for row in closed:
            self.assertEqual(row["upstream_attempt"]["attempt"], 1)
            self.assertFalse(row["upstream_attempt"]["from_pool"]); self.assertIsNone(row["upstream_attempt"]["idle_ns"])
            self.assertEqual(row["upstream_attempt"]["forwarded_connection_policy"], "close")
        self.assertTrue(all(c.calls[0][3]["Connection"] == "close" for c in created))
        original = next(r for r in rows if r["kind"] == "native_request")
        self.assertIn(["Connection", "keep-alive"], original["headers"])

    def test_fresh_write_error_seals_without_response_or_retry(self):
        proxy, created = self.proxy(False), []
        with mock.patch.object(S, "HTTPConnection", self.factory(created, fail=True)):
            proxy._handle(self.handler()); first = dict(proxy.first_failure)
            refused = self.handler(); proxy._handle(refused)
        rows = proxy.poll(128); failed = [r for r in rows if r["kind"] == "native_transport_closed"]
        self.assertEqual(len(created), 1); self.assertEqual(len(created[0].calls), 1)
        self.assertEqual(created[0].closed, 1); self.assertEqual(proxy.upstream_attempts, 1)
        self.assertTrue(proxy.sealed); self.assertTrue(proxy.failure_event.is_set())
        self.assertEqual(proxy.first_failure, first); self.assertEqual(first["phase"], "upstream_connect_write")
        self.assertEqual(len(failed), 1); self.assertIsNone(failed[0]["response_event_id"])
        self.assertEqual(failed[0]["upstream_attempt"]["attempt"], 1)
        self.assertFalse(any(r["kind"] == "native_response" for r in rows))
        refused.send_error.assert_called_once_with(503, "native capture sealed")

    def test_default_keeps_pool_and_records_idle_reuse(self):
        proxy, created = self.proxy(), []
        with mock.patch.object(S, "HTTPConnection", self.factory(created)):
            proxy._handle(self.handler()); proxy._handle(self.handler())
        closed = [r for r in proxy.poll(128) if r["kind"] == "native_transport_closed"]
        self.assertTrue(proxy.limits.upstream_keepalive); self.assertEqual(len(created), 1)
        self.assertEqual(len(created[0].calls), 2); self.assertEqual(created[0].closed, 0)
        self.assertEqual((proxy.upstream_new, proxy.upstream_reuse, proxy.upstream_attempts), (1, 1, 2))
        self.assertEqual(closed[0]["upstream_attempt"]["connection_id"], closed[1]["upstream_attempt"]["connection_id"])
        self.assertFalse(closed[0]["upstream_attempt"]["from_pool"]); self.assertTrue(closed[1]["upstream_attempt"]["from_pool"])
        self.assertIsNone(closed[0]["upstream_attempt"]["idle_ns"]); self.assertGreaterEqual(closed[1]["upstream_attempt"]["idle_ns"], 0)
        self.assertTrue(all("Connection" not in call[3] for call in created[0].calls))
        proxy._close_upstream(proxy.upstream_pool.get_nowait()["connection"])
        self.assertEqual(proxy.upstream_closed, 1)

    def test_policy_rejects_non_bool(self):
        for value in (0, 1, "false", None, [], {}):
            with self.subTest(value=value), self.assertRaises(S.SourceError):
                S.CaptureLimits(128, 2097152, 8388608, 64, 4194304, 4, 2, upstream_keepalive=value)


class NativeConnectionPolicyHTTPTests(unittest.TestCase):
    """Explicit window only: exactly four synthetic backend POSTs, zero business."""
    def test_fresh_and_default_keepalive_four_requests(self):
        root = Path(os.environ["PERF_DAY_BUDGET_ROOT"])
        artifact = Path(os.environ["PERF_DAY_CAPTURE_ARTIFACT_DIR"])
        artifact.mkdir()
        for keepalive in (False, True):
            with self.subTest(upstream_keepalive=keepalive):
                getattr(self, "resource_check", lambda: None)()
                actual_temp = Path(tempfile.mkdtemp(prefix="native-policy-", dir=os.environ["PERF_DAY_TEST_ROOT"]))
                folder = artifact / ("pooled" if keepalive else "fresh"); folder.mkdir()
                received, workers, downstream_ports = [], [], []
                wire = gzip.compress(S.canonical({"result": {"points": []}}), mtime=0)
                class Handler(BaseHTTPRequestHandler):
                    protocol_version = "HTTP/1.1"
                    def setup(self): super().setup(); workers.append(threading.current_thread())
                    def log_message(self, *_): pass
                    def do_POST(self):
                        raw = self.rfile.read(int(self.headers["Content-Length"]))
                        received.append({"body_sha256": hashlib.sha256(raw).hexdigest(), "peer_port": self.client_address[1],
                                         "connection_header": self.headers.get("Connection")})
                        self.send_response(200); self.send_header("Content-Encoding", "gzip")
                        self.send_header("Content-Length", str(len(wire))); self.end_headers()
                        self.wfile.write(wire); self.wfile.flush()
                server = ThreadingHTTPServer(("127.0.0.1", 0), Handler); server.daemon_threads = True
                thread = threading.Thread(target=lambda: server.serve_forever(poll_interval=.01), daemon=True); thread.start()
                backend_port = server.server_address[1]
                proxy = connection = proxy_port = summary = None
                try:
                    proxy = S.NativeCaptureProxy(root=root, directory=folder, upstream_url=f"http://127.0.0.1:{backend_port}",
                        collection="owned", limits=S.CaptureLimits(128, 2097152, 8388608, 64, 4194304, 4, 2, upstream_keepalive=keepalive)).start()
                    proxy_port = int(proxy.url.rsplit(":", 1)[1])
                    connection = HTTPConnection("127.0.0.1", proxy_port, timeout=3)
                    raw = S.canonical({"query": [0.0] * 512, "limit": 20})
                    for _ in range(2):
                        getattr(self, "resource_check", lambda: None)()
                        connection.request("POST", "/collections/owned/points/query", body=raw, headers={"Content-Type": "application/json"})
                        downstream_ports.append(connection.sock.getsockname()[1])
                        response = connection.getresponse(); self.assertEqual(response.status, 200)
                        self.assertEqual(response.read(), wire)
                    connection.close(); summary = proxy.close(); rows = proxy.poll(128)
                    self.assertTrue(summary["capture_valid"], summary); self.assertEqual(summary["upstream_rpc_attempts"], 2)
                    self.assertEqual(summary["upstream_retry_count"], 0); self.assertEqual(len(received), 2)
                    self.assertEqual(len(set(downstream_ports)), 1)
                    self.assertEqual(summary["upstream_connections_new"], 1 if keepalive else 2)
                    self.assertEqual(summary["upstream_connections_reused"], 1 if keepalive else 0)
                    self.assertEqual(summary["upstream_connections_closed"], summary["upstream_connections_new"])
                    self.assertEqual(len({row["peer_port"] for row in received}), 1 if keepalive else 2)
                    self.assertTrue(all(row["body_sha256"] == hashlib.sha256(raw).hexdigest() for row in received))
                    self.assertTrue(all(row["connection_header"] == (None if keepalive else "close") for row in received))
                    closed = [row for row in rows if row["kind"] == "native_transport_closed"]
                    self.assertEqual(len(closed), 2); self.assertTrue(all(row["error"] is None for row in closed))
                    with gzip.open(proxy.paths["events"], "rb") as stream:
                        self.assertEqual([S.json_value(line) for line in stream], rows)
                finally:
                    if connection is not None: connection.close()
                    if proxy is not None and not proxy.closed: summary = proxy.close()
                    server.shutdown(); server.server_close(); thread.join(3)
                    for worker in workers: worker.join(3)
                    port_checks = []
                    for port in (proxy_port, backend_port):
                        if port is None: continue
                        check_row = dict(port=port, exclusive_bind=False, bind_error=None)
                        with socket.socket() as check:
                            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"): check.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                            try: check.bind(("127.0.0.1", port)); check_row["exclusive_bind"] = True
                            except OSError as exc: check_row["bind_error"] = dict(type=type(exc).__name__, detail=str(exc))
                        with socket.socket() as check:
                            check.settimeout(.3); check_row["connect_ex_after_close"] = check.connect_ex(("127.0.0.1", port))
                        port_checks.append(check_row)
                    receipt = dict(backend_requests=len(received), received=received, downstream_ports=downstream_ports,
                        backend_port=backend_port, proxy_port=proxy_port, port_checks=port_checks,
                        backend_original_socket_closed=server.socket.fileno() == -1,
                        backend_thread_exited=not thread.is_alive(), handler_threads_exited=all(not w.is_alive() for w in workers),
                        proxy_closed=proxy is not None and proxy.closed,
                        proxy_first_failure=None if proxy is None else proxy.first_failure, actual_mkdtemp=str(actual_temp),
                        tempfile_gettempdir=tempfile.gettempdir(), upstream_keepalive=keepalive, summary=summary,
                        real_gateway_chat_count=0, real_native_fixture_count=0)
                    (folder/"policy-http-fixture-receipt.json").write_bytes(S.canonical(receipt))
                    self.assertFalse(thread.is_alive()); self.assertTrue(receipt["handler_threads_exited"])
                    self.assertTrue(receipt["backend_original_socket_closed"])
                    self.assertTrue(all(row["connect_ex_after_close"] != 0 for row in port_checks))


if __name__=="__main__":unittest.main()
