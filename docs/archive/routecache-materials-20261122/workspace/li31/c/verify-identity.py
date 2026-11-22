"""Independent native evidence predicates; never derive expected profile IDs."""
import base64,json,math,uuid

SCOPES=("tenant_scope","model_scope","revision_scope","knowledge_scope","constraint_scope","extra_scope","prompt_scope")
def version(payload):
 if "profile_identity_version"not in payload:return "legacy"
 value=payload["profile_identity_version"]
 if type(value)is not str or value!="v2":raise ValueError("present unsupported identity marker")
 return value
def body(point):return json.loads(base64.b64decode(point["payload"]["value"],validate=True).decode("utf-8"))
def response(value):
 if not isinstance(value,dict)or not isinstance(value.get("choices"),list)or not value["choices"]:raise ValueError("missing complete response choices")
 choice=value["choices"][0]
 if not isinstance(choice.get("message",{}).get("content"),str)or not choice["message"]["content"].strip()or choice.get("finish_reason")is None:raise ValueError("incomplete source answer")
 usage=value.get("usage")
 if not isinstance(usage,dict)or any(type(usage.get(k))not in(int,float)or not math.isfinite(usage[k])or usage[k]<0 for k in("prompt_tokens","completion_tokens","total_tokens")):raise ValueError("missing complete usage")
 return value
def point(point,*,expected_version=None):
 payload=point["payload"];actual=version(payload)
 if expected_version is not None and actual!=expected_version:raise ValueError("native identity version differs")
 identity=point["id"]
 if type(identity)is not int:
  if not isinstance(identity,str)or str(uuid.UUID(identity))!=identity.lower():raise ValueError("ID is not a Qdrant-compatible observed identity")
 if any(not isinstance(payload.get(k),str)or not payload[k]for k in SCOPES):raise ValueError("missing seven-scope evidence")
 if payload.get("entry_kind")!="routecache_semantic"or not isinstance(payload.get("question"),str)or not payload["question"]:raise ValueError("missing native kind/question")
 for key in("stored_at","expires_at"):
  if type(payload.get(key))not in(int,float)or not math.isfinite(payload[key]):raise ValueError("invalid native timestamp")
 vector=point["vector"]
 if not isinstance(vector,list)or len(vector)!=512 or any(type(x)not in(int,float)or not math.isfinite(x)for x in vector)or not any(x!=0 for x in vector):raise ValueError("missing real finite512 vector")
 value=response(body(point))
 return {"id":identity,"version":actual,"body":value,"ttl_seconds":payload["expires_at"]-payload["stored_at"],"all_payload_fields":sorted(payload)}
def assert_coexistence(before,after,question):
 old=next(p for p in before if p["payload"]["question"]==question);candidates=[p for p in after if p["payload"]["question"]==question]
 for p in before+after:point(p,expected_version="v2")
 if not any(p==old for p in after):raise ValueError("original native source was overwritten")
 other=[p for p in candidates if p["payload"]["extra_scope"]!=old["payload"]["extra_scope"]]
 if len(other)!=1 or str(other[0]["id"])==str(old["id"]):raise ValueError("two extra scopes do not have distinct observed IDs")
 if any(other[0]["payload"][k]!=old["payload"][k]for k in SCOPES if k!="extra_scope"):raise ValueError("multiple native scopes changed")
 old_ids={str(p["id"]):p for p in before};new_ids={str(p["id"]):p for p in after}
 if len(new_ids)!=len(old_ids)+1 or any(new_ids.get(k)!=v for k,v in old_ids.items()):raise ValueError("unexpected native cardinality or other source change")
 return old,other[0]
def assert_update(before,after,identity,expected_body,tolerance=2e-6):
 old={str(p["id"]):p for p in before};new={str(p["id"]):p for p in after};key=str(identity)
 if set(old)!=set(new):raise ValueError("same-identity update created or removed IDs")
 if any(old[k]!=new[k]for k in old if k!=key):raise ValueError("update changed another source")
 a,b=old[key],new[key];point(b,expected_version="v2")
 if any(a["payload"][k]!=b["payload"][k]for k in SCOPES)or a["payload"]["question"]!=b["payload"]["question"]:raise ValueError("update changed semantic identity inputs")
 if body(b)!=expected_body:raise ValueError("updated native value differs from complete fixture response")
 if max(abs(x-y)for x,y in zip(a["vector"],b["vector"]))>tolerance:raise ValueError("same-question native vector changed beyond frozen tolerance")
 return b
def assert_l3(result,row,raw,source):
 stages={x["stage"]:x for x in row["l3_diagnostic"]["stages"]}
 if result["status"]!=200 or result["cache_status"]!="HIT"or result["cache_layer"]!="L3":raise ValueError("required native L3 source was not served")
 if str(stages["final"].get("profile_id"))!=str(source["id"]):raise ValueError("wrong native source identity")
 if raw["body"]!=body(source):raise ValueError("complete response or usage differs from actual source")
 if any(stages.get(k,{}).get("status")!="completed"for k in("embedding","qdrant","rerank"))or stages["embedding"].get("dimension")!=512:raise ValueError("real component chain incomplete")
 candidate=next((p for p in stages["qdrant"].get("candidates",[])if str(p["id"])==str(source["id"])),None)
 if candidate is None or len(candidate.get("scope",{}))!=7 or any(not x.get("match")or x.get("query")!=x.get("profile")for x in candidate["scope"].values()):raise ValueError("actual source seven-fence proof missing")
 return True
def assert_recovery(before,after,tolerance=2e-6):
 old={str(p["id"]):p for p in before};new={str(p["id"]):p for p in after}
 if len(old)!=len(before)or len(new)!=len(after):raise ValueError("recovery contains duplicate IDs")
 if set(old)!=set(new):raise ValueError("recovery lost or manufactured native IDs")
 for key,p in old.items():
  point(new[key])
  if p["payload"]!=new[key]["payload"]or len(new[key]["vector"])!=512 or max(abs(x-y)for x,y in zip(p["vector"],new[key]["vector"]))>tolerance:raise ValueError("full native recovery differs")
 return True
