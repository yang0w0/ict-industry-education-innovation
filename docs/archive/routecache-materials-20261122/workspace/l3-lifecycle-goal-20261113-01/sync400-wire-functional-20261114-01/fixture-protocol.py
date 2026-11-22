"""Controlled loopback dependencies; every cache anchor originates from real StoreSemantic."""
import copy,hashlib,json,threading,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit

def encode(value):return json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
def digest(value):return hashlib.sha256(encode(value)).hexdigest()

def matches(point,flt):
    def condition(c):
        if 'has_id' in c:return str(point['id']) in {str(x) for x in c['has_id']}
        if 'must' in c or 'should' in c or 'must_not' in c:return matches(point,c)
        if 'key' not in c:raise ValueError('unsupported Qdrant filter')
        value=point.get('payload',{}).get(c['key'])
        if 'match' in c:
            m=c['match']
            if 'value' in m:return value==m['value']
            if 'any' in m:return value in m['any']
        if 'range' in c:
            if value is None:return False
            operations={'gt':lambda x,y:x>y,'gte':lambda x,y:x>=y,'lt':lambda x,y:x<y,'lte':lambda x,y:x<=y}
            return all(operations[k](value,v) for k,v in c['range'].items())
        raise ValueError('unsupported Qdrant condition')
    return all(condition(c) for c in flt.get('must',[])) and not any(condition(c) for c in flt.get('must_not',[])) \
        and (not flt.get('should') or any(condition(c) for c in flt['should']))

def completion(answer,model,ident):
    return {'id':ident,'object':'chat.completion','created':0,'model':model,
        'choices':[{'index':0,'finish_reason':'stop','message':{'role':'assistant','content':answer}}]}

def sse(answer,model,ident):
    base={'id':ident,'object':'chat.completion.chunk','created':0,'model':model}
    chunks=[{'index':0,'delta':{'role':'assistant'},'finish_reason':None},
        {'index':0,'delta':{'content':answer},'finish_reason':None},
        {'index':0,'delta':{},'finish_reason':'stop'}]
    return b''.join(b'data: '+encode(dict(base,choices=[c]))+b'\n\n' for c in chunks)+b'data: [DONE]\n\n'

class State:
    def __init__(self,case,output):
        self.case,self.output=case,output
        self.lock=threading.RLock();self.points={};self.events=[];self.errors=[];self.active=0;self.armed=False;self.armed_upserts=[]
        self.stop=threading.Event();self.headers=threading.Event();self.query_entered=threading.Event()
        self.query_finished=threading.Event();self.release=threading.Event()
        self.stream=(output/'dependencies.jsonl').open('x',encoding='utf-8')

    def event(self,event,**fields):
        row={'event':event,'monotonic_ns':time.monotonic_ns(),**fields}
        with self.lock:
            self.events.append(row);self.stream.write(json.dumps(row,ensure_ascii=False)+'\n');self.stream.flush()
        return row

    def fail(self,reason):
        with self.lock:self.errors.append(reason)
        self.event('fixture_error',reason=reason)

    def wait(self,event,seconds):
        end=time.monotonic()+seconds
        while not self.stop.is_set():
            if event.wait(min(.05,max(0,end-time.monotonic()))):return
            if time.monotonic()>=end:raise TimeoutError('controlled barrier did not arrive')
        raise InterruptedError('fixture stopping')

class Server(ThreadingHTTPServer):
    daemon_threads=False
    block_on_close=False
    allow_reuse_address=False

    def __init__(self,address,state):
        self.state=state;super().__init__(address,Handler)

    def handle_error(self,request,address):self.state.fail('HTTP framework exception')

class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(self,*args):pass
    def setup(self):super().setup();self.connection.settimeout(2)

    def response(self,value,status=200):
        body=encode(value);self.send_response(status);self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(body)));self.send_header('Connection','close');self.end_headers()
        self.close_connection=True
        try:self.wfile.write(body);self.wfile.flush();return True
        except OSError:return False

    def dispatch(self):
        st=self.server.state;path=urlsplit(self.path).path
        length=int(self.headers.get('Content-Length','0'))
        if not 0<=length<=4*1024**2:raise ValueError('oversized controlled request')
        raw=self.rfile.read(length);data=json.loads(raw) if raw else {}
        st.event('dependency_request',method=self.command,path=path,body_sha256=hashlib.sha256(raw).hexdigest(),armed=st.armed)
        if self.command=='GET' and path.startswith('/origin/') and path.endswith(('/health','/healthz')):
            st.event('controlled_backend_health_probe',path=path)
            return self.response({'status':'ok'})
        if self.command=='GET' and path.startswith('/origin/') and path.endswith('/metrics'):
            st.event('controlled_backend_metrics_probe',path=path,scope='Valid empty Prometheus; no real backend performance claim')
            self.send_response(200);self.send_header('Content-Type','text/plain');self.send_header('Content-Length','0')
            self.send_header('Connection','close');self.end_headers();self.close_connection=True;return
        if path=='/embed':
            source=data.get('input',[]);source=[source] if isinstance(source,str) else source
            return self.response({'data':[{'embedding':[1,0,0],'index':i} for i,_ in enumerate(source)]})
        if path=='/rerank':
            return self.response({'results':[{'index':i,'relevance_score':4} for i,_ in enumerate(data.get('documents',[]))]})
        if path=='/judge':
            messages=data.get('messages',[])
            if len(messages)!=2 or [x.get('role') for x in messages]!=['system','user']:raise ValueError('judge protocol')
            proof=json.loads(messages[1]['content'])
            if set(proof)!={'current_question','cached_question','cached_answer'}:raise ValueError('judge data contract')
            st.event('judge_full_verifier_HTTP',current_question_sha256=digest(proof['current_question']),
                cached_question_sha256=digest(proof['cached_question']),cached_answer_sha256=digest(proof['cached_answer']),
                controlled_decision='equivalent',armed=st.armed)
            return self.response(completion('{"decision":"equivalent"}',data.get('model','mock-semantic-reviewer'),'fixture-judge'))
        if path.endswith('/chat/completions') and path.startswith('/origin/'):
            return self.origin(data)
        prefix='/collections/sync400_wire_fixture'
        if not path.startswith(prefix):raise ValueError('unexpected dependency endpoint '+path)
        route=path[len(prefix):]
        if route=='' and self.command in ('GET','PUT'):
            return self.response({'result':{'status':'green','points_count':len(st.points),
                'config':{'params':{'vectors':{'size':3,'distance':'Cosine'}}}},'status':'ok'})
        if route=='/index' and self.command=='PUT':return self.response({'result':{'status':'completed'},'status':'ok'})
        if route=='/points' and self.command=='PUT':
            with st.lock:
                for point in data['points']:st.points[str(point['id'])]=copy.deepcopy(point)
                if st.armed:st.armed_upserts.extend(copy.deepcopy(data['points']))
            st.event('real_profile_upsert',ids=[str(x['id']) for x in data['points']],armed=st.armed)
            return self.response({'result':{'status':'completed'},'status':'ok'})
        if route=='/points/delete' and self.command=='POST':
            with st.lock:
                if 'points' in data:
                    for ident in data['points']:st.points.pop(str(ident),None)
                else:st.points={i:p for i,p in st.points.items() if not matches(p,data.get('filter',{}))}
            return self.response({'result':{'status':'completed'},'status':'ok'})
        if route=='/points/count':
            with st.lock:count=sum(matches(p,data.get('filter',{})) for p in st.points.values())
            return self.response({'result':{'count':count},'status':'ok'})
        if route in ('/points','/points/scroll','/points/query') and self.command=='POST':
            with st.lock:points=[copy.deepcopy(p) for p in st.points.values() if matches(p,data.get('filter',{}))]
            if route=='/points':
                wanted={str(x) for x in data['ids']};points=[p for p in points if str(p['id']) in wanted]
                return self.response({'result':points,'status':'ok'})
            if route=='/points/scroll':
                if data.get('offset') is not None:points=[]
                return self.response({'result':{'points':points[:data.get('limit',1000)],'next_page_offset':None},'status':'ok'})
            if st.armed:
                st.event('armed_vector_query',returned_anchor_ids=[str(p['id']) for p in points],
                    filter=data.get('filter',{}),candidate_evidence='Controlled armed-window query. RPC lane not exposed; prepared response is not proof gateway received/accepted it.')
                st.query_entered.set();st.wait(st.headers,3)
                if st.case['kind'] in ('reset','cancel'):st.wait(st.release,3)
                delay=st.case['query_delay_ms']/1000
                st.event('vector_hold_start',configured_ms=st.case['query_delay_ms'])
                if st.stop.wait(delay):raise InterruptedError('fixture stopping')
                if st.case['kind']=='empty':points=[]
            points=[dict(p,score=1) for p in points[:data.get('limit',20)]]
            sent=self.response({'result':{'points':points},'status':'ok'})
            if st.armed:
                st.event('vector_response_write',ids=[str(p['id']) for p in points],write_success=sent,
                    receipt_by_gateway='UNKNOWN; successful socket write is not proof client decoded it')
                st.query_finished.set()
            return
        raise ValueError('unsupported controlled Qdrant operation '+self.command+' '+route)

    def origin(self,data):
        st=self.server.state
        if not st.armed:raise ValueError('unexpected origin before foreground request')
        rid=self.headers.get('X-Request-Id')
        st.event('origin_Do_received',request_id=rid)
        self.send_response(200);self.send_header('Content-Type','text/event-stream');self.send_header('Connection','close')
        self.end_headers();self.wfile.flush();self.close_connection=True
        st.event('origin_headers_written',request_id=rid);st.headers.set()
        if st.case['kind'] in ('hit','reset','cancel','empty'):st.wait(st.query_finished,3)
        if st.stop.wait(st.case['body_delay_ms']/1000):raise InterruptedError('fixture stopping')
        st.event('origin_body_ready',request_id=rid)
        try:
            self.wfile.write(sse(st.case['origin_answer'],data.get('model','test-retrieval-opt'),'fixture-origin'))
            self.wfile.flush();st.event('origin_body_write',request_id=rid,write_success=True)
        except OSError:st.event('origin_body_write',request_id=rid,write_success=False)

    def handle_method(self):
        st=self.server.state
        with st.lock:st.active+=1
        try:self.dispatch()
        except InterruptedError:pass
        except (OSError,TimeoutError) as e:
            if not st.stop.is_set():st.fail(type(e).__name__+': '+str(e))
        except Exception as e:
            st.fail(type(e).__name__+': '+str(e));self.response({'error':'controlled fixture protocol failure'},500)
        finally:
            with st.lock:st.active-=1
    do_GET=handle_method
    do_POST=handle_method
    do_PUT=handle_method
