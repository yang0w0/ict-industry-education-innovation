"""Executed via stdin on D52. Only typed allowlisted rows leave the machine."""
import base64
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import sys

SCHEMA = "routecache.d52.safe-evidence.v1"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encoded(value):
    return json.dumps(value, separators=(",",":"), ensure_ascii=True, allow_nan=False).encode("ascii")


def json_value(raw):
    def unique(pairs):
        result=dict(pairs)
        if len(result)!=len(pairs):
            raise ValueError("duplicate JSON key")
        return result
    def nonfinite(_):
        raise ValueError("nonfinite JSON")
    return json.loads(raw, object_pairs_hook=unique,parse_constant=nonfinite)


def identity(value):
    if value is None or value=="":
        return None
    if type(value) is not str:
        raise ValueError("invalid identity type")
    return sha(value.encode("utf-8"))


def safe_request(row):
    out={key:identity(row.get(key)) for key in ("request_id","client_request_id")}
    for key in ("session_num","start_ns","end_ns","status"):
        value=row.get(key)
        if value is not None and type(value) is not int:
            raise ValueError("invalid integer field: "+key)
        out[key]=value
    for key in ("ttft_ms","delivery_tpot_ms"):
        value=row.get(key)
        if value is not None and (type(value) not in (float,int) or not math.isfinite(value)):
            raise ValueError("invalid timing field: "+key)
        out[key]=value
    for key in ("done","truncated","ok","oracle_ok"):
        value=row.get(key)
        if value is not None and type(value) is not bool:
            raise ValueError("invalid boolean field: "+key)
        out[key]=value
    for key,options in (("kind",{"new","semantic","unknown",None}),
                        ("cache_status",{"","HIT","MERGED","MISS","BYPASS","ERROR","UNKNOWN",None})):
        value=row.get(key)
        if value not in options:
            raise ValueError("unexpected enum: "+key)
        out[key]=value
    out["error"]="redacted_error" if row.get("error") else ""
    errors=row.get("measurement_errors")
    if not isinstance(errors,list):
        raise ValueError("invalid measurement error list")
    out["measurement_errors"]=["redacted_measurement_error"]*len(errors)
    return out


def safe_seeds(rows):
    intents=Counter(row.get("intent_id") for row in rows)
    out=[]
    for n,row in enumerate(rows,1):
        intent=identity(row.get("intent_id"))
        try:
            answer=json_value(row["answer"])
        except (KeyError,ValueError,TypeError,UnicodeError):
            answer=None
        schema_valid=(isinstance(answer,dict) and set(answer)=={"result","reason"}
                      and type(answer["result"]) is int and isinstance(answer["reason"],str)
                      and bool(answer["reason"].strip()))
        expected_matches=(schema_valid and type(row.get("expected")) is int and answer["result"]==row["expected"])
        status=row.get("status")
        if status is not None and type(status) is not int:
            raise ValueError("invalid seed HTTP status")
        rec=dict(n=n,intent_sha256=intent,unique_intent=bool(intent) and intents[row["intent_id"]]==1,
                 status=status, done=row.get("done") is True,oracle_ok=row.get("oracle_ok") is True,
                 finish_stop=row.get("finish_reasons")==["stop"],schema_valid=schema_valid,expected_matches=expected_matches)
        rec["gate_passed"]=all((rec["unique_intent"],status==200,rec["done"],rec["oracle_ok"],
                                rec["finish_stop"],schema_valid,expected_matches))
        out.append(rec)
    return out


def export(folder,exporter_sha256):
    if not (folder/"analysis.json").is_file():
        raise ValueError("arm analysis not ready")
    proof=dict(schema=SCHEMA,arm=folder.name,exporter_sha256=exporter_sha256,files={})
    files={}
    sources=[("requests-audited.jsonl","requests-audited.safe.jsonl")]
    if folder.name.endswith("-G"):
        sources.append(("cache-seeds.json","cache-seeds.safe.json"))
    for source,name in sources:
        data=(folder/source).read_bytes()
        if source.endswith(".jsonl"):
            rows=[safe_request(json_value(line)) for line in data.splitlines() if line.strip()]
            output=b"".join(encoded(row)+b"\n" for row in rows)
        else:
            rows=safe_seeds(json_value(data));output=encoded(rows)
        proof["files"][name]=dict(source=source,source_sha256=sha(data),output_sha256=sha(output),rows=len(rows))
        files[name]=base64.b64encode(output).decode("ascii")
    return dict(proof=proof,files=files)


if __name__=="__main__":
    print(json.dumps(export(Path(sys.argv[1]),sys.argv[2]),separators=(",",":")))
