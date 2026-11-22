"""Bounded Qdrant storage stages used only by semantic_perf's diagnostic mode.

Reuses its inventory/point reader and the existing process group. It never runs
business load or changes the independent historical 512 MiB/performance gates.
"""
from __future__ import annotations

import copy
import base64
import hashlib
import gzip
import http.client
import http.server
import importlib.util
import io
import json
import math
import os
import pathlib
import re
import shutil
import signal
import socket
import subprocess
import threading
import time
import uuid
import urllib.parse

import requests
import yaml

from client_control import BudgetAbort

HARD_LIMIT = 1073741824
EARLY_STOP = 805306368
MARKER = ".storage-diagnostic-owner.json"
DATA_DIRS = ("qdrant-storage", "qdrant-temp", "qdrant-snapshots")
VECTOR_TOLERANCE = 2e-6
NATIVE_KEYWORDS = ("entry_kind", "tenant_scope", "model_scope", "revision_scope", "knowledge_scope",
                   "constraint_scope", "extra_scope", "prompt_scope")
# M16 v2 retry policy.  The wait budget keeps the historical 1.75 s numeric
# envelope but counts only the explicit .25 s inter-attempt waits.  Rescan I/O
# is excluded from that wait budget and is instead bounded by an explicit
# wall cover on the rescans and waits after the first incomplete scan.
RETRY_WAIT_LIMIT_SECONDS = 1.75
RETRY_WAIT_STEP_SECONDS = .25
RETRY_WALL_LIMIT_SECONDS = 10.0
RETRY_SCAN_LIMIT = 8
RETRY_POLICY_VERSION = "m16_v2_wait_budget_plus_bounded_rescan_wall"
RETRY_WALL_SCOPE = "rescan_io_and_inter_attempt_waits_after_the_first_incomplete_scan"
TOOL_VERSION = "m16-storage-diagnostic-v2"
TOOL_PATH = pathlib.Path(__file__).resolve()
TOOL_SHA256 = hashlib.sha256(TOOL_PATH.read_bytes()).hexdigest()


class NativeIndexProxy:
    """Bounded loopback transport observer. Only the caller's Gateway sends PUTs."""
    def __init__(self, diag, upstream_url, collection, listen_port=0, tag="native-index", timeout=10, max_body_bytes=8388608):
        target=urllib.parse.urlsplit(upstream_url)
        if target.scheme!="http" or target.hostname!="127.0.0.1" or not target.port or target.path not in("","/") or target.query or target.fragment or target.username:
            raise ValueError("proxy upstream must be a fixed 127.0.0.1 HTTP endpoint")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",collection)or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",tag):
            raise ValueError("plain registered collection and evidence tag required")
        if type(listen_port)is not int or not 0<=listen_port<=65535 or not 0<float(timeout)<=30 or not 0<int(max_body_bytes)<=8388608:
            raise ValueError("invalid proxy port/body/timeout bounds")
        self.diag,self.upstream,self.collection=diag,target,collection
        self.listen_port,self.tag,self.timeout,self.max_body_bytes=listen_port,tag,float(timeout),int(max_body_bytes)
        self.journal=owned_target(diag.root,diag.out/(tag+".jsonl"))
        self.manifest=owned_target(diag.root,diag.out/(tag+"-manifest.json"))
        if self.journal.exists()or self.manifest.exists():raise RuntimeError("proxy evidence already exists")
        self.lock=threading.RLock();self.bound=threading.Event();self.records=[];self.active=0;self.failure=None
        self.server=None;self.thread=None;self.gateway=None;self.binding=None;self.closed=None;self.schema=None

    def _fail(self, exc):
        with self.lock:
            if self.failure is None:self.failure=repr(exc)
        self.diag.fail("native_proxy_failed",repr(exc))

    def start(self):
        if self.server is not None:raise RuntimeError("native proxy already started")
        proxy=self
        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version="HTTP/1.1"
            def log_message(self,*args):pass
            def do_GET(self):proxy._forward(self)
            do_POST=do_PUT=do_DELETE=do_PATCH=do_GET
        class Server(http.server.ThreadingHTTPServer):
            daemon_threads=True
            block_on_close=False
            def get_request(self):
                conn,peer=super().get_request();conn.settimeout(proxy.timeout);return conn,peer
            def handle_error(self,*args):proxy._fail(RuntimeError("proxy handler thread failed"))
        self.server=Server(("127.0.0.1",self.listen_port),Handler)
        self.url=f"http://127.0.0.1:{self.server.server_port}"
        def serve():
            try:self.server.serve_forever(poll_interval=.05)
            except BaseException as exc:self._fail(exc)
        self.thread=threading.Thread(target=serve,name=self.tag,daemon=True);self.thread.start()
        self.diag.event("NATIVE_PROXY_STARTED",url=self.url,upstream=self.upstream.geturl(),collection=self.collection)
        return self.url

    def bind_gateway(self, proc, binary_path, config_path):
        if self.binding is not None:raise RuntimeError("native proxy gateway already bound")
        if proc.poll()is not None:raise RuntimeError("cannot bind an exited gateway instance")
        binary_path,config_path=pathlib.Path(binary_path),pathlib.Path(config_path)
        owned_target(self.diag.root,binary_path);owned_target(self.diag.root,config_path)
        row=resource_observation([("gateway",proc.pid,True)])["processes"][0]
        registered=self.diag.process_instances.get(id(proc));original,error=popen_creation_time(proc)
        expected=None if registered is None else registered["creation_filetime"]
        if expected is None or original!=expected or row["creation_filetime"]!=expected:
            detail=dict(pid=proc.pid,registered_creation_filetime=expected,original_handle_creation_filetime=original,current_pid_creation_filetime=row["creation_filetime"],identity_error=error)
            self.diag.refuse_process_cleanup(proc,"process_instance_identity_unconfirmed",detail)
            raise RuntimeError("native gateway original handle identity cannot be confirmed")
        self.gateway=proc
        self.binding=dict(pid=proc.pid,creation_filetime=row["creation_filetime"],binary_path=str(binary_path),
                          binary_sha256=sha(binary_path),config_path=str(config_path),config_sha256=sha(config_path),
                          bound_unix_ns=time.time_ns(),attribution="controlled sole consumer configured with this private loopback endpoint; peer recorded, not a kernel TCP-owner claim")
        self.diag.event("NATIVE_PROXY_GATEWAY_BOUND",**self.binding);self.bound.set()

    @staticmethod
    def _headers(headers):
        allowed={"content-type","content-length","content-encoding","user-agent","date"}
        return {key:value for key,value in headers.items()if key.lower()in allowed}

    @staticmethod
    def decoded_body(raw,headers,limit=8388608):
        encoding=next((value for key,value in headers.items()if key.lower()=="content-encoding"),"identity").strip().lower()or"identity"
        if encoding=="identity":decoded=raw
        elif encoding=="gzip":
            try:
                with gzip.GzipFile(fileobj=io.BytesIO(raw))as reader:decoded=reader.read(limit+1)
            except (OSError,EOFError)as exc:raise RuntimeError("invalid gzip native receipt body")from exc
        else:raise RuntimeError("unsupported native receipt Content-Encoding: "+encoding)
        if len(decoded)>limit:raise RuntimeError("decoded native receipt body limit")
        return decoded,encoding

    def _body(self, handler):
        lengths=handler.headers.get_all("Content-Length",[]);transfer=handler.headers.get("Transfer-Encoding")
        if len(lengths)>1 or transfer and lengths:raise ValueError("ambiguous request framing")
        if transfer:
            if transfer.lower()!="chunked":raise ValueError("unsupported request transfer coding")
            body=bytearray()
            while True:
                line=handler.rfile.readline(128)
                if not line.endswith(b"\r\n"):raise ValueError("invalid chunk framing")
                size=int(line.split(b";",1)[0],16)
                if size<0 or len(body)+size>self.max_body_bytes:raise ValueError("proxy body limit")
                if size==0:
                    if handler.rfile.readline(3)!=b"\r\n":raise ValueError("request trailers not supported")
                    return bytes(body)
                chunk=handler.rfile.read(size)
                if len(chunk)!=size or handler.rfile.read(2)!=b"\r\n":raise ValueError("truncated request chunk")
                body.extend(chunk)
        length=int(lengths[0])if lengths else 0
        if length<0 or length>self.max_body_bytes:raise ValueError("proxy body limit")
        body=handler.rfile.read(length)
        if len(body)!=length:raise ValueError("truncated request body")
        return body

    def _forward(self, handler):
        with self.lock:self.active+=1
        connection=None
        def expire():
            for endpoint in(handler.connection,None if connection is None else connection.sock):
                if endpoint:
                    try:endpoint.shutdown(socket.SHUT_RDWR)
                    except OSError:pass
        timer=threading.Timer(self.timeout,expire);timer.daemon=True;timer.start()
        try:
            if not self.bound.wait(min(self.timeout,5)):raise RuntimeError("gateway instance was not bound before forwarding")
            self.diag.check()
            route=urllib.parse.urlsplit(handler.path);decoded=urllib.parse.unquote(route.path)
            parts=decoded.split("/")
            if route.scheme or route.netloc or ".."in parts or "\\"in decoded or decoded not in("/","/readyz","/healthz","/collections")and not decoded.startswith("/collections/"+self.collection+"/")and decoded!="/collections/"+self.collection:
                raise ValueError("proxy refused an unregistered route")
            body=self._body(handler);started=time.time_ns()
            excluded={"host","connection","keep-alive","proxy-connection","transfer-encoding","content-length","upgrade","te","trailer"}
            headers={k:v for k,v in handler.headers.items()if k.lower()not in excluded}
            headers["Content-Length"]=str(len(body))
            connection=http.client.HTTPConnection(self.upstream.hostname,self.upstream.port,timeout=self.timeout)
            connection.request(handler.command,handler.path,body=body,headers=headers)
            response=connection.getresponse();raw=response.read(self.max_body_bytes+1)
            if len(raw)>self.max_body_bytes:raise ValueError("proxy response body limit")
            if handler.command=="PUT"and decoded=="/collections/"+self.collection+"/index":
                with self.lock:
                    if len(self.records)>=64:raise RuntimeError("native index receipt limit")
                    row=dict(sequence_id=len(self.records)+1,request_start_unix_ns=started,response_end_unix_ns=time.time_ns(),
                             method=handler.command,path=handler.path,peer=list(handler.client_address),gateway=self.binding,
                             request_headers=self._headers(handler.headers),response_headers=self._headers(response.headers),
                             request_body_base64=base64.b64encode(body).decode(),request_sha256=hashlib.sha256(body).hexdigest(),
                             response_status=response.status,response_body_base64=base64.b64encode(raw).decode(),response_sha256=hashlib.sha256(raw).hexdigest(),decoded_body_limit_bytes=self.max_body_bytes)
                    decode_error=None
                    for role,encoded in(("request",body),("response",raw)):
                        try:
                            decoded,encoding=self.decoded_body(encoded,row[role+"_headers"],self.max_body_bytes)
                            row.update({role+"_content_encoding":encoding,role+"_decoded_body_base64":base64.b64encode(decoded).decode(),
                                        role+"_decoded_sha256":hashlib.sha256(decoded).hexdigest(),role+"_decoded_bytes":len(decoded)})
                        except Exception as exc:
                            row[role+"_decode_error"]=repr(exc);decode_error=decode_error or exc
                    with self.journal.open("a",encoding="utf-8")as handle:
                        handle.write(json.dumps(row,ensure_ascii=False,separators=(",",":"))+"\n");handle.flush()
                    self.records.append(row)
                    if decode_error:self._fail(decode_error)
            handler.send_response(response.status)
            for key,value in response.getheaders():
                if key.lower()not in excluded:handler.send_header(key,value)
            handler.send_header("Content-Length",str(len(raw)));handler.send_header("Connection","close");handler.end_headers()
            handler.wfile.write(raw);handler.wfile.flush();handler.close_connection=True
        except BaseException as exc:
            self._fail(exc)
            try:handler.send_error(502,"bounded native observer stopped")
            except OSError:pass
        finally:
            timer.cancel()
            if connection:connection.close()
            with self.lock:self.active-=1

    @staticmethod
    def successful_fields(records):
        fields=set()
        for row in records:
            request_raw=base64.b64decode(row["request_body_base64"],validate=True);response_raw=base64.b64decode(row["response_body_base64"],validate=True)
            if hashlib.sha256(request_raw).hexdigest()!=row["request_sha256"]or hashlib.sha256(response_raw).hexdigest()!=row["response_sha256"]:
                raise RuntimeError("native index raw body SHA mismatch")
            limit=row.get("decoded_body_limit_bytes",8388608)
            if type(limit)is not int or not 0<limit<=8388608:raise RuntimeError("invalid receipt decoded body limit")
            decoded=[]
            for role,encoded in(("request",request_raw),("response",response_raw)):
                body,encoding=NativeIndexProxy.decoded_body(encoded,row.get(role+"_headers",{}),limit)
                if role+"_decoded_sha256"in row and (hashlib.sha256(body).hexdigest()!=row[role+"_decoded_sha256"]or base64.b64decode(row[role+"_decoded_body_base64"],validate=True)!=body or row.get(role+"_content_encoding")!=encoding):
                    raise RuntimeError("native index decoded body SHA/encoding mismatch")
                decoded.append(json.loads(body))
            request,response=decoded
            if row["response_status"]in range(200,300)and response.get("status")=="ok"and response.get("result")is not False:
                if request.get("field_schema")!="keyword"or request.get("field_name")not in NATIVE_KEYWORDS:
                    raise RuntimeError("unexpected native payload index request")
                fields.add(request["field_name"])
        return fields

    def wait_for_indexes(self, required_fields=None, timeout=60):
        required=set(NATIVE_KEYWORDS if required_fields is None else required_fields)
        if required!=set(NATIVE_KEYWORDS)or not 0<float(timeout)<=120:raise ValueError("exactly eight native keyword indexes and bounded wait required")
        deadline=time.monotonic()+float(timeout)
        while time.monotonic()<deadline:
            self.diag.check()
            if self.failure:raise RuntimeError(self.failure)
            try:
                with self.lock:fields=self.successful_fields(list(self.records))
            except Exception as exc:self._fail(exc);raise
            if fields==required:
                info=self.diag.request("GET","/collections/"+self.collection)["result"]
                if set(info.get("payload_schema",{}))==required and all(info["payload_schema"][f].get("data_type")=="keyword"for f in required):
                    self.schema=info
                    return dict(fields=sorted(fields),schema=info)
            time.sleep(.05)
        raise TimeoutError("native gateway did not produce eight successful keyword PUTs and schema")

    def close(self):
        if self.closed is not None:
            if self.failure:raise RuntimeError(self.failure)
            return self.closed
        if self.server:
            stopper=threading.Thread(target=self.server.shutdown,daemon=True);stopper.start();stopper.join(2)
            self.server.server_close();self.thread.join(2)
            deadline=time.monotonic()+self.timeout+1
            while self.active and time.monotonic()<deadline:time.sleep(.02)
            with socket.socket()as probe:
                probe.settimeout(.2);accepting=probe.connect_ex(("127.0.0.1",self.server.server_port))==0
            if stopper.is_alive()or self.thread.is_alive()or self.active or accepting:self._fail(RuntimeError("native proxy exit unconfirmed"))
        else:accepting=False
        validation_error=None
        try:fields=sorted(self.successful_fields(self.records))
        except Exception as exc:
            validation_error=repr(exc);fields=None;self._fail(exc)
        report=dict(schema="l3_native_index_transport_v1",collection=self.collection,upstream=self.upstream.geturl(),proxy_url=getattr(self,"url",None),
                    gateway=self.binding,gateway_exit_code=None if self.gateway is None else self.gateway.poll(),
                    journal_path=str(self.journal),journal_sha256=sha(self.journal)if self.journal.exists()else None,
                    receipt_count=len(self.records),successful_fields=fields,receipt_validation_error=validation_error,payload_schema=None if self.schema is None else self.schema.get("payload_schema"),
                    close_unix_ns=time.time_ns(),server_thread_alive=self.thread.is_alive()if self.thread else False,active_handlers=self.active,port_accepting=accepting,failure=self.failure)
        self.diag.save(self.manifest,report)
        self.closed=dict(proxy_manifest_path=str(self.manifest),proxy_manifest_sha256=sha(self.manifest),**report)
        self.diag.event("NATIVE_PROXY_CLOSED",manifest_path=str(self.manifest),manifest_sha256=sha(self.manifest),failure=self.failure)
        if self.failure:raise RuntimeError(self.failure)
        return self.closed


def resource_observation(processes):
    """Native read-only counters; unavailable values remain null."""
    result={"sample_unix_ns":time.time_ns(),"host_available_physical_bytes":None,"host_total_physical_bytes":None,
            "host_error":None,"processes":[]}
    for label,pid,alive in processes:
        result["processes"].append({"label":label,"pid":pid,"alive":alive,"cpu_seconds":None,
                                    "working_set_bytes":None,"peak_working_set_bytes":None,"creation_filetime":None,"error":None})
    if os.name!="nt":
        result["host_error"]="unsupported_platform"
        for row in result["processes"]:row["error"]="unsupported_platform"
        return result
    try:
        import ctypes
        from ctypes import wintypes as W
        class Memory(ctypes.Structure):
            _fields_=[("length",W.DWORD),("load",W.DWORD)]+[(name,ctypes.c_ulonglong)for name in
                ("total_phys","avail_phys","total_page","avail_page","total_virtual","avail_virtual","avail_ext")]
        class Counters(ctypes.Structure):
            _fields_=[("cb",W.DWORD),("faults",W.DWORD)]+[(name,ctypes.c_size_t)for name in
                ("peak_ws","ws","peak_paged","paged","peak_nonpaged","nonpaged","pagefile","peak_pagefile","private")]
        kernel=ctypes.WinDLL("kernel32",use_last_error=True);psapi=ctypes.WinDLL("psapi",use_last_error=True)
        kernel.GlobalMemoryStatusEx.argtypes=[ctypes.POINTER(Memory)]
        kernel.OpenProcess.argtypes=[W.DWORD,W.BOOL,W.DWORD];kernel.OpenProcess.restype=W.HANDLE
        kernel.CloseHandle.argtypes=[W.HANDLE]
        kernel.GetProcessTimes.argtypes=[W.HANDLE,*([ctypes.POINTER(W.FILETIME)]*4)]
        psapi.GetProcessMemoryInfo.argtypes=[W.HANDLE,ctypes.POINTER(Counters),W.DWORD]
        memory=Memory();memory.length=ctypes.sizeof(memory)
        if kernel.GlobalMemoryStatusEx(ctypes.byref(memory)):
            result.update(host_available_physical_bytes=memory.avail_phys,host_total_physical_bytes=memory.total_phys)
        else:result["host_error"]="GlobalMemoryStatusEx_"+str(ctypes.get_last_error())
        ticks=lambda f:(f.dwHighDateTime<<32)|f.dwLowDateTime
        for row in result["processes"]:
            if not row["alive"]:row["error"]="process_already_exited";continue
            handle=kernel.OpenProcess(0x410,False,row["pid"])
            if not handle:row["error"]="OpenProcess_"+str(ctypes.get_last_error());continue
            try:
                created,exited,kernel_time,user_time=(W.FILETIME()for _ in range(4));counter=Counters();counter.cb=ctypes.sizeof(counter)
                if kernel.GetProcessTimes(handle,ctypes.byref(created),ctypes.byref(exited),ctypes.byref(kernel_time),ctypes.byref(user_time)):
                    row.update(cpu_seconds=(ticks(kernel_time)+ticks(user_time))/1e7,creation_filetime=ticks(created))
                else:row["error"]="GetProcessTimes_"+str(ctypes.get_last_error())
                if psapi.GetProcessMemoryInfo(handle,ctypes.byref(counter),ctypes.sizeof(counter)):
                    row.update(working_set_bytes=counter.ws,peak_working_set_bytes=counter.peak_ws)
                else:row["error"]=(row["error"]or"")+" GetProcessMemoryInfo_"+str(ctypes.get_last_error())
            finally:kernel.CloseHandle(handle)
    except Exception as exc:
        result["host_error"]="resource_counter_exception:"+repr(exc)
        for row in result["processes"]:
            if row["cpu_seconds"]is None or row["working_set_bytes"]is None:row["error"]=result["host_error"]
    return result


def sha(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def popen_creation_time(proc):
    """Read the original Windows process handle, never reopen by numeric PID."""
    if os.name!="nt":return None,"original_handle_identity_unsupported"
    try:
        import ctypes
        from ctypes import wintypes as W
        kernel=ctypes.WinDLL("kernel32",use_last_error=True)
        kernel.GetProcessTimes.argtypes=[W.HANDLE,*([ctypes.POINTER(W.FILETIME)]*4)]
        created,exited,kernel_time,user_time=(W.FILETIME()for _ in range(4))
        if not kernel.GetProcessTimes(W.HANDLE(int(proc._handle)),ctypes.byref(created),ctypes.byref(exited),ctypes.byref(kernel_time),ctypes.byref(user_time)):
            return None,"GetProcessTimes_original_handle_"+str(ctypes.get_last_error())
        return (created.dwHighDateTime<<32)|created.dwLowDateTime,None
    except Exception as exc:return None,"original_handle_identity_exception:"+repr(exc)


def reject_links(path):
    """Check lexical paths before resolving, including directory junctions."""
    path = pathlib.Path(path).absolute()
    st = path.lstat()
    if path.is_symlink() or getattr(st, "st_file_attributes", 0) & 0x400:
        raise RuntimeError("reparse/symlink ownership refused: " + str(path))
    if path.is_file() and st.st_nlink != 1:
        raise RuntimeError("hardlink ownership refused: " + str(path))
    return path


def owned_target(root, target):
    root, target = pathlib.Path(root).absolute(), pathlib.Path(target).absolute()
    if ".." in root.parts or ".." in target.parts:
        raise RuntimeError("parent traversal is not an owned lexical path")
    if target == root or root not in target.parents:
        raise RuntimeError("target is outside the exclusive budget root")
    for ancestor in reversed((root,*root.parents)):
        reject_links(ancestor)
    chain = list(target.relative_to(root).parts)
    current = root
    for part in chain:
        current /= part
        if current.exists() or current.is_symlink():
            reject_links(current)
    return target


def read_inventory(path):
    """Reconstruct a new delta against its checksummed, same-directory full base."""
    path=pathlib.Path(path);value=json.loads(path.read_text(encoding="utf-8"))
    if value.get("inventory_encoding")is None:return value
    if value.get("inventory_encoding")!="l3_inventory_delta_v1":raise ValueError("unknown inventory encoding")
    name=value["base_path"]
    if pathlib.Path(name).name!=name or name in(".","..")or pathlib.Path(name).drive:raise ValueError("invalid inventory base path")
    base=path.parent/name;reject_links(base)
    if sha(base)!=value["base_sha256"]:raise RuntimeError("inventory base SHA mismatch")
    original=json.loads(base.read_text(encoding="utf-8"))
    if original.get("inventory_encoding"):raise ValueError("inventory delta base must be full")
    files={f["path"]:f for f in original["files"]}
    for key in value["files_removed"]:
        if key not in files:raise ValueError("inventory removed unknown path")
        del files[key]
    changes=value["files_changed"]
    if len({f["path"]for f in changes})!=len(changes):raise ValueError("duplicate changed inventory paths")
    files.update({f["path"]:f for f in changes})
    result={k:v for k,v in value.items()if k not in("inventory_encoding","base_path","base_sha256","files_changed","files_removed")}
    result["files"]=[files[key]for key in sorted(files)]
    return result


def cleanup_owned(root, runtime, owner, procs):
    """Delete only registered data after confirmed exit; verify the outcome."""
    if any(getattr(proc,"_l3_cleanup_blocked",None)for _,proc in procs):
        raise RuntimeError("process/descendant exit proof is incomplete; cleanup permanently refused")
    if any(proc.poll() is None for _, proc in procs):
        raise RuntimeError("owned process exit not confirmed; cleanup refused")
    runtime = owned_target(root, runtime)
    marker = owned_target(root, runtime / MARKER)
    if json.loads(marker.read_text(encoding="utf-8")) != owner:
        raise RuntimeError("unknown runtime ownership marker; cleanup refused")
    allowed = {*DATA_DIRS, MARKER, "qdrant.yaml", "logs", ".qdrant-initialized"}
    unknown = {p.name for p in runtime.iterdir()} - allowed
    if unknown:
        raise RuntimeError("unknown runtime entries; cleanup refused: " + str(sorted(unknown)))
    targets = []
    for name in DATA_DIRS:
        target = owned_target(root, runtime / name)
        if target.exists():
            for parent, dirs, files in os.walk(target, followlinks=False):
                reject_links(parent)
                for entry in dirs + files:
                    reject_links(pathlib.Path(parent) / entry)
            targets.append(target)
    for target in targets:
        # Recheck the lexical boundary and marker directly before mutation.
        owned_target(root, target)
        if json.loads(marker.read_text(encoding="utf-8")) != owner:
            raise RuntimeError("runtime owner changed before cleanup")
        shutil.rmtree(target)
        if target.exists():
            raise RuntimeError("cleanup left a registered data directory")
    return {"removed": [p.name for p in targets], "remaining": sorted(p.name for p in runtime.iterdir())}


class Diagnostic:
    def __init__(self, api, root, out, plan):
        self.api, self.root, self.out, self.plan = api, pathlib.Path(root).absolute(), pathlib.Path(out).absolute(), plan
        if type(plan.get("vector_tolerance",VECTOR_TOLERANCE))not in(int,float) or plan.get("vector_tolerance",VECTOR_TOLERANCE)!=VECTOR_TOLERANCE:
            raise ValueError("vector tolerance is frozen at 2e-6 and cannot be changed")
        self.full_source = None
        self.expected_inputs = {}
        self.inventory_base = None
        self.native_bootstrap = None
        self.native_gateway_instances = set()
        native=plan.get("native_index_bootstrap")
        if native and (plan.get("source_mode")!="native_full_payload" or plan.get("payload_indexes") or plan.get("index_probe")):
            raise ValueError("native eight-index mode requires full payload and forbids manual index creation/threshold probes")
        shards=plan.get("registered_shards",["0"])
        if not isinstance(shards,(list,tuple))or not shards or any(type(s)is not str or not s.isascii()or not s.isdecimal()or str(int(s))!=s for s in shards)or len(set(shards))!=len(shards):
            raise ValueError("registered_shards must be an explicit unique list of canonical shard numbers")
        self.registered_shards=tuple(shards)
        self.resource_prior = {}
        self.http_counts = {}
        self.build_observation_label = None
        self.registered_build_dirs = ()
        self.qdrant_startup_actor = None
        self.qdrant_wal_open_tmp_rescan = plan.get("qdrant_wal_open_tmp_rescan", False)
        if type(self.qdrant_wal_open_tmp_rescan) is not bool:
            raise ValueError("qdrant_wal_open_tmp_rescan must be an explicit bool")
        self.wal_open_tmp_create_scope = None
        self.wal_open_tmp_scope_used = False
        self.guard = int(plan.get("early_stop_bytes", EARLY_STOP))
        if not 0 < self.guard <= EARLY_STOP:
            raise ValueError("diagnostic early stop may only tighten the authorized threshold")
        self.interval = float(plan.get("sample_interval_seconds", .25))
        if not 0 < self.interval <= 1:
            raise ValueError("sample interval must be positive and <=1 second")
        self.lock = threading.RLock()
        self.abort = BudgetAbort()
        self.first_failure = None
        self.seq = 0
        self.sample_seq = 0
        self.inventory_seq = 0
        self.maximum = None
        self.maximum_allocated = None
        self.maximum_incomplete_partial = None
        self.sample_times = []
        self.finished = threading.Event()
        self.transition = threading.Event()
        self.transition_kind = None
        self.capture_active = False
        self.capture_count = 0
        self.capture_dropped = 0
        self.last_layout = None
        self.capture_peak = None
        self.capture_limit = int(plan.get("layout_capture_limit",4))
        if not 1 <= self.capture_limit <= 8:
            raise ValueError("layout capture limit must be between 1 and 8")
        self.monitor = None
        self.procs = []
        self.process_instances = {}
        self.cleanup_blocked = None
        self.owner = {"run_id": plan["run_id"], "group": plan["group"], "budget_root": str(self.root), "runtime": str(self.out / "runtime")}
        self.result = {"schema": "l3_storage_diagnostic_v1", "group": plan["group"], "run_id": plan["run_id"],
                       "admitted": False, "required_stages_complete": False, "outcome": "running", "first_failure": None,
                       "hard_limit_bytes": HARD_LIMIT, "early_stop_bytes": self.guard,
                       "sample_interval_seconds": self.interval, "budget_scope": "entire exclusive budget root",
                       "performance_admission": False, "registered_shards":list(self.registered_shards),"inventories": [], "processes": [], "steps": []}

    def save(self,path,value):
        path=pathlib.Path(path);path.parent.mkdir(parents=True,exist_ok=True)
        if self.plan.get("compact_inventory",True):
            path.write_text(json.dumps(value,ensure_ascii=False,separators=(",",":"),allow_nan=False),encoding="utf-8")
        else:self.api.save(path,value)

    def resources(self):
        observed=resource_observation([("runner",os.getpid(),True)]+[(label,proc.pid,True)for label,proc in self.procs if proc.poll()is None])
        now=time.monotonic_ns()
        for row in observed["processes"]:
            key=(row["pid"],row["creation_filetime"]);previous=self.resource_prior.get(key);row["cpu_percent_one_core"]=None
            if row["cpu_seconds"]is not None:
                if previous and now>previous[0]:row["cpu_percent_one_core"]=(row["cpu_seconds"]-previous[1])*1e11/(now-previous[0])
                self.resource_prior[key]=(now,row["cpu_seconds"])
        observed["cpu_note"]="Process CPU time / wall interval; one busy core is 100 percent; first or missing sample is null. Not a capacity benchmark."
        return observed

    def register_process(self,label,proc):
        if id(proc)in self.process_instances:raise ValueError("process instance already registered")
        created,error=popen_creation_time(proc)
        row=dict(label=label,pid=proc.pid,creation_filetime=created,identity_error=error,registered_unix_ns=time.time_ns())
        self.process_instances[id(proc)]=row;self.procs.append((label,proc))
        self.event("PROCESS_REGISTERED",**row)
        return row

    def refuse_process_cleanup(self,proc,reason,detail):
        self.cleanup_blocked=self.cleanup_blocked or reason
        proc._l3_cleanup_blocked=reason
        self.fail(reason,detail)

    def assert_cleanup_safe(self):
        if self.cleanup_blocked or any(getattr(proc,"_l3_cleanup_blocked",None)for _,proc in self.procs):
            raise RuntimeError("process/descendant proof incomplete; cleanup permanently refused")
        if any(proc.poll()is None for _,proc in self.procs):raise RuntimeError("owned process exit not confirmed")

    def prepare_qdrant_startup(self):
        """Validate the immutable owner/parents before spawning a clearing loader."""
        runtime=owned_target(self.root,self.out/"runtime")
        marker=owned_target(self.root,runtime/MARKER)
        if json.loads(marker.read_text(encoding="utf-8"))!=self.owner:raise RuntimeError("startup runtime owner differs")
        collection=getattr(self,"collection",None)
        if not isinstance(collection,str)or not collection or collection in(".","..")or len(pathlib.Path(collection).parts)!=1 or pathlib.Path(collection).drive or pathlib.Path(collection).root:
            raise ValueError("plain registered startup collection required")
        if "0"not in self.registered_shards:raise ValueError("startup cleanup observer requires registered shard0")
        target=owned_target(self.root,runtime/"qdrant-storage"/"collections"/collection/"0"/"temp_segments")
        if target.exists()and not target.is_dir():raise RuntimeError("startup temp_segments root is not a directory")
        return target

    def arm_qdrant_startup(self,label,proc,target):
        with self.lock:
            if self.qdrant_startup_actor is not None:raise RuntimeError("Qdrant startup observation already active")
            registered=self.process_instances.get(id(proc));created,error=popen_creation_time(proc)
            if registered is None or registered["label"]!=label or not label.startswith("qdrant")or registered["creation_filetime"]is None or created!=registered["creation_filetime"]or proc.poll()is not None:
                self.refuse_process_cleanup(proc,"startup_process_identity_unconfirmed",dict(pid=proc.pid,creation_filetime=created,error=error))
                raise RuntimeError("startup original process instance cannot be confirmed")
            self.qdrant_startup_actor=dict(proc=proc,label=label,pid=proc.pid,creation_filetime=created,target=target)
            self.event("QDRANT_STARTUP_OBSERVATION_ARMED",**self.qdrant_startup_metadata())

    def qdrant_startup_metadata(self):
        actor=self.qdrant_startup_actor
        return None if actor is None else{key:str(actor[key])if key=="target"else actor[key]for key in("label","pid","creation_filetime","target")}

    def disarm_qdrant_startup(self,proc):
        with self.lock:
            if self.qdrant_startup_actor is not None and self.qdrant_startup_actor["proc"]is proc:
                try:self.event("QDRANT_STARTUP_OBSERVATION_CLOSED",**self.qdrant_startup_metadata())
                finally:self.qdrant_startup_actor=None

    def owned_qdrant_startup_disappearance(self,item):
        actor=self.qdrant_startup_actor
        if actor is None or actor["proc"].poll()is not None:return False
        if item.get("operation")!="directory_walk"or item.get("kind")!="disappeared"or item.get("errno")!=2 or item.get("winerror")!=3:return False
        if item.get("observed_type")not in(None,"directory")or item.get("lstat_observed_type")not in(None,"directory"):return False
        if not isinstance(item.get("path"),str)or ".."in pathlib.Path(item["path"]).parts:return False
        registered=self.process_instances.get(id(actor["proc"]))
        if registered is None or registered["creation_filetime"]!=actor["creation_filetime"]or "0"not in self.registered_shards:return False
        expected=self.out/"runtime/qdrant-storage/collections"/self.collection/"0/temp_segments"
        if pathlib.Path(item["path"]).absolute()!=expected or actor["target"]!=expected:return False
        # Do not stat the disappearing root. Recheck its stable owned parents.
        try:
            owned_target(self.root,expected.parent)
            marker=owned_target(self.root,self.out/"runtime"/MARKER)
            return expected.parent.is_dir()and json.loads(marker.read_text(encoding="utf-8"))==self.owner
        except (OSError,RuntimeError,ValueError):return False

    def _wal_open_tmp_actor(self):
        live=[(label,proc)for label,proc in self.procs if label.startswith("qdrant")and proc.poll()is None]
        if len(live)!=1:raise RuntimeError("one original live Qdrant instance required")
        label,proc=live[0];registered=self.process_instances.get(id(proc))
        created,error=popen_creation_time(proc)
        if (registered is None or registered.get("label")!=label or registered.get("pid")!=proc.pid
                or type(created)is not int or created<=0 or error is not None
                or registered.get("creation_filetime")!=created or registered.get("identity_error")is not None
                or proc.poll()is not None):
            raise RuntimeError("WAL observation original Qdrant identity unconfirmed")
        current=resource_observation([(label,proc.pid,True)])["processes"]
        if (len(current)!=1 or type(current[0].get("creation_filetime"))is not int
                or current[0]["creation_filetime"]!=created or proc.poll()is not None):
            raise RuntimeError("WAL observation current PID identity differs from original handle")
        for other,process in self.procs:
            business=any(token in other.lower()for token in("gateway","helper","loadgen","client"))
            if business and (process.poll()is None or other!="gateway-config-check"):
                raise RuntimeError("WAL observation is restricted to pre-business creation")
        return dict(proc=proc,label=label,pid=proc.pid,creation_filetime=created)

    def _wal_open_tmp_parents(self,scope,target):
        import stat
        runtime=self.out/"runtime"
        marker=owned_target(self.root,runtime/MARKER)
        raw=marker.read_bytes()
        if json.loads(raw)!=self.owner or hashlib.sha256(raw).hexdigest()!=scope["owner_marker_sha256"]:
            raise RuntimeError("WAL observation owner marker changed")
        owned_target(self.root,target)
        current=self.root
        for part in (None,*target.relative_to(self.root).parts):
            if part is not None:current/=part
            st=current.lstat();reject_links(current)
            if not stat.S_ISDIR(st.st_mode):raise RuntimeError("WAL observation parent is not an ordinary directory")
            identity=(st.st_dev,st.st_ino)
            if not st.st_ino:raise RuntimeError("WAL observation parent identity missing")
            key=str(current)
            if scope["parent_identities"].setdefault(key,identity)!=identity:
                raise RuntimeError("WAL observation parent instance changed")

    def wal_open_tmp_scope_metadata(self):
        scope=self.wal_open_tmp_create_scope
        if scope is None:return None
        return {key:scope[key]for key in("scope_id","label","pid","creation_filetime","armed_unix_ns")}

    def begin_wal_open_tmp_create_scope(self):
        """One explicit pre-business collection-create scope; not a WAL factory claim."""
        with self.lock:
            if not self.qdrant_wal_open_tmp_rescan or self.wal_open_tmp_scope_used or self.wal_open_tmp_create_scope is not None:
                raise RuntimeError("WAL observed-zero create scope disabled or already used")
            self.check()
            collection=getattr(self,"collection",None)
            token=pathlib.Path(collection)if type(collection)is str and collection else None
            if token is None or token.drive or token.root or token.name!=collection or collection in(".",".."):
                raise ValueError("plain registered WAL collection required")
            if any(step.get("stage")=="create_empty_collection"for step in self.result["steps"]):
                raise RuntimeError("WAL observation cannot arm after collection creation")
            actor=self._wal_open_tmp_actor()
            marker=owned_target(self.root,self.out/"runtime"/MARKER)
            raw=marker.read_bytes()
            if json.loads(raw)!=self.owner:raise RuntimeError("WAL observation runtime owner differs")
            scope=dict(**actor,scope_id=uuid.uuid4().hex,armed_unix_ns=time.time_ns(),steps_before=len(self.result["steps"]),
                       owner_marker_sha256=hashlib.sha256(raw).hexdigest(),parent_identities={})
            self._wal_open_tmp_parents(scope,self.out/"runtime/qdrant-storage")
            self.wal_open_tmp_create_scope=scope;self.wal_open_tmp_scope_used=True
            try:
                self.event("WAL_OPEN_TMP_CREATE_SCOPE_ARMED",**self.wal_open_tmp_scope_metadata(),
                           literal="TMP-OPEN-1.tmp",policy="exact_observation_only",writer_and_suffix_origin="unknown")
            except Exception:
                self.wal_open_tmp_create_scope=None
                raise

    def end_wal_open_tmp_create_scope(self,complete_after_action):
        with self.lock:
            scope=self.wal_open_tmp_create_scope
            if scope is None:raise RuntimeError("WAL observed-zero create scope is not active")
            try:
                steps=self.result["steps"][scope["steps_before"]:]
                complete=(type(complete_after_action)is bool and complete_after_action and self.first_failure is None
                          and len(steps)==1 and steps[0].get("stage")=="create_empty_collection"
                          and type(steps[0].get("logical_bytes"))is int)
                if type(complete_after_action)is not bool or (complete_after_action and not complete):
                    self.fail("wal_create_scope_aftercheck_unconfirmed",dict(steps=steps))
                    raise RuntimeError("WAL scope requires the complete create action aftercheck")
                self.event("WAL_OPEN_TMP_CREATE_SCOPE_CLOSED",**self.wal_open_tmp_scope_metadata(),
                           complete_after_action=complete,first_failure=self.first_failure)
            finally:self.wal_open_tmp_create_scope=None

    def owned_wal_open_tmp_zero_disappearance(self,item,data):
        """Observed zero-byte literal only; no inference about its writer/factory."""
        scope=self.wal_open_tmp_create_scope
        if not self.qdrant_wal_open_tmp_rescan or scope is None:return False
        if (item.get("operation")!="file_allocation"or item.get("kind")!="disappeared"
                or type(item.get("errno"))is not int or item["errno"]!=2
                or type(item.get("winerror"))is not int or item["winerror"]not in(2,3)
                or item.get("allocation_error")!="open_failed_"+str(item["winerror"])
                or not self.allocation_regular_file_witness(item)or data.get("logical_bytes")is not None
                or data.get("allocated_bytes")is not None):return False
        bounds=[data.get("scan_start_unix_ns"),item.get("lstat_started_unix_ns"),item.get("lstat_finished_unix_ns"),data.get("scan_end_unix_ns")]
        if any(type(value)is not int for value in bounds)or not scope["armed_unix_ns"]<=bounds[0]<=bounds[1]<=bounds[2]<=bounds[3]:return False
        if not isinstance(item.get("path"),str):return False
        path=pathlib.Path(item["path"])
        if not path.is_absolute()or ".."in path.parts:return False
        base=self.out/"runtime/qdrant-storage/collections"/self.collection
        try:parts=path.relative_to(base).parts
        except ValueError:return False
        if len(parts)!=3 or parts[0]not in self.registered_shards or parts[1:]!=("wal","TMP-OPEN-1.tmp"):return False
        relative=path.relative_to(self.root).as_posix()
        rows=[row for row in data.get("files",[])if row.get("path")==relative]
        if len(rows)!=1:return False
        row=rows[0];attrs=row.get("attributes")
        if (type(row.get("logical_bytes"))is not int or row["logical_bytes"]!=0
                or type(row.get("st_nlink"))is not int or row["st_nlink"]!=1 or row.get("allocated_bytes")is not None
                or row.get("allocation_error")!=item["allocation_error"]or type(attrs)is not int or attrs&(0x400|0x10)):return False
        try:
            actor=self._wal_open_tmp_actor()
            if actor["proc"]is not scope["proc"]or any(actor[key]!=scope[key]for key in("label","pid","creation_filetime")):return False
            self._wal_open_tmp_parents(scope,path.parent)
            # If the name has already reappeared it must still be ordinary,
            # single-linked and empty; disappearance itself remains untyped.
            try:st=path.lstat()
            except FileNotFoundError:return True
            import stat
            reject_links(path)
            return stat.S_ISREG(st.st_mode)and st.st_nlink==1 and st.st_size==0
        except (OSError,RuntimeError,ValueError):return False

    def owned_wal_open_rotation_disappearance(self,item,data):
        """Bounded qualification for the qdrant wal open-N rotation transient.

        Only a lstat/open ENOENT on <out>/runtime/qdrant-storage/collections/
        <collection>/<registered_shard>/wal/open-<N> can qualify, and only while
        exactly one registered live qdrant process owns this runtime and the
        executed binary matches the frozen plan hash. The bounded rescan must
        observe successor evidence: the same open-N back as an ordinary regular
        file, or the wal directory advanced to a higher open-M / closed segment.
        Every other ENOENT stays fatal; nothing is generalised.
        """
        if (item.get("operation") not in ("file_lstat","file_allocation")
                or item.get("kind")!="disappeared" or item.get("errno")!=2
                or item.get("winerror") not in (2,3)):return False
        if data.get("logical_bytes")is not None or data.get("allocated_bytes")is not None:return False
        value=item.get("path")
        if not isinstance(value,str):return False
        path=pathlib.Path(value)
        if not path.is_absolute()or ".."in path.parts:return False
        base=self.out/"runtime/qdrant-storage/collections"/self.collection
        try:parts=path.relative_to(base).parts
        except ValueError:return False
        if (len(parts)!=3 or parts[0]not in self.registered_shards
                or parts[1]!="wal"or not parts[2].startswith("open-")
                or not parts[2][5:].isdecimal()):return False
        if self.result.get("binary_sha256")!=self.plan.get("qdrant_sha256"):return False
        live=[(label,proc)for label,proc in self.procs
              if label.startswith("qdrant")and proc.poll()is None]
        if len(live)!=1:return False
        label,proc=live[0];registered=self.process_instances.get(id(proc))
        if (not isinstance(registered,dict)or registered.get("label")!=label
                or registered.get("pid")!=proc.pid
                or registered.get("identity_error")is not None
                or type(registered.get("creation_filetime"))is not int
                or registered["creation_filetime"]<=0):return False
        wal=path.parent
        try:
            entries=list(os.scandir(wal))
        except OSError:return False
        if any(entry.is_symlink()for entry in entries):return False
        names=[entry.name for entry in entries]
        try:st=path.lstat()
        except FileNotFoundError:
            successors=[n for n in names if n.startswith("open-")and n[5:].isdecimal()
                        and int(n[5:])>int(parts[2][5:])]
            closed=[n for n in names if n.startswith("closed-")]
            self.event("WAL_OPEN_ROTATION_QUALIFIED",path=path.as_posix(),
                       successor_evidence=sorted(successors+closed),
                       note="open segment absent; wal directory advanced under the "
                            "registered live qdrant instance with the frozen binary")
            return bool(successors or closed)
        import stat
        reject_links(path)
        return stat.S_ISREG(st.st_mode)and st.st_nlink==1

    def save_inventory(self,path,data):
        if not self.plan.get("inventory_deltas") or self.inventory_base is None:
            self.save(path,data)
            if self.plan.get("inventory_deltas"):
                self.inventory_base=(path,sha(path),{f["path"]:copy.deepcopy(f)for f in data["files"]})
            return
        base,digest,files=self.inventory_base
        actual={f["path"]:f for f in data["files"]}
        delta={k:v for k,v in data.items()if k!="files"}
        delta.update(inventory_encoding="l3_inventory_delta_v1",base_path=base.name,base_sha256=digest,
                     files_changed=[actual[key]for key in sorted(actual)if files.get(key)!=actual[key]],
                     files_removed=sorted(set(files)-set(actual)))
        self.save(path,delta)

    def bootstrap_native_indexes(self,stage):
        config=self.plan.get("native_index_bootstrap")
        if not config:return
        if self.native_bootstrap is None:
            path=owned_target(self.root,pathlib.Path(config["adapter_path"]))
            if sha(path)!=config["adapter_sha256"]:raise RuntimeError("native bootstrap adapter SHA mismatch")
            spec=importlib.util.spec_from_file_location("l3_native_bootstrap_"+config["adapter_sha256"][:12],path)
            module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
            self.native_bootstrap=module.bootstrap
        def bootstrap():
            receipt=self.native_bootstrap(self,stage)
            if receipt.get("business_chat_requests")!=0 or receipt.get("native_fixture_requests")!=0:
                raise RuntimeError("empty-collection native index bootstrap must consume zero chat/fixture")
            manifest=owned_target(self.root,pathlib.Path(receipt["proxy_manifest_path"]))
            if sha(manifest)!=receipt["proxy_manifest_sha256"]:raise RuntimeError("native transport manifest SHA mismatch")
            report=json.loads(manifest.read_text(encoding="utf-8"))
            journal=owned_target(self.root,pathlib.Path(report["journal_path"]))
            if sha(journal)!=report["journal_sha256"]:raise RuntimeError("native transport journal SHA mismatch")
            records=[json.loads(line)for line in journal.read_text(encoding="utf-8").splitlines()]
            gateway=report.get("gateway")or{}
            if report.get("schema")!="l3_native_index_transport_v1"or report.get("collection")!=self.collection or report.get("upstream")!=self.url:
                raise RuntimeError("native transport target/collection differs")
            if gateway.get("binary_sha256")!=config["gateway_sha256"]or not gateway.get("creation_filetime")or not gateway.get("config_sha256"):
                raise RuntimeError("native transport gateway identity incomplete/different")
            instance=(gateway.get("pid"),gateway["creation_filetime"])
            if instance in self.native_gateway_instances:raise RuntimeError("collection recreation requires a fresh native gateway instance")
            self.native_gateway_instances.add(instance)
            if report.get("failure")or report.get("server_thread_alive")or report.get("active_handlers")!=0 or report.get("port_accepting")or report.get("gateway_exit_code")is None:
                raise RuntimeError("native transport/gateway shutdown unconfirmed")
            if NativeIndexProxy.successful_fields(records)!=set(NATIVE_KEYWORDS)or len(records)!=report.get("receipt_count"):
                raise RuntimeError("native transport lacks eight successful keyword receipts")
            for row in records:
                parsed=urllib.parse.urlsplit(row["path"])
                if row.get("method")!="PUT"or parsed.path!="/collections/"+self.collection+"/index"or urllib.parse.parse_qs(parsed.query)!={"wait":["true"]}or row.get("gateway")!=gateway:
                    raise RuntimeError("native receipt route/wait/actor differs")
            receipt["verified_transport_sha256"]=sha(manifest)
            self.save(self.out/("native-bootstrap-"+stage+".json"),receipt)
            self.verify_native_indexes(0,"native_"+stage)
            return receipt
        self.action("native_indexes_"+stage,self.plan["estimates"]["native_bootstrap"],bootstrap)

    def verify_native_indexes(self,count,tag):
        info=self.get_info(tag+"_indexes");schema=info.get("payload_schema",{})
        if info.get("points_count")!=count or set(schema)!=set(NATIVE_KEYWORDS)or any(schema[f].get("data_type")!="keyword"or schema[f].get("points")!=count for f in NATIVE_KEYWORDS):
            raise RuntimeError("native eight-keyword schema/count mismatch")
        report=dict(point_count=count,payload_schema=schema,indexed_vectors_count=info.get("indexed_vectors_count"),filter_checks=[])
        if count:
            import full_payload as F
            sources=self.full_source["points"]
            cases=[]
            for i,point in enumerate(sources):
                values={f:point["payload"][f]for f in NATIVE_KEYWORDS}
                expected=[p["id"]for p in F.iter_points(self.full_source,count)if all(p["payload"][f]==value for f,value in values.items())]
                cases.append(("match_source_"+str(i),values,expected))
            for field in NATIVE_KEYWORDS:
                values={f:sources[0]["payload"][f]for f in NATIVE_KEYWORDS}
                absent="__m16_absent_"+hashlib.sha256(field.encode()).hexdigest()
                if any(point["payload"].get(field)==absent for point in sources):raise RuntimeError("filter negative marker collides")
                values[field]=absent;cases.append(("mismatch_"+field,values,[]))
            for name,values,expected in cases:
                query={"must":[{"key":f,"match":{"value":values[f]}}for f in NATIVE_KEYWORDS]}
                ids=[];offset=None;offsets=set();pages=0
                while True:
                    body=dict(filter=query,limit=256,with_payload=False,with_vector=False)
                    if offset is not None:body["offset"]=offset
                    page=self.request("POST","/collections/"+self.collection+"/points/scroll",body)["result"];pages+=1
                    ids.extend(point["id"]for point in page["points"])
                    offset=page.get("next_page_offset")
                    self.event("FILTER_SCROLL_PAGE",tag=tag,case=name,page=pages,count=len(page["points"]),next_page_offset=offset)
                    if offset is None:break
                    token=F.canonical_bytes(offset)
                    if token in offsets or pages>count+1:raise RuntimeError("filter pagination did not terminate")
                    offsets.add(token)
                if any(type(i)is not int for i in ids)or len(set(ids))!=len(ids)or sorted(ids)!=expected:raise RuntimeError("combined native keyword filter result mismatch: "+name)
                report["filter_checks"].append(dict(case=name,filter=query,count=len(ids),pages=pages,
                                                   expected_ids_sha256=hashlib.sha256(F.canonical_bytes(expected)).hexdigest(),
                                                   actual_ids_sha256=hashlib.sha256(F.canonical_bytes(sorted(ids))).hexdigest()))
        self.save(self.out/(tag+"-native-index-validation.json"),report)
        return report

    @staticmethod
    def allocation_regular_file_witness(item):
        started,finished=item.get("lstat_started_unix_ns"),item.get("lstat_finished_unix_ns")
        return (item.get("lstat_observed_type")=="regular_file"and type(item.get("lstat_nlink"))is int and item["lstat_nlink"]==1
                and type(started)is int and type(finished)is int and 0<started<=finished)

    def owned_atomicwrite_disappearance(self,details):
        collection=getattr(self,"collection",None)
        if not isinstance(collection,str)or not collection or len(pathlib.Path(collection).parts)!=1 or collection in(".","..")or not details:return False
        token=pathlib.Path(collection)
        if token.drive or token.root or token.name!=collection:return False
        base=self.out/"runtime"/"qdrant-storage"/"collections"/collection
        for item in details:
            if not isinstance(item.get("path"),str):return False
            path=pathlib.Path(item.get("path","")).absolute()
            suffix=path.name[len(".atomicwrite"):]
            directory=path.name.startswith(".atomicwrite")and len(suffix)==6 and suffix.isascii()and suffix.isalnum()
            parent=path.parent.name
            parent_suffix=parent[len(".atomicwrite"):]
            child=path.name=="tmpfile.tmp"and parent.startswith(".atomicwrite")and len(parent_suffix)==6 and parent_suffix.isascii()and parent_suffix.isalnum()
            operation=item.get("operation")
            allocation=operation=="file_allocation"and self.allocation_regular_file_witness(item)
            known_operation=(directory and operation in("file_lstat","directory_lstat","directory_walk"))or(child and(operation=="file_lstat"or allocation))
            if (item.get("kind")!="disappeared"or item.get("errno")!=2 or not known_operation
                    or item.get("winerror")not in(None,2,3)or base not in path.parents or ".."in path.parts):
                return False
        return True

    def owned_rocksdb_retired_file_kind(self,item):
        collection=getattr(self,"collection",None)
        if not isinstance(collection,str)or not collection or len(pathlib.Path(collection).parts)!=1 or collection in(".",".."):return None
        token=pathlib.Path(collection)
        if token.drive or token.root or token.name!=collection:return None
        base=self.out/"runtime"/"qdrant-storage"/"collections"/collection
        if not isinstance(item.get("path"),str):return None
        path=pathlib.Path(item["path"]).absolute()
        if ".."in path.parts:return None
        try:parts=path.relative_to(base).parts
        except ValueError:return None
        if len(parts)!=5:return None
        shard,segments,segment,index,name=parts
        try:canonical_uuid=str(uuid.UUID(segment))==segment.lower()
        except (ValueError,AttributeError):return None
        if shard not in getattr(self,"registered_shards",("0",))or segments!="segments"or not canonical_uuid or index!="payload_index":return None
        if (item.get("kind")!="disappeared"or item.get("errno")!=2 or item.get("winerror")not in(None,2,3)
                or item.get("operation")not in("file_lstat","file_allocation")or item.get("entry_classification")=="walk_directory"
                or item.get("lstat_nlink")not in(None,1)or item.get("lstat_observed_type")not in(None,"regular_file")):
            return None
        if item["operation"]=="file_allocation"and not self.allocation_regular_file_witness(item):return None
        # This deliberately narrower six-digit policy is not RocksDB's full
        # parser. Fixed control files, .ldb/.blob and information logs stay out.
        formats=(("wal","",".log",False),("table","",".sst",False),("manifest","MANIFEST-","",False),
                 ("options","OPTIONS-","",False),("numeric_temp","",".dbtmp",True),("options_temp","OPTIONS-",".dbtmp",False))
        for kind,prefix,suffix,zero_allowed in formats:
            if not name.startswith(prefix)or not name.endswith(suffix):continue
            number=name[len(prefix):len(name)-len(suffix)if suffix else len(name)]
            if len(number)==6 and number.isascii()and number.isdecimal()and(zero_allowed or int(number)>0):
                return "identity_temp"if kind=="numeric_temp"and int(number)==0 else kind
        return None

    def owned_rocksdb_wal_disappearance(self,details):
        """Keep the accepted WAL-only interface; table files are a distinct kind."""
        return bool(details)and all(self.owned_rocksdb_retired_file_kind(item)=="wal"for item in details)

    def begin_build_observation(self,label):
        """Explicit producer window; never reuse Qdrant optimizer semantics."""
        with self.lock:
            if self.build_observation_label is not None:raise RuntimeError("build observation window already active")
            declared=self.plan.get("registered_build_dirs")
            if not isinstance(label,str)or not label or not isinstance(declared,list)or not declared:
                raise ValueError("build observation requires a label and frozen registered_build_dirs")
            roots=[]
            for name in declared:
                if not isinstance(name,str):raise ValueError("build directory must be repository-independent relative text")
                relative=pathlib.Path(name)
                if relative.drive or relative.root or ".."in relative.parts or len(relative.parts)<2 or relative.parts[0]!="temp":
                    raise RuntimeError("build directory must stay below the exclusive temp tree")
                roots.append(owned_target(self.root,self.root/relative))
            if len(set(roots))!=len(roots):raise ValueError("duplicate build directories")
            self.registered_build_dirs=tuple(roots);self.build_observation_label=label
            self.event("BUILD_OBSERVATION_STARTED",label=label,registered_dirs=[p.relative_to(self.root).as_posix()for p in roots],producer_scope="owned build commands and registered reconstructible scratch cleanup")

    def end_build_observation(self):
        with self.lock:
            self.event("BUILD_OBSERVATION_ENDED",label=self.build_observation_label)
            self.build_observation_label=None;self.registered_build_dirs=()

    def owned_build_disappearance(self,item):
        if self.build_observation_label is None or not isinstance(item.get("path"),str):return False
        path=pathlib.Path(item["path"]).absolute()
        if ".."in path.parts or not any(path==p or p in path.parents for p in self.registered_build_dirs):return False
        if item.get("kind")!="disappeared"or item.get("errno")!=2 or item.get("winerror")not in(None,2,3):return False
        operation=item.get("operation")
        if operation=="file_allocation":return self.allocation_regular_file_witness(item)
        return operation in("file_lstat","directory_lstat","directory_walk")

    def fail(self, reason, detail=None):
        with self.lock:
            if self.first_failure is None:
                self.first_failure = {"reason": reason, "detail": detail, "unix_ns": time.time_ns()}
            self.abort.request(reason, sample=detail)

    def event(self, event, **fields):
        with self.lock:
            self.seq += 1
            row = {"sequence_id": self.seq, "event": event, "unix_ns": time.time_ns(), "monotonic_ns": time.monotonic_ns(), **fields}
            try:
                with (self.out / "events.jsonl").open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
                    handle.flush()
            except Exception as exc:
                self.fail("event_write_failed", repr(exc))
                raise
            return row

    def sample(self, stage, full=False):
        with self.lock:
            retry_started=None
            retry_scan_seconds=0.0
            retry_wait_seconds=0.0
            retry_wall_seconds=0.0
            for attempt in range(1,9):
                scan_started=time.monotonic()
                data = self.api.storage_inventory(self.root, stage)
                scan_seconds=time.monotonic()-scan_started
                if any(f.get("st_nlink", 1) != 1 for f in data["files"]):
                    raise RuntimeError("hardlinks found inside exclusive diagnostic root")
                logical, allocated = data["logical_bytes"], data["allocated_bytes"]
                data.update(scan_attempt=attempt,scan_seconds=scan_seconds,
                            retry_policy_version=RETRY_POLICY_VERSION,
                            retry_wait_limit_seconds=RETRY_WAIT_LIMIT_SECONDS,
                            retry_wall_limit_seconds=RETRY_WALL_LIMIT_SECONDS,
                            retry_wall_scope=RETRY_WALL_SCOPE,
                            monitor_tool_version=TOOL_VERSION,monitor_tool_sha256=TOOL_SHA256,
                            monitor_tool_path=str(TOOL_PATH),
                            nonallocating_delete_transition=self.transition.is_set()and self.transition_kind=="delete",
                            nonallocating_transition=self.transition.is_set()and self.transition_kind=="delete",transition_kind=self.transition_kind,
                            new_allocations_blocked_on_missing_sample=True,resources=self.resources(),qdrant_startup_observation=self.qdrant_startup_metadata())
                if self.qdrant_wal_open_tmp_rescan:data["wal_open_tmp_create_scope"]=self.wal_open_tmp_scope_metadata()
                layout=set()
                for f in data["files"]:
                    parts=f["path"].split("/")
                    for token in ("segments","temp_segments","qdrant-temp"):
                        if token in parts and parts.index(token)+1<len(parts):
                            layout.add("/".join(parts[:parts.index(token)+2]))
                capture=False
                if self.plan.get("capture_layout_changes") and self.capture_active and logical is not None:
                    changed=self.last_layout is not None and layout!=self.last_layout
                    peak=logical>(self.capture_peak if self.capture_peak is not None else self.maximum or logical)+8*1048576
                    if changed or peak:
                        self.capture_peak=logical
                        if self.capture_count<self.capture_limit:
                            capture=True;self.capture_count+=1
                        else:self.capture_dropped+=1
                self.last_layout=layout
                data["observed_segment_directories"]=sorted(layout)
                if logical is not None:
                    self.maximum = logical if self.maximum is None else max(self.maximum, logical)
                if allocated is not None:
                    self.maximum_allocated = allocated if self.maximum_allocated is None else max(self.maximum_allocated, allocated)
                self.sample_times.append(data["scan_start_unix_ns"])
                self.sample_seq += 1
                compact = {k: v for k, v in data.items() if k not in ("files", "by_type", "by_root")}
                compact["sequence_id"] = self.sample_seq
                with (self.out / "samples.jsonl").open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(compact, ensure_ascii=False, separators=(",", ":")) + "\n")
                    handle.flush()
                if full or logical is None or capture:
                    self.inventory_seq += 1
                    path = self.out / "inventory" / f"{self.inventory_seq:02d}-{stage}.json"
                    self.save_inventory(path,data)
                    entry = {"stage": stage, "path": path.relative_to(self.out).as_posix(), "sha256": sha(path)}
                    self.result["inventories"].append(entry)
                    self.event("INVENTORY", **entry)
                    if capture:self.event("LAYOUT_CAPTURE",capture_count=self.capture_count,segment_directories=sorted(layout),**entry)
                if logical is None:
                    partial=data.get("partial_logical_bytes")
                    if type(partial)is int:
                        self.maximum_incomplete_partial=partial if self.maximum_incomplete_partial is None else max(self.maximum_incomplete_partial,partial)
                        if partial>=self.guard:
                            observation=dict(stage=stage,partial_observed_file_sum_bytes=partial,early_stop_bytes=self.guard,hard_limit_bytes=HARD_LIMIT,
                                             observed_partial_reaches_hard_limit=partial>=HARD_LIMIT,actual_instantaneous_hard_crossing_proven=False,
                                             note="Non-atomic partial file sum may include old/new paths from different moments; conservative stop, not a complete total or instantaneous lower bound.")
                            self.fail("incomplete_scan_partial_limit_observation",observation)
                            self.event("INCOMPLETE_PARTIAL_LIMIT_STOP",**observation)
                            raise RuntimeError("incomplete scan partial file sum reached the observation limit")
                    details=data.get("scan_error_details",[])
                    disappearing=details and all(e.get("kind")=="disappeared" and e.get("errno")==2 for e in details)
                    transition=self.transition.is_set() and self.transition_kind in ("delete","optimizer") and disappearing
                    kinds=[];retired=[]
                    for item in details:
                        if self.owned_atomicwrite_disappearance([item]):kinds.append("owned_qdrant_atomicwrite")
                        elif self.owned_build_disappearance(item):kinds.append("owned_go_build_temp_churn")
                        elif self.owned_qdrant_startup_disappearance(item):kinds.append("owned_qdrant_startup_temp_cleanup")
                        elif self.owned_wal_open_tmp_zero_disappearance(item,data):kinds.append("owned_observed_wal_zero_tmp")
                        elif self.owned_wal_open_rotation_disappearance(item,data):kinds.append("owned_qdrant_wal_open_rotation")
                        else:
                            role=self.owned_rocksdb_retired_file_kind(item)
                            if role:
                                retired.append(role)
                                kinds.append("owned_rocksdb_wal_rotation"if role=="wal"else"owned_rocksdb_table_retirement"if role=="table"else"owned_rocksdb_retired_file_lifecycle")
                            else:kinds.append(None)
                    known=bool(kinds)and all(kinds)
                    roles=set(retired)
                    retry_kind=("owned_rocksdb_wal_rotation"if roles=={"wal"}else"owned_rocksdb_table_retirement"if roles=={"table"}else"owned_rocksdb_retired_file_lifecycle")if known and roles else"owned_go_build_temp_churn"if known and "owned_go_build_temp_churn"in kinds else"owned_qdrant_atomicwrite"if known else self.transition_kind
                    if known and "owned_qdrant_startup_temp_cleanup"in kinds:retry_kind="owned_qdrant_startup_temp_cleanup"
                    if known and "owned_observed_wal_zero_tmp"in kinds:retry_kind="owned_observed_wal_zero_tmp"
                    if known and "owned_qdrant_wal_open_rotation"in kinds:retry_kind="owned_qdrant_wal_open_rotation"
                    build_only=known and set(kinds)=={"owned_go_build_temp_churn"}
                    if (transition or known)and attempt<8:
                        if retry_started is None:
                            retry_started=time.monotonic()
                        else:
                            retry_scan_seconds+=scan_seconds
                            retry_wall_seconds+=scan_seconds
                        allowed=(True if build_only else
                                 retry_wait_seconds<RETRY_WAIT_LIMIT_SECONDS and retry_wall_seconds<RETRY_WALL_LIMIT_SECONDS)
                        if allowed:
                            self.event("NONATOMIC_SCAN_RETRY",stage=stage,attempt=attempt,scan_errors=details,new_allocations_blocked=True,
                                       retry_kind=retry_kind,matched_disappearance_kinds=sorted(set(k for k in kinds if k)),rocksdb_retired_file_kinds=sorted(roles),
                                       build_observation_label=self.build_observation_label if "owned_go_build_temp_churn"in kinds else None,
                                       retry_scan_limit=RETRY_SCAN_LIMIT,retry_policy_version=RETRY_POLICY_VERSION,
                                       retry_wait_limit_seconds=RETRY_WAIT_LIMIT_SECONDS,retry_wait_used_seconds=retry_wait_seconds,
                                       retry_wall_limit_seconds=RETRY_WALL_LIMIT_SECONDS,retry_wall_used_seconds=retry_wall_seconds,
                                       retry_scan_seconds_used=retry_scan_seconds,retry_wall_scope=RETRY_WALL_SCOPE,
                                       retry_wall_enforced=not build_only,scan_io_excluded_from_wait_budget=True,
                                       monitor_tool_sha256=TOOL_SHA256,
                                       expected_layout=("exact observed empty TMP-OPEN-1.tmp; writer and extra suffix origin unknown"if "owned_observed_wal_zero_tmp"in kinds
                                                        else"matched fixed-version owned transient layout; missing lstat type remains unknown"if known else None),
                                       already_dispatched_server_action_may_continue=True)
                            wait_started=time.monotonic()
                            self.finished.wait(RETRY_WAIT_STEP_SECONDS)
                            waited=time.monotonic()-wait_started
                            retry_wait_seconds+=waited
                            retry_wall_seconds+=waited
                            continue
                    raise RuntimeError("incomplete whole-root logical scan: " + str(data.get("scan_errors")))
                if logical > HARD_LIMIT:
                    self.fail("hard_budget_exceeded", compact)
                elif logical >= self.guard:
                    self.fail("early_stop_threshold", compact)
                return data

    def check(self):
        with self.lock:
            if self.first_failure is not None:
                raise RuntimeError("diagnostic stopped: " + self.first_failure["reason"])

    def start_monitor(self):
        def worker():
            try:
                while not self.finished.wait(self.interval):
                    self.sample("monitor")
                    if self.first_failure:
                        self.event("BUDGET_OR_MONITOR_ABORT", first_failure=self.first_failure)
                        return
            except Exception as exc:
                self.fail("monitor_exception", repr(exc))
                try:
                    self.event("MONITOR_FAILED", error=repr(exc))
                except Exception:
                    # event() has already registered this second failure.
                    return
        self.monitor = threading.Thread(target=worker, name="owned-storage-budget", daemon=True)
        self.monitor.start()

    def action(self, name, delta, callback, *, full=True):
        allowed=("collection_deleted","delete_stable","recreated_deleted","recreated_delete_stable","optimizer_probe_requested","optimizer_probe_stable")
        growth=self.plan.get("watch_optimizer_during_growth")and self.transition_kind=="optimizer"and name.startswith(("points_","stable_","verified_"))
        if self.transition.is_set() and name not in allowed and not name.startswith("probe_payload_index_")and not growth:
            raise RuntimeError("new allocation action refused during deletion measurement recovery")
        sample = self.sample("before_" + name)
        self.check()
        if self.plan.get("native_index_bootstrap") and int(delta)>0:
            available=sample["resources"].get("host_available_physical_bytes")
            free=sample.get("volume_free_bytes")
            if available is None or free is None or available<6*1073741824 or free<2*1073741824:
                self.fail("host_resource_floor",dict(stage=name,host_available_physical_bytes=available,volume_free_bytes=free))
                self.check()
        reserve = int(self.plan.get("finish_reserve_bytes", 64 * 1048576))
        estimate = {"stage": name, "observed_bytes": sample["logical_bytes"], "needed_bytes": int(delta), "reserve_bytes": reserve,
                    "projected_with_reserve_bytes": sample["logical_bytes"] + int(delta) + reserve,
                    "estimate_source": self.plan.get("estimate_source", "matched version mechanism and preceding measured stage")}
        self.event("BUDGET_ESTIMATE", **estimate)
        if estimate["projected_with_reserve_bytes"] > HARD_LIMIT:
            self.fail("action_budget_refused", estimate)
            self.check()
        self.event("STAGE_START", stage=name)
        started = time.monotonic_ns()
        try:
            value = callback()
            data = self.sample(name, full=full)
            self.check()
        except Exception as exc:
            self.fail("stage_failed", {"stage": name, "error": repr(exc)})
            self.event("STAGE_FAILED", stage=name, error=repr(exc), first_failure=self.first_failure)
            raise
        self.result["steps"].append({"stage": name, "elapsed_ms": (time.monotonic_ns() - started) / 1e6, "logical_bytes": data["logical_bytes"]})
        self.event("STAGE_END", stage=name, state="complete")
        return value

    def stop(self, proc, label):
        instance=self.process_instances.get(id(proc))
        if proc.poll() is not None:
            row = {"label": label, "pid": proc.pid, "exit_code": proc.poll(), "exit_observed_unix_ns": time.time_ns(), "forced": False, "method": "already_exited"}
        else:
            self.event("PROCESS_STOP_REQUESTED", pid=proc.pid, label=label)
            forced = False
            method = "CTRL_BREAK_EVENT" if os.name == "nt" else "SIGTERM"
            try:
                proc.send_signal(signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGTERM)
                proc.wait(timeout=10)
            except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
                self.event("PROCESS_STOP_FALLBACK", pid=proc.pid, cause=repr(exc))
                if proc.poll()is not None:method="exit_observed_before_forced_fallback"
                else:
                    original,error=popen_creation_time(proc)
                    current=resource_observation([(label,proc.pid,True)])["processes"][0]
                    expected=None if instance is None else instance["creation_filetime"]
                    proof=dict(pid=proc.pid,registered_creation_filetime=expected,original_handle_creation_filetime=original,
                               current_pid_creation_filetime=current["creation_filetime"],original_handle_error=error,current_pid_error=current["error"])
                    if expected is None or original!=expected or current["creation_filetime"]!=expected:
                        self.refuse_process_cleanup(proc,"process_instance_identity_unconfirmed",proof)
                        self.event("PROCESS_FORCE_REFUSED",**proof)
                        raise RuntimeError("forced termination refused: original process instance cannot be confirmed")
                    if proc.poll()is not None:method="exit_observed_before_forced_fallback"
                    else:
                        forced=True;method="Popen.kill_original_handle"if os.name=="nt"else"Popen.kill_owned_child"
                        self.refuse_process_cleanup(proc,"forced_descendants_unconfirmed",proof)
                        self.event("PROCESS_FORCE_ATTEMPTED",method=method,descendants_unconfirmed=True,**proof)
                        # CPython uses the original process HANDLE on Windows.
                        # Never call taskkill/kill_tree with a potentially reused PID.
                        proc.kill()
                        try:proc.wait(timeout=5)
                        except subprocess.TimeoutExpired:self.fail("process_exit_unconfirmed", {"pid": proc.pid})
            row = {"label": label, "pid": proc.pid, "exit_code": proc.poll(), "exit_observed_unix_ns": time.time_ns(), "forced": forced, "method": method,
                   "graceful_exit_confirmed": not forced and proc.poll() == 0,"descendants_unconfirmed":bool(getattr(proc,"_l3_cleanup_blocked",None))}
        if instance:row["creation_filetime"]=instance["creation_filetime"]
        self.result["processes"].append(row)
        self.event("PROCESS_EXIT_OBSERVED", **row)
        return row

    def request(self, method, route, body=None):
        self.check()
        key=method+" "+route;self.http_counts[key]=self.http_counts.get(key,0)+1
        response = requests.request(method, self.url + route, json=body, timeout=30)
        response.raise_for_status()
        return response.json()

    def get_info(self, tag):
        info = self.request("GET", "/collections/" + self.collection)
        self.save(self.out / (tag + "-collection.json"), info)
        return info["result"]

    def verify_full_payload(self,count,tag):
        import full_payload as F
        info=self.get_info(tag)
        if info.get("points_count")!=count:raise RuntimeError("full payload point count mismatch")
        expected_iter=iter(F.iter_points(self.full_source,count));seen=set();samples=[];max_error=0.0
        actual_hashes={key:hashlib.sha256()for key in("ids","payloads","points","source_mapping")}
        pages=0
        def page(data):
            nonlocal pages
            pages+=1;self.event("SCROLL_PAGE",stage=tag,page=pages,**data)
        def verified():
            nonlocal max_error
            for point in self.api.iter_points(self.url,self.collection,vector=True,on_page=page):
                self.check()
                expected=next(expected_iter,None)
                identity=point.get("id")
                if expected is None or type(identity)is not int or identity in seen or identity!=expected["id"]:
                    raise RuntimeError("full payload ID uniqueness/order/count mismatch")
                seen.add(identity)
                if point.get("payload")!=expected["payload"]:raise RuntimeError("full native payload differs from frozen source replica")
                vector=point.get("vector")
                if not isinstance(vector,list)or len(vector)!=512 or not all(type(v)in(int,float)and math.isfinite(v)for v in vector):
                    raise RuntimeError("recovered vector is missing, nonfinite or has wrong dimension")
                error=max(abs(a-b)for a,b in zip(vector,expected["vector"]))
                if error>VECTOR_TOLERANCE:raise RuntimeError("recovered vector exceeds frozen 2e-6 tolerance")
                max_error=max(max_error,error)
                values={"ids":identity,"payloads":{"id":identity,"payload":point["payload"]},"points":point,
                        "source_mapping":{"id":identity,"source_id":point["payload"]["storage_source_id"],"replica_ordinal":point["payload"]["storage_replica_ordinal"]}}
                for key,value in values.items():actual_hashes[key].update(F.canonical_bytes(value)+b"\n")
                if len(samples)<4:samples.append(point)
                yield point
            if next(expected_iter,None)is not None or len(seen)!=count:raise RuntimeError("full payload scroll ended before all expected IDs")
        actual_stats=F.payload_statistics(verified())
        expected_stats=F.payload_statistics(F.iter_points(self.full_source,count))
        expected_hashes=F.stream_fingerprints(F.iter_points(self.full_source,count))
        if actual_stats!=expected_stats:raise RuntimeError("full native payload byte distribution differs from expected")
        for key in("ids","payloads"):
            if actual_hashes[key].hexdigest()!=expected_hashes[key+"_sha256"]:raise RuntimeError("full payload fingerprint mismatch")
        if tag=="after_restart"and self.plan.get("index_probe"):
            schema=info.get("payload_schema",{});indexed=info.get("indexed_vectors_count")
            if type(indexed)is not int or indexed<=0 or any(schema.get(k,{}).get("data_type")!=v for k,v in self.plan["index_probe"].get("payload_indexes",{}).items()):
                raise RuntimeError("recovered native payload index state is missing")
        report={"expected_count":count,"actual_count":len(seen),"unique_id_count":len(seen),"all_points_compared":True,
                "payloads_equal":True,"max_vector_absolute_error":max_error,"tolerance":VECTOR_TOLERANCE,
                "expected_fingerprints":expected_hashes,"actual_fingerprints":{key+"_sha256":value.hexdigest()for key,value in actual_hashes.items()},
                "expected_distribution":expected_stats,"actual_distribution":actual_stats,"scroll_pages":pages,
                "sample_vectors":samples,"index_state":{"segments_count":info.get("segments_count"),"indexed_vectors_count":info.get("indexed_vectors_count"),"payload_schema":info.get("payload_schema")},
                "canonical_note":"Ascending integer replica IDs; sorted-key compact UTF-8 canonical JSON plus LF per record. Raw-vector hashes are evidence; every numeric vector is checked within the frozen tolerance."}
        self.save(self.out/("recovery.json"if tag=="after_restart"else tag+"-verification.json"),report)
        return report

    def write_full_level(self,count,previous):
        import full_payload as F
        if type(count)is not int or count<=previous:raise ValueError("point counts must be strictly increasing integers")
        expected_hashes=F.stream_fingerprints(F.iter_points(self.full_source,count))
        distribution=F.payload_statistics(F.iter_points(self.full_source,count))
        frozen=self.expected_inputs.get(count)
        if frozen and (frozen["fingerprints"]!=expected_hashes or frozen["distribution"]!=distribution):
            raise RuntimeError("native input differs from independently frozen expected manifest")
        manifest={"point_count":count,"previous_count":previous,"new_points":count-previous,"overwrite_updates":0,
                  "source_sha256":self.result["seed_sha256"],"fingerprints":expected_hashes,"distribution":distribution,
                  "mapping":{"source_ids":[str(p["id"])for p in self.full_source["points"]],
                             "rule":"id=i+1; source=i modulo 4; replica ordinal=i floor-divided by 4; no business payload field modified"}}
        self.save(self.out/f"input-{count}.json",manifest)
        batch_size=self.plan.get("write_batch_size",128)
        for index,batch in enumerate(F.iter_batches(self.full_source,count,start=previous,batch_size=batch_size),1):
            row={"target_count":count,"batch_index":index,"start_id":batch[0]["id"],"end_id":batch[-1]["id"],
                 "fingerprints":F.stream_fingerprints(batch),"payload_utf8_bytes":F.payload_statistics(batch)["payload_utf8_bytes"]}
            with (self.out/"input-batches.jsonl").open("a",encoding="utf-8")as handle:
                handle.write(json.dumps(row,ensure_ascii=False,separators=(",",":"))+"\n");handle.flush()
            self.event("BATCH_INPUT_FROZEN",target_count=count,batch_index=index,start_id=row["start_id"],end_id=row["end_id"],points_sha256=row["fingerprints"]["points_sha256"])
            self.result["upsert_points_attempted"]=self.result.get("upsert_points_attempted",0)+len(batch)
            self.action(f"points_{count}_batch_{index}",self.plan["estimates"]["write"],
                        lambda batch=batch:self.request("PUT",f"/collections/{self.collection}/points?wait=true",{"points":batch}),full=False)
            self.result["upsert_points_confirmed"]=self.result.get("upsert_points_confirmed",0)+len(batch)
        self.sample(f"points_{count}",full=True)

    def settle(self, tag, *, require_index=False, payload_indexes=None):
        flush = float(self.plan.get("flush_observation_seconds", 6))
        deadline, started = time.monotonic() + max(flush + 5, 15), time.monotonic()
        prior, stable = None, 0
        while time.monotonic() < deadline:
            info = self.get_info(tag)
            state = (info.get("status"), info.get("optimizer_status"), info.get("points_count"), info.get("segments_count"))
            stable = stable + 1 if state == prior else 0
            prior = state
            self.event("COLLECTION_STATE", stage=tag, status=state[0], optimizer_status=state[1], points_count=state[2], segments_count=state[3])
            self.check()
            indexed_count=info.get("indexed_vectors_count")
            indexed=not require_index or isinstance(indexed_count,int) and indexed_count>0
            schema=info.get("payload_schema",{})
            payload_ready=all(schema.get(field,{}).get("data_type")==kind for field,kind in (payload_indexes or {}).items())
            if state[0] == "green" and state[1] == "ok" and stable >= 2 and time.monotonic() - started >= flush and indexed and payload_ready:
                return info
            self.finished.wait(.25)
        raise RuntimeError("collection did not reach the declared flush/stable observation window")

    def settle_deleted(self):
        """DELETE renames into .deleted before asynchronous removal completes."""
        deadline=time.monotonic()+15
        stable=0
        storage=self.out/"runtime"/"qdrant-storage"
        while time.monotonic()<deadline:
            self.check()
            # The preceding full-root inventory checks directory reparse points;
            # repeat that check before this asynchronous-delete observation.
            self.sample("delete_observation")
            entries=[p for p in storage.rglob("*") if p.is_file() and
                     (".deleted" in p.relative_to(storage).parts or self.collection in p.relative_to(storage).parts)]
            stable=stable+1 if not entries else 0
            self.event("DELETE_RESIDUAL_STATE",remaining_file_count=len(entries))
            if stable>=3:return
            self.finished.wait(.25)
        raise RuntimeError("deleted collection or .deleted files still present after bounded observation")

    def recover(self, expected):
        if self.full_source is not None:return self.verify_full_payload(expected,"after_restart")
        info = self.get_info("after_restart")
        actual = self.api.points(self.url, self.collection, vector=True)
        indexed = {int(p["id"]): p for p in actual}
        if info.get("points_count") != len(expected) or len(indexed) != len(expected):
            raise RuntimeError("recovered point count mismatch")
        max_error = 0.0
        for point in expected:
            found = indexed.get(point["id"])
            if found is None or found["payload"] != point["payload"] or len(found["vector"]) != len(point["vector"]):
                raise RuntimeError("recovered point identity/payload/dimension mismatch")
            if not all(type(v)in(int,float)and math.isfinite(v)for v in found["vector"]):raise RuntimeError("recovered vector is nonfinite")
            max_error = max(max_error, max(abs(a-b) for a,b in zip(found["vector"], point["vector"])))
        if max_error > 2e-6:
            raise RuntimeError("recovered vector exceeds floating point tolerance")
        canonical=lambda points:json.dumps(sorted(points,key=lambda p:int(p["id"])),sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode("utf-8")
        payload_ids=lambda points:[{"id":p["id"],"payload":p["payload"]}for p in points]
        self.save(self.out / "recovery.json", {"expected_count": len(expected), "actual_count": len(actual), "payloads_equal": True,
                                                     "max_vector_absolute_error": max_error, "tolerance": 2e-6,
                                                     "all_points_compared":True,
                                                     "expected_points_canonical_sha256":hashlib.sha256(canonical(expected)).hexdigest(),
                                                     "actual_points_canonical_sha256":hashlib.sha256(canonical(actual)).hexdigest(),
                                                     "expected_payload_ids_sha256":hashlib.sha256(canonical(payload_ids(expected))).hexdigest(),
                                                     "actual_payload_ids_sha256":hashlib.sha256(canonical(payload_ids(actual))).hexdigest(),
                                                     "canonical_note":"Points sorted by integer ID, JSON sort_keys, UTF-8, compact separators. Raw-vector hashes may differ because server normalizes/stores float32; every vector is separately compared within tolerance.",
                                                     "sample_vectors": actual[:4]})

    def run(self):
        self.out.mkdir()
        (self.out / "inventory").mkdir()
        owned_target(self.root, self.out)
        runtime = self.out / "runtime"
        runtime.mkdir()
        self.save(runtime / MARKER, self.owner)
        plan_path = self.out / "frozen-plan.json"
        self.save(plan_path, self.plan)
        seed_path = pathlib.Path(self.plan["seed_path"])
        if self.plan.get("seed_sha256") and sha(seed_path)!=self.plan["seed_sha256"]:
            raise RuntimeError("real seed file hash differs from frozen plan")
        if self.plan.get("source_mode")=="native_full_payload":
            import full_payload as F
            seed_data=F.load_verified_source(seed_path,self.plan["seed_sha256"],required_identity_version="v2"if self.plan.get("native_index_bootstrap")else None)
            self.full_source=seed_data
        else:seed_data = json.loads(seed_path.read_text(encoding="utf-8"))
        seeds = seed_data["points"]
        if len(seeds) != 4 or any(len(p["vector"]) != 512 or not any(p["vector"]) for p in seeds):
            raise ValueError("exactly four nonzero 512-dimensional real seed vectors required")
        if not seed_data.get("provenance"):
            raise ValueError("real-vector provenance is required")
        self.collection = self.plan["collection"]
        if not self.collection.isascii() or not self.collection.isalnum() or len(self.collection) > 16:
            raise ValueError("short ASCII collection identifier required")
        binary = self.api.H.qdrant_binary()
        if sha(binary) != self.plan["qdrant_sha256"]:
            raise RuntimeError("Qdrant binary hash differs from frozen plan")
        self.result.update(plan_sha256=sha(plan_path), seed_sha256=sha(seed_path), binary_sha256=sha(binary), seed_provenance=seed_data["provenance"])
        self.expected_inputs={}
        if self.full_source is not None:
            self.result.update(source_mode="native_full_payload",full_payload_builder_sha256=sha(pathlib.Path(F.__file__)))
            expected_path=self.plan.get("expected_inputs_path")
            if expected_path:
                if sha(expected_path)!=self.plan.get("expected_inputs_sha256"):raise RuntimeError("expected native input manifest hash differs")
                expected_data=json.loads(pathlib.Path(expected_path).read_text(encoding="utf-8"))
                if expected_data["source_sha256"]!=self.plan["seed_sha256"] or expected_data["vector_tolerance"]!=VECTOR_TOLERANCE:
                    raise RuntimeError("expected native input source/tolerance differs")
                self.expected_inputs={row["point_count"]:row for row in expected_data["levels"]}
        cfg = copy.deepcopy(self.plan["configuration"])
        for key, name in zip(("storage_path", "temp_path", "snapshots_path"), DATA_DIRS):
            cfg.setdefault("storage", {})[key] = str(runtime / name)
        ports = self.api.H.PortMap(int(self.plan["http_port"]))
        ports.qdrant_grpc = int(self.plan["grpc_port"])
        ports.check_free()
        cfg.setdefault("service", {}).update(host="127.0.0.1", http_port=ports.qdrant_http, grpc_port=ports.qdrant_grpc)
        config_path = runtime / "qdrant.yaml"
        config_path.write_text(yaml.safe_dump(cfg), encoding="utf-8")
        self.result["configuration_sha256"] = sha(config_path)
        group = self.api.H.ProcessGroup(runtime / "logs")
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("QDRANT") and k.upper() != "RUN_MODE"}
        env["RUN_MODE"]="development"
        temp=owned_target(self.root,self.root/"temp"/(self.plan["group"]+"-python"));temp.mkdir(parents=True,exist_ok=True)
        env.update(TEMP=str(temp),TMP=str(temp),TMPDIR=str(temp))
        self.result["child_temporary_environment"]={key:env[key]for key in("TEMP","TMP","TMPDIR")}
        self.result["removed_environment_names"] = sorted(k for k in os.environ if k.upper().startswith("QDRANT") or k.upper() == "RUN_MODE")
        self.result["effective_run_mode"]="development"
        self.result["historical_environment_complete"] = False
        self.url = f"http://127.0.0.1:{ports.qdrant_http}"
        self.result["ports"] = [ports.qdrant_http, ports.qdrant_grpc]
        self.result["collection"] = self.collection
        proc = None
        failure = None
        try:
            self.sample("empty", full=True)
            self.check()
            self.start_monitor()
            def start(label):
                started = time.monotonic_ns()
                child=None
                try:
                    with self.lock:
                        target=self.prepare_qdrant_startup()
                        child=group.spawn(label,[str(binary),"--config-path",str(config_path)],cwd=runtime,env=env)
                        self.register_process(label,child)
                        self.arm_qdrant_startup(label,child,target)
                        self.event("PROCESS_STARTED",label=label,pid=child.pid,binary_sha256=sha(binary))
                    self.api.H.wait_http(self.url+"/readyz",timeout=30)
                    with self.lock:
                        self.event("PROCESS_READY",label=label,pid=child.pid,elapsed_ms=(time.monotonic_ns()-started)/1e6)
                        self.disarm_qdrant_startup(child)
                    return child
                finally:
                    if child is not None:self.disarm_qdrant_startup(child)
            proc = self.action("ready_no_collection", self.plan["estimates"]["startup"], lambda: start("qdrant-1"))
            self.save(self.out / "telemetry.json", self.request("GET", "/telemetry?details_level=3"))
            route = "/collections/" + self.collection
            body = self.plan["collection_request"]
            self.action("collection_created", self.plan["estimates"]["create"], lambda: self.request("PUT", route, body))
            self.get_info("created")
            self.bootstrap_native_indexes("initial")
            expected = []
            for count in self.plan.get("point_counts", [4,16,64,256]):
                if self.full_source is not None:
                    previous=expected if type(expected)is int else 0
                    watching=self.plan.get("watch_optimizer_during_growth",False)
                    if watching:self.capture_active=True;self.transition_kind="optimizer";self.transition.set()
                    try:
                        self.write_full_level(count,previous)
                        if count==4:
                            for field,kind in self.plan.get("payload_indexes",{}).items():
                                self.action("probe_payload_index_"+field,self.plan["estimates"]["index"],
                                            lambda field=field,kind=kind:self.request("PUT",route+"/index?wait=true",{"field_name":field,"field_schema":kind}))
                        self.action(f"stable_{count}",self.plan["estimates"]["settle"],lambda count=count:self.settle(f"stable_{count}"))
                        self.action(f"verified_{count}",0,lambda count=count:self.verify_full_payload(count,f"points_{count}"),full=False)
                        if self.plan.get("native_index_bootstrap"):
                            self.verify_native_indexes(count,"points_"+str(count))
                    finally:
                        if watching:self.capture_active=False;self.transition.clear();self.transition_kind=None
                    expected=count
                    continue
                new = []
                for i in range(len(expected), count):
                    source = seeds[i % 4]
                    payload = copy.deepcopy(source["payload"])
                    payload.update(storage_source_id=str(source["id"]), storage_replica_ordinal=i//4)
                    new.append({"id": i+1, "vector": source["vector"], "payload": payload})
                if not new:
                    raise ValueError("point counts must be strictly increasing")
                batch_size=int(self.plan.get("write_batch_size",len(new)))
                if batch_size<=0:raise ValueError("write_batch_size must be positive")
                batches=[new[offset:offset+batch_size]for offset in range(0,len(new),batch_size)]
                if len(batches)==1:
                    self.action(f"points_{count}", self.plan["estimates"]["write"], lambda: self.request("PUT", route+"/points?wait=true", {"points": new}))
                else:
                    for index,batch in enumerate(batches,1):
                        self.action(f"points_{count}_batch_{index}",self.plan["estimates"]["write"],
                                    lambda batch=batch:self.request("PUT",route+"/points?wait=true",{"points":batch}),full=False)
                    self.sample(f"points_{count}",full=True)
                expected.extend(new)
                self.get_info(f"points_{count}")
                if count == 4:
                    for field, kind in self.plan.get("payload_indexes", {}).items():
                        self.action("payload_index_" + field, self.plan["estimates"]["index"],
                                    lambda field=field,kind=kind: self.request("PUT", route+"/index?wait=true", {"field_name": field, "field_schema": kind}))
                self.action(f"stable_{count}", self.plan["estimates"]["settle"], lambda count=count: self.settle(f"stable_{count}"))
            probe=self.plan.get("index_probe")
            if probe:
                self.capture_active=True;self.transition_kind="optimizer";self.transition.set()
                try:
                    self.event("OPTIMIZER_TRANSITION_START",new_allocations_blocked_during_rescan=True)
                    self.action("optimizer_probe_requested",self.plan["estimates"]["index"],
                                lambda:self.request("PATCH",route,{"optimizers_config":{"indexing_threshold":probe["indexing_threshold"]}}))
                    for field,kind in probe.get("payload_indexes",{}).items():
                        self.action("probe_payload_index_"+field,self.plan["estimates"]["index"],
                                    lambda field=field,kind=kind:self.request("PUT",route+"/index?wait=true",{"field_name":field,"field_schema":kind}))
                    indexed=self.action("optimizer_probe_stable",self.plan["estimates"]["index"],
                                        lambda:self.settle("indexed",require_index=True,payload_indexes=probe.get("payload_indexes",{})))
                    self.result["index_probe"]={"request":probe,"indexed_vectors_count":indexed["indexed_vectors_count"],"payload_schema":indexed["payload_schema"]}
                finally:
                    self.capture_active=False;self.transition.clear();self.transition_kind=None
            self.stop(proc, "qdrant-1")
            self.sample("stopped", full=True)
            self.check()
            proc = self.action("restart_ready", self.plan["estimates"]["restart"], lambda: start("qdrant-2"))
            self.action("recovered", self.plan["estimates"]["settle"], lambda: self.recover(expected))
            if self.plan.get("native_index_bootstrap"):self.verify_native_indexes(expected,"recovered")
            self.transition_kind="delete";self.transition.set()
            try:
                self.event("DELETE_TRANSITION_START",new_allocations_blocked=True)
                self.action("collection_deleted", self.plan["estimates"]["delete"], lambda: self.request("DELETE", route))
                self.save(self.out / "after-delete-collections.json", self.request("GET", "/collections"))
                self.action("delete_stable", 0, self.settle_deleted)
            finally:
                self.transition.clear();self.transition_kind=None
            self.action("collection_recreated", self.plan["estimates"]["create"], lambda: self.request("PUT", route, body))
            self.get_info("recreated")
            self.bootstrap_native_indexes("recreated")
            self.transition_kind="delete";self.transition.set()
            try:
                self.event("DELETE_TRANSITION_START",new_allocations_blocked=True)
                self.action("recreated_deleted", self.plan["estimates"]["delete"], lambda: self.request("DELETE", route))
                self.action("recreated_delete_stable", 0, self.settle_deleted)
            finally:
                self.transition.clear();self.transition_kind=None
            self.result["required_stages_complete"] = True
        except BaseException as exc:
            failure = exc
            self.fail("diagnostic_exception", repr(exc))
        finally:
            for label, child in reversed(self.procs):
                if child.poll() is not None:
                    continue
                try:
                    self.stop(child, label)
                except BaseException as exc:
                    self.fail("final_stop_failed", repr(exc))
            self.finished.set()
            if self.monitor:
                self.monitor.join(timeout=10)
                if self.monitor.is_alive():
                    self.fail("monitor_exit_unconfirmed")
            try:
                self.sample("final_stopped", full=True)
                self.event("CLEANUP_REQUESTED")
                self.assert_cleanup_safe()
                self.result["cleanup"] = cleanup_owned(self.root, runtime, self.owner, self.procs)
                self.event("CLEANUP_COMPLETED", **self.result["cleanup"])
                self.sample("after_cleanup", full=True)
            except BaseException as exc:
                self.fail("cleanup_or_final_inventory_failed", repr(exc))
            self.result.update(first_failure=self.first_failure, observed_max_logical_bytes=self.maximum,
                               observed_max_allocated_bytes=self.maximum_allocated, sample_count=len(self.sample_times),
                               observed_max_incomplete_nonatomic_file_sum_bytes=self.maximum_incomplete_partial,
                               max_observed_sample_gap_seconds=max(((b-a)/1e9 for a,b in zip(self.sample_times,self.sample_times[1:])),default=None),
                               layout_capture_count=self.capture_count,layout_capture_dropped=self.capture_dropped,
                               http_request_counts=self.http_counts,business_requests=0,
                               measurement_note="Non-atomic samples do not guarantee transient peak. AllocationSize excludes directory/MFT. Volume free deltas include other activity.")
            self.result["admitted"] = self.result["required_stages_complete"] and self.first_failure is None
            self.result["outcome"] = "complete" if self.result["admitted"] else "failed"
            try:
                self.event("DIAGNOSTIC_FINAL", admitted=self.result["admitted"], first_failure=self.first_failure)
            except BaseException:
                self.result.update(admitted=False, outcome="failed", first_failure=self.first_failure)
            self.save(self.out / "summary.json", self.result)
        if failure is not None:
            raise failure
        if not self.result["admitted"]:
            raise RuntimeError("storage diagnostic failed: " + str(self.first_failure))
        return self.result


def run(api, root, out, plan):
    owned_target(root, out)
    try:
        return Diagnostic(api, root, out, plan).run()
    except BaseException as exc:
        # Preparation errors also retain a failed result, without replacing a
        # richer stage/monitor failure already finalized by Diagnostic.run().
        target=pathlib.Path(out)/"summary.json"
        if pathlib.Path(out).exists() and not target.exists():
            api.save(target,{"schema":"l3_storage_diagnostic_v1","group":plan.get("group"),"admitted":False,
                             "outcome":"failed","required_stages_complete":False,
                             "first_failure":{"reason":"preparation_failed","detail":repr(exc),"unix_ns":time.time_ns()}})
        raise
