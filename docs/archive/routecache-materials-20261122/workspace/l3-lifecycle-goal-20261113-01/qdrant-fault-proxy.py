"""Owned functional fixture: one committed PUT masked as503, recovery blocked."""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import time

import httpx

parser=argparse.ArgumentParser()
parser.add_argument('--port',type=int,required=True)
parser.add_argument('--upstream',required=True)
parser.add_argument('--collection',required=True)
parser.add_argument('--owner',required=True)
parser.add_argument('--audit',required=True)
args=parser.parse_args()
lock=threading.Lock()
state=dict(armed=False,block_recovery=False,after_commit_failures=0,blocked_recoveries=0,forwarded=0,active=0)
audit=open(args.audit,'x',encoding='utf-8')
client=httpx.Client(trust_env=False,timeout=2,limits=httpx.Limits(max_connections=16,max_keepalive_connections=8))
prefix=f'/collections/{args.collection}/points'

class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(self,*unused):pass
    def reply(self,status,data,kind='application/json'):
        self.send_response(status);self.send_header('Content-Type',kind)
        self.send_header('Content-Length',str(len(data)));self.end_headers()
        self.wfile.write(data);self.wfile.flush()
    def handle_request(self):
        length=int(self.headers.get('Content-Length','0'))
        if not 0<=length<=8*1024*1024:self.reply(413,b'{}');return
        body=self.rfile.read(length)
        if self.path in ('/health','/status') and self.command=='GET':
            with lock:response=json.dumps(state).encode()
            self.reply(200,response);return
        if self.path=='/control' and self.command=='POST':
            update=json.loads(body)
            assert set(update)<= {'armed','block_recovery'} and all(type(v) is bool for v in update.values())
            with lock:state.update(update);response=json.dumps(state).encode()
            self.reply(200,response);return
        payload=json.loads(body) if body else {}
        must=payload.get('filter',{}).get('must',[])
        owned_scroll=self.command=='POST' and self.path.split('?')[0]==prefix+'/scroll' and any(
            item.get('key')=='lifecycle_owner' and item.get('match',{}).get('value')==args.owner for item in must)
        owned_put=self.command=='PUT' and self.path.split('?')[0]==prefix and any(
            p.get('payload',{}).get('lifecycle_owner')==args.owner for p in payload.get('points',[]))
        with lock:
            state['active']+=1
            blocked=bool(state['block_recovery'] and owned_scroll)
            inject=bool(state['armed'] and owned_put)
            if inject:state['armed']=False
        record=dict(method=self.command,path=self.path,body_bytes=len(body),body_sha256=hashlib.sha256(body).hexdigest())
        try:
            if blocked:
                with lock:state['blocked_recoveries']+=1
                record.update(action='blocked_recovery',backend_status=None,returned_status=503)
                self.reply(503,b'{"status":{"error":"injected recovery block"}}')
            else:
                response=client.request(self.command,args.upstream+self.path,content=body,
                    headers={'Content-Type':self.headers.get('Content-Type','application/json')})
                with lock:state['forwarded']+=1
                record['backend_status']=response.status_code
                if inject and response.status_code==200:
                    with lock:state['after_commit_failures']+=1
                    record.update(action='committed_put_masked',returned_status=503)
                    self.reply(503,b'{"status":{"error":"injected after-commit failure"}}')
                else:
                    record.update(action='forwarded',returned_status=response.status_code)
                    self.reply(response.status_code,response.content,response.headers.get('Content-Type','application/json'))
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):record['client_closed']=True
        except httpx.HTTPError as error:
            record.update(action='unexpected_proxy_error',error_type=type(error).__name__,returned_status=502)
            self.reply(502,b'{"status":{"error":"proxy transport failure"}}')
        finally:
            with lock:
                state['active']-=1
                audit.write(json.dumps(record)+'\n');audit.flush()
    do_GET=do_POST=do_PUT=do_DELETE=do_PATCH=handle_request

server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
server.daemon_threads=True
try:server.serve_forever()
except KeyboardInterrupt:pass
finally:
    server.server_close()
    end=time.monotonic()+2
    while time.monotonic()<end:
        with lock:active=state['active']
        if not active:break
        time.sleep(.01)
    client.close()
    with lock:audit.close()
    if active:raise RuntimeError('fault proxy did not drain')
