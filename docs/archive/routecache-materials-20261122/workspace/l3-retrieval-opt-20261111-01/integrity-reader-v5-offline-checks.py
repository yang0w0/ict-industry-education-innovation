"""Fake-page checks only. No HTTPX import, network, native bank read or Go."""
import ast
import copy
import hashlib
import json
import math
from pathlib import Path
from types import SimpleNamespace

OUT=Path(__file__).resolve().parent
source=OUT/'integrity_reader_v5.py';tree=ast.parse(source.read_text(encoding='utf-8-sig'));compile(tree,str(source),'exec')
checks=[]


def expect(name,value):
    assert value,name
    checks.append(dict(name=name,passed=True))


def point(identity):return dict(id=identity,payload={'question':'synthetic','reply':{'body':'unchanged'}},vector=[.1]*512)


class Response:
    def __init__(self,value=None,error=None):self.value=value;self.error=error
    def raise_for_status(self):
        if self.error:raise self.error
    def json(self):return self.value


def page(points,next_offset=None):return Response({'result':dict(points=points,next_page_offset=next_offset)})


def reader(pages):
    instances=[]
    class Client:
        def __init__(self,**kwargs):
            assert kwargs==dict(trust_env=False,timeout=60)
            self.requests=[];self.closed=False;instances.append(self)
        def __enter__(self):return self
        def __exit__(self,*args):self.closed=True
        def request(self,method,url,**kwargs):
            assert method=='POST' and url=='http://127.0.0.1:28333/collections/opt_test/points/scroll'
            self.requests.append(copy.deepcopy(kwargs['json']))
            assert pages,'unexpected extra page request'
            return pages.pop(0)
    namespace=dict(httpx=SimpleNamespace(Client=Client),json=json,math=math)
    definitions=[node for node in tree.body if isinstance(node,ast.FunctionDef)]
    exec(compile(ast.Module(body=definitions,type_ignores=[]),str(source),'exec'),namespace)
    return namespace['scroll'],instances


def rejects(pages,expected_count=2,with_vector=True):
    scroll,clients=reader(pages)
    try:scroll('opt_test',with_vector=with_vector,expected_count=expected_count)
    except (ValueError,KeyError):return True,clients
    return False,clients


points=[point(1),point(2)];snapshot=copy.deepcopy(points)
scroll,clients=reader([page([points[0]],2),page([points[1]])])
actual=scroll('opt_test',expected_count=2)
expect('two_pages_use_exactly_one_trust_env_false_timeout60_client',len(clients)==1 and len(clients[0].requests)==2 and clients[0].closed)
expect('native_ID_payload_vector_values_are_returned_unmodified',actual==snapshot and points==snapshot and actual[0] is points[0])
expect('pagination_keeps_256_payload_vector_and_exact_offset',clients[0].requests==[
    dict(limit=256,with_payload=True,with_vector=True),dict(limit=256,with_payload=True,with_vector=True,offset=2)])
scroll,clients=reader([page([])])
expect('terminal_empty_collection_returns_without_extra_request',scroll('opt_test',expected_count=0)==[] and len(clients[0].requests)==1 and clients[0].closed)
passed,clients=rejects([page([point(1)],2),page([point(2)],2)],expected_count=3)
expect('repeated_offset_rejected_before_third_request',passed and len(clients[0].requests)==2 and clients[0].closed)
passed,clients=rejects([page([point(1)],2),page([point(1)])])
expect('duplicate_native_ID_is_rejected_instead_of_filtered',passed and clients[0].closed)
expect('malformed_points_page_rejected',rejects([Response({'result':{'points':{},'next_page_offset':None}})])[0])
expect('empty_nonterminal_page_rejected',rejects([page([],2)])[0])
expect('terminal_count_shortfall_rejected',rejects([page([point(1)])])[0])
expect('point_count_overflow_rejected',rejects([page([point(1),point(2)])],expected_count=1)[0])
bad=point(1);bad['vector'][0]=float('nan')
expect('nonfinite_native_vector_rejected',rejects([page([bad])],expected_count=1)[0])
bad=point(1);bad['vector']=bad['vector'][:-1]
expect('native_dimension_mismatch_rejected',rejects([page([bad])],expected_count=1)[0])
expect('invalid_offset_type_rejected',rejects([page([point(1)],True)],expected_count=2)[0])
scroll,clients=reader([])
try:scroll('opt_test',expected_count=True)
except ValueError:invalid_count_rejected=True
else:invalid_count_rejected=False
expect('invalid_expected_count_rejected_before_client_creation',invalid_count_rejected and not clients)
class FakeHTTPFailure(Exception):pass
failure=FakeHTTPFailure('synthetic HTTP status failure');scroll,clients=reader([Response(error=failure)])
try:scroll('opt_test',expected_count=1)
except FakeHTTPFailure as observed:propagated=observed is failure
else:propagated=False
expect('HTTP_exception_propagates_unchanged_and_closes_client',propagated and clients[0].closed)
without_vector=point(1);without_vector.pop('vector');scroll,clients=reader([page([without_vector])])
expect('explicit_without_vector_keeps_point_and_request_flag',scroll('opt_test',with_vector=False,expected_count=1)==[without_vector] and clients[0].requests[0]['with_vector'] is False)
receipt=dict(state='PASS_FAKE_PAGES_ONLY',helper_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),checks=checks,
    HTTP_requests=0,HTTPX_imported=False,native_bank_reads=0,future_query_reads=0,Go_commands=0)
(OUT/'epoch-v5'/'integrity-reader-static-checks.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'state':receipt['state'],'checks_passed':len(checks),'HTTP_requests':0,'native_bank_reads':0}))
