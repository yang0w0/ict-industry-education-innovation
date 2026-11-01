"""Synthetic loopback transport fixtures; no Gateway/model or business traffic."""
import base64
import copy
import hashlib
import gzip
import http.server
import json
import os
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import requests
import semantic_perf as P
import storage_diagnostic as D


class NativeIndexProxyTest(unittest.TestCase):
    def fixture(self,root,*,limit=8388608,encoding=None,corrupt=False):
        out=root/"out";out.mkdir();(out/"inventory").mkdir()
        d=D.Diagnostic(P,root,out,{"run_id":"unit","group":"synthetic-proxy"});d.collection="unit"
        seen=[];schema={}
        class Backend(http.server.BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_GET(self):
                raw=json.dumps(dict(status="ok",result=dict(points_count=0,payload_schema=schema))).encode()
                self.send_response(200);self.send_header("Content-Length",str(len(raw)));self.end_headers();self.wfile.write(raw)
            def do_PUT(self):
                body=self.rfile.read(int(self.headers.get("Content-Length",0)));seen.append((self.path,body,self.headers.get("Authorization")))
                request=json.loads(body)
                if self.path.startswith("/collections/unit/index"):
                    schema[request["field_name"]]={"data_type":request["field_schema"],"points":0}
                raw=b'{"status":"ok","result":{"status":"completed"}}'
                if corrupt:raw=b"not valid gzip or JSON"
                elif encoding=="gzip":raw=gzip.compress(raw,mtime=0)
                seen[-1]=(*seen[-1],raw)
                self.send_response(200);self.send_header("Content-Length",str(len(raw)))
                if encoding:self.send_header("Content-Encoding",encoding)
                self.end_headers();self.wfile.write(raw)
        server=http.server.ThreadingHTTPServer(("127.0.0.1",0),Backend)
        thread=threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.02},daemon=True);thread.start()
        self.addCleanup(thread.join,2);self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        d.url=f"http://127.0.0.1:{server.server_port}"
        proxy=D.NativeIndexProxy(d,d.url,"unit",timeout=1,max_body_bytes=limit)
        binary=root/"synthetic-binary";binary.write_bytes(b"not a gateway binary, transport unit fixture")
        config=root/"synthetic-config";config.write_text("fixture",encoding="utf-8")
        state={"code":None};proc=SimpleNamespace(pid=os.getpid(),poll=lambda:state["code"])
        proxy.start()
        with patch.object(D,"popen_creation_time",return_value=(111,None)),patch.object(D,"resource_observation",return_value={"processes":[{"creation_filetime":111}]}):
            d.register_process("synthetic-gateway",proc);proxy.bind_gateway(proc,binary,config)
        def close():
            state["code"]=0
            if proxy.closed is None:
                try:proxy.close()
                except RuntimeError:pass
        self.addCleanup(close)
        return d,proxy,seen,state

    def test_real_gzip_response_preserves_encoded_body_and_validates_decoded_receipts(self):
        with tempfile.TemporaryDirectory()as tmp:
            d,proxy,seen,state=self.fixture(Path(tmp),encoding="gzip")
            for field in D.NATIVE_KEYWORDS:
                response=requests.put(proxy.url+"/collections/unit/index?wait=true",json={"field_name":field,"field_schema":"keyword"},stream=True,timeout=2)
                self.assertEqual(response.headers["Content-Encoding"],"gzip")
                self.assertEqual(response.raw.read(decode_content=False),seen[-1][3]);response.close()
            self.assertEqual(set(proxy.wait_for_indexes(timeout=2)["fields"]),set(D.NATIVE_KEYWORDS))
            row=proxy.records[0];raw=base64.b64decode(row["response_body_base64"]);decoded=base64.b64decode(row["response_decoded_body_base64"])
            self.assertEqual(raw,seen[0][3]);self.assertEqual(decoded,gzip.decompress(raw));self.assertEqual(row["response_content_encoding"],"gzip")
            self.assertNotEqual(row["response_sha256"],row["response_decoded_sha256"])
            state["code"]=0;report=proxy.close();self.assertIsNone(report["receipt_validation_error"])

    def test_bad_gzip_unknown_encoding_and_json_error_still_persist_failed_close_manifest(self):
        for encoding,corrupt in(("gzip",True),("br",False),(None,True)):
            with self.subTest(encoding=encoding),tempfile.TemporaryDirectory()as tmp:
                d,proxy,seen,state=self.fixture(Path(tmp),encoding=encoding,corrupt=corrupt)
                response=requests.put(proxy.url+"/collections/unit/index?wait=true",json={"field_name":"entry_kind","field_schema":"keyword"},stream=True,timeout=2)
                self.assertEqual(response.status_code,200);self.assertEqual(response.raw.read(decode_content=False),seen[-1][3]);response.close()
                with self.assertRaises(Exception):proxy.wait_for_indexes(timeout=.1)
                first=copy.deepcopy(d.first_failure);state["code"]=0
                with self.assertRaises(RuntimeError):proxy.close()
                manifest=json.loads(proxy.manifest.read_text(encoding="utf-8"))
                self.assertFalse(manifest["server_thread_alive"]);self.assertFalse(manifest["port_accepting"]);self.assertEqual(manifest["active_handlers"],0)
                self.assertIsNotNone(manifest["receipt_validation_error"]);self.assertIsNotNone(manifest["failure"]);self.assertIsNone(manifest["successful_fields"])
                self.assertEqual(d.first_failure,first);self.assertEqual(manifest["journal_sha256"],D.sha(proxy.journal))
                with self.assertRaises(RuntimeError):proxy.close()

    def test_real_http_preserves_bytes_and_records_only_native_index_transport(self):
        with tempfile.TemporaryDirectory()as tmp:
            d,proxy,seen,state=self.fixture(Path(tmp))
            raw=b'{"points": []}'
            requests.put(proxy.url+"/collections/unit/points?wait=true",data=raw,headers={"Authorization":"fixture-secret"},timeout=2).raise_for_status()
            for field in D.NATIVE_KEYWORDS:
                body=json.dumps({"field_name":field,"field_schema":"keyword"},separators=(",",":")).encode()
                requests.put(proxy.url+"/collections/unit/index?wait=true",data=body,headers={"Authorization":"fixture-secret"},timeout=2).raise_for_status()
            ready=proxy.wait_for_indexes(timeout=2);self.assertEqual(set(ready["fields"]),set(D.NATIVE_KEYWORDS))
            self.assertEqual(seen[0][1],raw);self.assertEqual(len(seen),9);self.assertTrue(all(row[2]=="fixture-secret"for row in seen))
            state["code"]=0;report=proxy.close()
            self.assertEqual(report["receipt_count"],8);self.assertFalse(report["server_thread_alive"]);self.assertFalse(report["port_accepting"])
            text=proxy.journal.read_text(encoding="utf-8");self.assertNotIn("fixture-secret",text)
            records=[json.loads(line)for line in text.splitlines()]
            self.assertEqual(base64.b64decode(records[0]["request_body_base64"]),seen[1][1]);self.assertEqual(records[0]["gateway"]["pid"],os.getpid())
            self.assertEqual(D.sha(proxy.manifest),report["proxy_manifest_sha256"])

    def test_unregistered_route_body_limit_and_journal_failure_propagate_first_cause(self):
        for kind in("foreign_collection","body_limit","journal_failure"):
            with self.subTest(kind=kind),tempfile.TemporaryDirectory()as tmp:
                d,proxy,seen,state=self.fixture(Path(tmp),limit=4 if kind=="body_limit"else 8388608)
                route="/collections/foreign/index?wait=true"if kind=="foreign_collection"else"/collections/unit/index?wait=true"
                original=Path.open
                def opened(path,*args,**kwargs):
                    if kind=="journal_failure"and path==proxy.journal:raise OSError("synthetic journal fault")
                    return original(path,*args,**kwargs)
                with patch.object(Path,"open",opened):
                    response=requests.put(proxy.url+route,json={"field_name":"entry_kind","field_schema":"keyword"},timeout=2)
                self.assertEqual(response.status_code,502);self.assertIsNotNone(d.first_failure)
                first=copy.deepcopy(d.first_failure);d.fail("later");self.assertEqual(d.first_failure,first)
                state["code"]=0
                with self.assertRaises(RuntimeError):proxy.close()
                if kind!="journal_failure":self.assertEqual(seen,[])

    def test_raw_body_tampering_and_missing_receipts_cannot_pass(self):
        with tempfile.TemporaryDirectory()as tmp:
            d,proxy,seen,state=self.fixture(Path(tmp))
            with self.assertRaises(TimeoutError):proxy.wait_for_indexes(timeout=.05)
            requests.put(proxy.url+"/collections/unit/index?wait=true",json={"field_name":"entry_kind","field_schema":"keyword"},timeout=2).raise_for_status()
            bad=copy.deepcopy(proxy.records);bad[0]["request_sha256"]="0"*64
            with self.assertRaisesRegex(RuntimeError,"SHA mismatch"):proxy.successful_fields(bad)
            state["code"]=0;proxy.close()

    def test_rejects_foreign_upstream_ambiguous_identity_and_manual_native_plans(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);out=root/"out";out.mkdir();d=D.Diagnostic(P,root,out,{"run_id":"unit","group":"unit"})
            for url in("http://localhost:1234","http://127.0.0.2:1234","https://127.0.0.1:1234","http://user@127.0.0.1:1234","http://127.0.0.1:1234/x"):
                with self.subTest(url=url),self.assertRaises(ValueError):D.NativeIndexProxy(d,url,"unit")
            for collection in("../unit","unit/other","C:","/","", "unit?x"):
                with self.subTest(collection=collection),self.assertRaises(ValueError):D.NativeIndexProxy(d,"http://127.0.0.1:1234",collection)
            for extra in(dict(payload_indexes={"entry_kind":"keyword"}),dict(index_probe={"indexing_threshold":1}),dict(source_mode="legacy")):
                with self.subTest(extra=extra),self.assertRaises(ValueError):D.Diagnostic(P,root,out,{"run_id":"unit","group":"unit","source_mode":"native_full_payload","native_index_bootstrap":{"adapter_path":"unused"},**extra})


if __name__=="__main__":unittest.main()
