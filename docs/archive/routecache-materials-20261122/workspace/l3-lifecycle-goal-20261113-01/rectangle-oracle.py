"""Closed rectangle functional fixture, never a performance/model benchmark."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hashlib
import json
import re
import threading
import time
from decimal import Decimal

parser=argparse.ArgumentParser()
parser.add_argument('--port',type=int,required=True)
parser.add_argument('--audit',required=True)
parser.add_argument('--integer-mode',action='store_true')
args=parser.parse_args()
lock=threading.Lock()
counts=dict(received=0,completed=0,active=0,canceled=0,invalid=0,wrong_injected=0)
controls=dict(wrong_next=False)
audit=open(args.audit,'x',encoding='utf-8')

class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(self,*unused):pass
    def send_body(self,status,body,content_type='application/json'):
        self.send_response(status)
        self.send_header('Content-Type',content_type)
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        self.wfile.flush()
    def do_GET(self):
        with lock:body=json.dumps(counts).encode()
        self.send_body(200 if self.path in ('/health','/status') else 404,body)
    def do_POST(self):
        if args.integer_mode and self.path=='/control':
            update=json.loads(self.rfile.read(int(self.headers.get('Content-Length','0'))))
            assert set(update)=={'wrong_next'} and type(update['wrong_next']) is bool
            with lock:controls.update(update)
            self.send_body(200,b'{}');return
        if self.path!='/v1/chat/completions':self.send_body(404,b'{}');return
        length=int(self.headers.get('Content-Length','0'))
        if not 0<length<=4*1024*1024:self.send_body(400,b'{}');return
        with lock:
            counts['received']+=1;counts['active']+=1;sequence=counts['received']
        record=dict(sequence=sequence,request_id=self.headers.get('X-Request-Id'),scope='functional_rectangle_oracle')
        try:
            value=json.loads(self.rfile.read(length))
            messages=value['messages']
            assert messages[-1]['role']=='user' and (args.integer_mode or len(messages)==1)
            question=messages[-1]['content']
            if args.integer_mode:
                a=re.search(r'长\s*(\d+(?:\.\d+)?)\s*(厘米|米)',question)
                b=re.search(r'宽\s*(\d+(?:\.\d+)?)\s*(厘米|米)',question)
                assert a and b and '矩形' in question
                av=Decimal(a[1])*(100 if a[2]=='米' else 1)
                bv=Decimal(b[1])*(100 if b[2]=='米' else 1)
                if '对角线平方' in question:amount=av*av+bv*bv;label='对角线平方';area=True
                elif '周长' in question:amount=2*(av+bv);label='周长';area=False
                else:assert '面积' in question;amount=av*bv;label='面积';area=True
                requested=re.search(r'以(平方厘米|平方毫米|平方米|厘米|毫米|米)为单位',question)
                assert requested and requested[1].startswith('平方')==area
                unit=requested[1];factor={'平方厘米':'1','平方毫米':'100','平方米':'.0001','厘米':'1','毫米':'10','米':'.01'}[unit]
                amount*=Decimal(factor)
                if len(messages)>1:
                    assert messages[:-1]==[{'role':'user','content':'本轮所有面积结果再加1。'},{'role':'assistant','content':'已记录。'}] and label=='面积'
                    amount+=1
                assert amount==amount.to_integral_value()
                with lock:
                    wrong=controls['wrong_next'];controls['wrong_next']=False
                    if wrong:counts['wrong_injected']+=1
                number=int(amount)+(1 if wrong else 0)
                if re.search(r'(只|仅)(输出|返回)(一个)?整数。?$',question):answer=str(number)
                else:answer=f'{label}为 {number} {unit}。'
                record.update(integer_mode=True,wrong_injected=wrong)
            else:
                a=re.search(r'长\s*(\d+)\s*厘米',question)
                b=re.search(r'宽\s*(\d+)\s*厘米',question)
                assert a and b and '矩形' in question and '面积' in question
                answer=f'面积为 {int(a[1])*int(b[1])} 平方厘米。'
            record.update(question_sha256=hashlib.sha256(question.encode()).hexdigest(),a=str(a[1]),b=str(b[1]))
            time.sleep(.4) # Allow native L3 lookup to finish; no performance claim.
            envelope=dict(id=f'oracle-{sequence}',object='chat.completion',created=int(time.time()),model=value['model'],
                choices=[dict(index=0,finish_reason='stop',message=dict(role='assistant',content=answer))],
                usage=dict(prompt_tokens=64,completion_tokens=16,total_tokens=80))
            if value.get('stream'):
                head=dict(id=envelope['id'],model=value['model'],choices=[dict(index=0,delta=dict(role='assistant',content=answer),finish_reason=None)])
                tail=dict(id=envelope['id'],model=value['model'],choices=[dict(index=0,delta={},finish_reason='stop')],usage=envelope['usage'])
                body=''.join('data: '+json.dumps(row,ensure_ascii=False)+'\n\n' for row in [head,tail])+'data: [DONE]\n\n'
                self.send_body(200,body.encode(),'text/event-stream')
            else:self.send_body(200,json.dumps(envelope,ensure_ascii=False).encode())
            with lock:counts['completed']+=1
            record['status']='completed'
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):
            with lock:counts['canceled']+=1
            record['status']='client_closed'
        except (AssertionError,KeyError,TypeError,ValueError) as error:
            with lock:counts['invalid']+=1
            record.update(status='invalid',error_type=type(error).__name__)
            self.send_body(400,b'{"error":"unsupported functional fixture input"}')
        finally:
            with lock:
                counts['active']-=1
                audit.write(json.dumps(record,ensure_ascii=False)+'\n');audit.flush()

server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
server.daemon_threads=True
try:server.serve_forever()
except KeyboardInterrupt:pass
finally:
    server.server_close()
    end=time.monotonic()+2
    while time.monotonic()<end:
        with lock:active=counts['active']
        if not active:break
        time.sleep(.01)
    with lock:audit.close()
    if active:raise RuntimeError('functional oracle handlers did not drain')
