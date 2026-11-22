"""Verification-only complete native scroll using one HTTPX client per scan.

No requests occur on import. Points, payloads and vectors are returned unchanged.
"""
import json
import math

import httpx


def _point_id(value):
    if type(value) not in (int,str):raise ValueError('invalid point ID/scroll offset type')
    return json.dumps(value,ensure_ascii=False,separators=(',',':'))


def scroll(collection,with_vector=True,*,base_url='http://127.0.0.1:28333',expected_count=None):
    if expected_count is not None and (type(expected_count) is not int or expected_count<0):
        raise ValueError('expected_count must be a nonnegative integer or None')
    result=[];offset=None;offsets=set();identities=set()
    with httpx.Client(trust_env=False,timeout=60) as client:
        while True:
            data=dict(limit=256,with_payload=True,with_vector=with_vector)
            if offset is not None:data['offset']=offset
            response=client.request('POST',base_url.rstrip('/')+'/collections/'+collection+'/points/scroll',json=data)
            response.raise_for_status()
            body=response.json();page=body['result'];points=page['points']
            if not isinstance(points,list):raise ValueError('scroll points must be a list')
            for point in points:
                if not isinstance(point,dict) or 'id' not in point or 'payload' not in point:
                    raise ValueError('scroll point omitted native identity/payload')
                identity=_point_id(point['id'])
                if identity in identities:raise ValueError('duplicate native point ID during complete scroll')
                identities.add(identity)
                if with_vector:
                    vector=point.get('vector')
                    if not isinstance(vector,list) or len(vector)!=512 or not all(type(value) in (int,float) and math.isfinite(value) for value in vector):
                        raise ValueError('native vector must contain 512 finite numeric values')
            result.extend(points)
            if expected_count is not None and len(result)>expected_count:
                raise ValueError('complete scroll exceeded expected native point count')
            next_offset=page.get('next_page_offset')
            if next_offset is None:
                if expected_count is not None and len(result)!=expected_count:
                    raise ValueError('complete scroll native point count mismatch')
                return result
            if not points:raise ValueError('empty nonterminal scroll page made no progress')
            key=_point_id(next_offset)
            if key in offsets:raise ValueError('repeated complete-scroll offset')
            offsets.add(key);offset=next_offset
