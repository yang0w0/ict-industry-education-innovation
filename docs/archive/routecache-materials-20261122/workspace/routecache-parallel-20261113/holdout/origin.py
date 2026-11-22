"""Closed synthetic origin. Full messages are keyed, GT never enters the candidate/judge."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import time
from common import digest, encode
from runner import dataset

def main():
    p=argparse.ArgumentParser();p.add_argument('--port',required=True,type=int);p.add_argument('--audit',required=True)
    p.add_argument('--delay-ms',type=int,default=400,help='Synthetic functional delay; never a performance workload')
    args=p.parse_args();inputs,seeds,gold,mapping=dataset();index={}
    for r in inputs+seeds:
        key=digest(dict(model=r['request']['model'],messages=r['request']['messages']))
        answer=gold[r['id']]['answer']
        if key in index and index[key]!=answer: raise ValueError('oracle key conflict')
        index[key]=answer
    audit=open(args.audit,'xb'); lock=threading.Lock();counts=dict(received=0,completed=0,invalid=0,active=0)
    class Handler(BaseHTTPRequestHandler):
        protocol_version='HTTP/1.1'
        def log_message(self,*unused): pass
        def send(self,status,value,ctype='application/json'):
            raw=value if isinstance(value,bytes) else encode(value)
            self.send_response(status);self.send_header('Content-Type',ctype)
            self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
        def do_GET(self):
            if self.path in ('/health','/status'):
                with lock: snapshot=dict(counts)
                self.send(200,snapshot)
            elif self.path=='/v1/models': self.send(200,dict(object='list',data=[dict(id='holdout-eval',object='model')]))
            else: self.send(404,{})
        def do_POST(self):
            if self.path!='/v1/chat/completions':self.send(404,{});return
            with lock:counts['received']+=1;counts['active']+=1;seq=counts['received']
            record=dict(sequence=seq,request_id=self.headers.get('X-Request-Id'))
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=1048576: raise ValueError('invalid body size')
                body=json.loads(self.rfile.read(size));key=digest(dict(model=body['model'],messages=body['messages']))
                answer=index[key];record['question_sha256']=key
                time.sleep(max(0,args.delay_ms)/1000)
                envelope=dict(id='oracle-'+str(seq),object='chat.completion',created=int(time.time()),model=body['model'],
                    choices=[dict(index=0,finish_reason='stop',message=dict(role='assistant',content=answer))],
                    usage=dict(prompt_tokens=64,completion_tokens=16,total_tokens=80))
                if body.get('stream'):
                    head=dict(id=envelope['id'],model=body['model'],choices=[dict(index=0,delta=dict(role='assistant',content=answer),finish_reason=None)])
                    tail=dict(id=envelope['id'],model=body['model'],choices=[dict(index=0,delta={},finish_reason='stop')],usage=envelope['usage'])
                    raw=b''.join(b'data: '+encode(x)+b'\n\n' for x in [head,tail])+b'data: [DONE]\n\n'
                    self.send(200,raw,'text/event-stream')
                else:self.send(200,envelope)
                record['status']='completed'
                with lock:counts['completed']+=1
            except (KeyError,TypeError,ValueError):
                record['status']='unsupported'
                with lock:counts['invalid']+=1
                self.send(400,dict(error='unsupported closed fixture input'))
            except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):record['status']='cancelled'
            finally:
                with lock:counts['active']-=1;audit.write(encode(record)+b'\n');audit.flush()
    server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close();audit.close()

if __name__=='__main__': main()
