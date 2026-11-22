"""Pure identity gate for already parsed per-node Mock metrics; raw series stay intact."""
import copy,json,math,re

METRICS=('mock_running','mock_completed_total','mock_failed_total','mock_rejected_total')
_LABEL=re.compile(r'\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*=\s*"((?:[^"\\]|\\["\\n])*)"\s*(?:,|$)')

def _labels(raw):
 if not isinstance(raw,str) or not raw.startswith('{') or not raw.endswith('}'):raise ValueError('label braces missing')
 inner=raw[1:-1];labels={};position=0
 while position<len(inner):
  match=_LABEL.match(inner,position)
  if match is None:raise ValueError('invalid label syntax')
  key=match[1]
  if key in labels:raise ValueError('duplicate label '+key)
  labels[key]=json.loads('"'+match[2]+'"');position=match.end()
 if inner.rstrip().endswith(','):raise ValueError('trailing label comma')
 return labels

def _number(value):return type(value) in (int,float) and math.isfinite(value) and value>=0

def validate_node_metrics(parsed,*,node,model):
 result=copy.deepcopy(parsed);errors=[]
 if type(result.get('mock_poll_http_status')) is not int or result['mock_poll_http_status']!=200:errors.append('HTTP status must be200')
 if node not in ('mock-a','mock-b','mock-c'):errors.append('undeclared expected node')
 if not isinstance(model,str) or not model:errors.append('expected model missing')
 population=result.get('mock_metric_series')
 for metric in METRICS:
  rows=population.get(metric) if isinstance(population,dict) else None
  if not isinstance(rows,list) or len(rows)!=1:
   errors.append(metric+': expected exactly one series');continue
  row=rows[0]
  if not isinstance(row,dict):errors.append(metric+': invalid series');continue
  value=row.get('value')
  if not _number(value):errors.append(metric+': nonfinite/negative/missing series value')
  if not _number(result.get(metric)) or result.get(metric)!=value:errors.append(metric+': scalar/series mismatch')
  try:
   labels=_labels(row.get('labels'));expected={'node':node,'model_name':model} if metric=='mock_running' else {'node':node}
   if labels!=expected:errors.append(metric+': labels do not match exact node/model identity')
  except (ValueError,TypeError,json.JSONDecodeError) as error:errors.append(metric+': '+str(error))
 if errors:
  for metric in METRICS:result[metric]=None
 result['mock_node_identity_valid']=not errors;result['mock_node_identity_errors']=errors
 return result
