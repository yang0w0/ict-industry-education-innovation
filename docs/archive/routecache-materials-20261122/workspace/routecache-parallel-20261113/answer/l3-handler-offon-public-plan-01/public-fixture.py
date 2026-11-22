"""Future controlled public HTTP fixture. Qdrant-shaped Mock, NOT real Qdrant.

Default command is offline inspect. serve requires a new exact external grant,
owned-launcher claim and Job. No sockets or threads are created on import.
"""
from pathlib import Path
import argparse
import base64
import hashlib
import json
import time
from execution_guard import ROOT,read,inspect,check,require,add_grant_arguments

def serve(a):
    grant,claim=check(a.grant,a.grant_sha256,a.claim,'fixture',a.arm)
    from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
    import threading
    from urllib.parse import urlsplit
    cfg=read(ROOT/'FULL-CFG-TEMPLATE.json');points={};lock=threading.RLock();stop=threading.Event()
    out=Path(claim['run_root'])/a.arm/'fixture';out.mkdir(parents=True,exist_ok=False)
    log=out/'events.jsonl';collection=cfg['cache']['l3']['vector_store']['collection']
    prefix='/collections/'+collection
    def write(event):
        raw=(json.dumps(dict(at_unix=time.time(),**event),ensure_ascii=False)+'\n').encode()
        with lock:
            require((log.stat().st_size if log.exists() else 0)+len(raw)<=2*1024*1024,'fixture log cap')
            with log.open('ab') as f:f.write(raw)
    def match(p,flt):
        require(set(flt).issubset({'must'}),'unsupported mock filter')
        for term in flt.get('must',[]):
            if set(term)=={'has_id'}:
                if p['id'] not in term['has_id']:return False
            elif set(term)=={'key','match'} and set(term['match'])=={'value'}:
                if p['payload'].get(term['key'])!=term['match']['value']:return False
            else:raise RuntimeError('unsupported filter condition')
        return True
    def projected(p,fields):
        out=dict(p)
        if isinstance(fields,dict):
            payload=p['payload']
            if set(fields)=={'include'}:payload={k:v for k,v in payload.items() if k in fields['include']}
            elif set(fields)=={'exclude'}:payload={k:v for k,v in payload.items() if k not in fields['exclude']}
            else:raise RuntimeError('unsupported with_payload')
            out['payload']=payload
        return out
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def send(self,body,code=200,ctype='application/json'):
            if not isinstance(body,bytes):body=json.dumps(body,ensure_ascii=False,separators=(',',':')).encode()
            self.send_response(code);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
        def handle_request(self):
            try:
                check(a.grant,a.grant_sha256,a.claim,'fixture',a.arm)
                self.connection.settimeout(5)
                size=int(self.headers.get('Content-Length','0'));require(0<=size<=1024*1024,'body cap')
                raw=self.rfile.read(size);d=json.loads(raw) if raw else {};path=urlsplit(self.path).path
                event={'role':self.server.role,'method':self.command,'path':path,'body_sha256':hashlib.sha256(raw).hexdigest(),
                    'actual_request_id_header':self.headers.get('X-Request-Id')}
                if self.command=='GET' and path in ('/health','/healthz','/readyz'):
                    write(event);return self.send({'ok':True})
                if self.command=='GET' and path=='/metrics':
                    write(event);return self.send(b'vllm:num_requests_running 0\nvllm:num_requests_waiting 0\n',ctype='text/plain')
                if self.server.role=='origin' and self.command=='POST' and path=='/v1/chat/completions':
                    phase=next((p for p in ('seed','probe') if d==read(ROOT/'requests'/f'{p}.json')),None)
                    require(phase is not None,'origin accepts only the fixed public request')
                    body=(ROOT/'responses'/f'origin-{phase}.json').read_bytes()
                    write(dict(event,phase=phase,response_body_sha256=hashlib.sha256(body).hexdigest()))
                    return self.send(body)
                if self.server.role=='helpers' and self.command=='POST' and path=='/embed':
                    write(event);return self.send({'data':[{'embedding':[1,0,0]}]})
                if self.server.role=='helpers' and self.command=='POST' and path=='/rerank':
                    docs=d.get('documents');require(isinstance(docs,list) and len(docs)<=1,'rerank fixture is one-profile only')
                    write(event);return self.send({'results':[{'index':i,'relevance_score':4.0} for i in range(len(docs))]})
                if self.server.role=='qdrant_mock' and path.startswith(prefix):
                    suffix=path[len(prefix):]
                    with lock:
                        if self.command=='GET' and suffix=='':
                            result={'config':{'params':{'vectors':{'size':3,'distance':'Cosine'}}},'points_count':len(points)}
                        elif self.command=='PUT' and suffix=='/points':
                            require(isinstance(d.get('points'),list) and len(d['points'])==1,'one-point upsert only')
                            point=d['points'][0]
                            require(point['vector']==[1,0,0] and point['payload'].get('entry_kind')=='routecache_semantic','invalid public point')
                            require(not points or point['id'] in points,'second source fact refused')
                            points[point['id']]=point;result={'status':'completed'}
                        elif self.command=='POST' and suffix in ('/points/query','/points/scroll'):
                            chosen=[projected(p,d.get('with_payload',True)) for p in points.values() if match(p,d.get('filter',{}))]
                            chosen=chosen[:int(d.get('limit',1))]
                            if suffix.endswith('query'):
                                require(d.get('query')==[1,0,0],'mock supports only fixed public vector')
                                chosen=[dict(p,score=1.0) for p in chosen]
                            result={'points':chosen}
                            if suffix.endswith('scroll'):result['next_page_offset']=None
                        elif self.command=='POST' and suffix=='/points/delete':
                            points.clear();result={'status':'completed'}
                        else:raise RuntimeError('unsupported Qdrant mock operation')
                        write(dict(event,point_count=len(points)));return self.send({'result':result,'status':'ok'})
                write(dict(event,error='unsupported_route'));return self.send({'error':'unsupported fixture route'},404)
            except Exception as e:
                write({'role':self.server.role,'failure':str(e)})
                self.send({'error':str(e)},503)
        do_GET=handle_request
        do_POST=handle_request
        do_PUT=handle_request
    roles=[('origin',cfg['models'][0]['endpoints'][0]['url']),('helpers',cfg['cache']['l3']['embedding']['endpoint']),
        ('qdrant_mock',cfg['cache']['l3']['vector_store']['address'])]
    servers=[];threads=[]
    try:
        for role,url in roles:
            addr=urlsplit(url);require(addr.hostname=='127.0.0.1','nonloopback refused')
            server=ThreadingHTTPServer(('127.0.0.1',addr.port),Handler);server.daemon_threads=True;server.role=role;servers.append(server)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();threads.append(thread)
        write({'state':'MOCK_FIXTURE_LISTENING','claim':str(a.claim),'real_Qdrant_or_model':False})
        while not (out/'STOP').exists():
            check(a.grant,a.grant_sha256,a.claim,'fixture',a.arm)
            time.sleep(.1)
        write({'state':'STOP_FILE_OBSERVED'})
    finally:
        for server in servers:server.shutdown();server.server_close()
        for thread in threads:thread.join(timeout=2)
        (out/'TERMINAL.json').write_text(json.dumps({'fixture_server_threads_alive':[t.is_alive() for t in threads],
            'at_unix':time.time(),'parent_must_verify_actual_process_exit':True})+'\n',encoding='utf-8')

def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='command')
    sub.add_parser('inspect');s=sub.add_parser('serve');add_grant_arguments(s);s.add_argument('--arm',choices=['01-OFF','02-ON','03-ON','04-OFF'],required=True)
    a=p.parse_args()
    if a.command in (None,'inspect'):print(json.dumps(inspect()));return
    serve(a)
if __name__=='__main__':main()
