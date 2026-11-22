"""Strict timestamp JSON and explicit failed-metadata receipts; never stringify values."""
from datetime import datetime, timezone
from pathlib import Path
import json, math, os, uuid


def type_name(value):
    cls=type(value)
    return cls.__module__+'.'+cls.__qualname__


def encode_datetime(value):
    if not isinstance(value,datetime):
        raise TypeError('unsupported JSON value type: '+type_name(value))
    if value.utcoffset() is None:
        raise TypeError('timezone required for datetime: '+type_name(value))
    return {'$type':'datetime','utc_iso':value.astimezone(timezone.utc).isoformat(timespec='microseconds').replace('+00:00','Z'),
            'source_iso':value.isoformat(timespec='microseconds'),'python_type':type_name(value)}


def save(path,obj):
    # Encode before opening anything, then replace atomically. A rejected value
    # cannot truncate the preceding evidence file.
    raw=json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False,default=encode_datetime)+'\n'
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    try:
        temp.write_text(raw,encoding='utf-8');os.replace(temp,path)
    finally:
        if temp.exists():temp.unlink()


def diagnostic(value,path='$',active=None):
    """Retain every field/path; mark unencodable leaves rather than hiding them."""
    if active is None:active=set()
    if value is None or type(value) in (str,bool,int):return value
    if type(value) is float and math.isfinite(value):return value
    if isinstance(value,datetime):
        try:return encode_datetime(value)
        except (TypeError,ValueError,OverflowError):
            return {'$type':'invalid_datetime','python_type':type_name(value),'source_iso':value.isoformat(),
                    'timezone':'UNKNOWN','path':path,'error':'strict datetime encoding rejected'}
    if isinstance(value,(dict,list,tuple)) and id(value) not in active:
        active.add(id(value))
        try:
            if isinstance(value,dict):
                if all(type(k) is str for k in value):
                    return {k:diagnostic(v,path+'.'+k,active) for k,v in value.items()}
                return {'$type':'dictionary_with_nonstring_keys','path':path,
                        'entries':[{'key':diagnostic(k,path+'.key',active),'value':diagnostic(v,path+'.value',active)} for k,v in value.items()]}
            return [diagnostic(v,path+'['+str(i)+']',active) for i,v in enumerate(value)]
        finally:active.remove(id(value))
    return {'$type':'unsupported','python_type':type_name(value),'path':path,'value':'UNKNOWN_UNENCODABLE'}


def persist_result(path,result):
    """Return the actual persisted result, including a failing diagnostic fallback."""
    try:
        save(path,result)
        return result
    except (TypeError,ValueError,OverflowError) as error:
        failed=diagnostic(result)
        failed.update(status='FAIL_METADATA',functional_gate_passed=False,qualified=False,
                      metadata_encoding='FAILED_DIAGNOSTIC_ONLY',
                      metadata_persistence_error={'exception_type':type_name(error),'message':str(error)})
        failed.setdefault('first_error',type_name(error)+': '+str(error))
        save(path,failed)
        return failed
