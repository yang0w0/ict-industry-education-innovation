"""Pure independent corpus audit; no HTTP, service, fixture dirs or old-file writes."""
from collections import Counter
from pathlib import Path
import copy,datetime as dt,hashlib,json,math,random,re
import matrix_workload_v1 as m
import workload as grammar

BASE=Path(__file__).resolve().parent
DATA=BASE/'matrix-001/data/c001'
OUTPUT=BASE/'matrix-workload-v1-independent-review.json'
MARKDOWN=BASE/'matrix-workload-v1-independent-review.md'
def check(value,message):
 if not value:raise AssertionError(message)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def encoded(value):return (json.dumps(value,ensure_ascii=False,separators=(',',':'))+'\n').encode('utf-8')
def stream_sha(rows,index):
 h=hashlib.sha256()
 for row in rows:h.update(encoded(row[index]))
 return h.hexdigest()
def fact_key(label):return (label['operation'],*label['operands'])
def arithmetic_oracle(label):
 a,b=label['operands'];op=label['operation']
 check(type(a) is int and type(b) is int and a>0 and b>0,'Invalid arithmetic operands')
 if op=='addition':expected=a+b;pattern=r'请计算整数(\d+)与(\d+)的和，只返回精确整数结果。'
 elif op=='subtraction':expected=a-b;pattern=r'请计算整数(\d+)减去(\d+)的差，只返回精确整数结果。'
 elif op=='multiplication':expected=a*b;pattern=r'请计算整数(\d+)与(\d+)的乘积，只返回精确整数结果。'
 elif op=='division':check(a%b==0,'Division not exact');expected=a//b;pattern=r'请计算整数(\d+)除以(\d+)的商，这次除法能够整除，只返回精确整数结果。'
 else:raise AssertionError('Unknown operation')
 parsed=re.fullmatch(pattern,label['prompt'])
 check(parsed is not None and tuple(map(int,parsed.groups()))==(a,b),'Prompt differs from semantic operands/or adds noise')
 check(type(label['expected_integer_answer']) is str and label['expected_integer_answer']==str(expected),'Wrong arithmetic oracle answer')
def payload_oracle(request,label):
 check(set(request)=={'session_id','payload'} and request['session_id']==label['session_id'],'Raw shape/session mismatch')
 check(request['payload']=={'model':'DeepSeek33BV3','messages':[{'role':'user','content':label['prompt']}],'temperature':0,'max_tokens':512,'stream':True},'Raw payload/model/parameters/text changed')
 check(label['session_id'] not in label['prompt'],'Session nonce leaked into prompt')
def stats(values):
 s=sorted(values)
 return {'n':len(s),'min':s[0],'mean':sum(s)/len(s),'p50':s[math.ceil(len(s)*.5)-1],'p95':s[math.ceil(len(s)*.95)-1],'p99':s[math.ceil(len(s)*.99)-1],'max':s[-1],'quantiles':'nearest_rank'}
def main():
 check(not OUTPUT.exists() and not MARKDOWN.exists(),'Preserve previous review')
 check(sha(BASE/'matrix_workload_v1.py')=='d267ca7fd51271b740707ff5f84bd02db3aa2dad04d3f123b1f4e338b1f4e338b1aff476'.replace('3f123b1f4e338b1f4e338b1aff476','3f123b1f4e338b1aff476'),'Generator source changed')
 check(sha(BASE/'workload.py')=='1be7d77222256ed7e3f36da2207410c844ec9244c7e6e25fd1983eecd9cfd870','Original natural grammar changed')
 check(sha(grammar.SOURCE)=='fbf15681c383b570bc90cce55a67d09cd624265112d55ee7be4ed1e311c70df5','Prime source changed')
 first=list(m.rows());second=list(m.rows())
 check(first==second and len(first)==6000,'Full master generation not reproducible or complete')
 prime_rows=[json.loads(line) for line in grammar.SOURCE.read_text(encoding='utf-8').splitlines()]
 check(len(prime_rows)==4 and {r['intent_id'] for r in prime_rows}=={'S1','S2','S3','S4'},'Prime semantic identity set changed')
 primes={grammar.normalize(r['prompt']) for r in prime_rows}
 old_facts=set();old_answers=set();old_new_text=set()
 for i in range(32768):
  text,facts=grammar.novel_prompt(i);old_facts.add(fact_key(facts));old_answers.add(facts['expected_integer_answer']);old_new_text.add(grammar.normalize(text))
 seen=set();ids=set();new_indices=set();repeat_indices=set();new_answers=set();cohorts=Counter();intents=Counter();operations=Counter();new_by_family={g:[] for g in range(4)};repeat_by_family={g:[] for g in range(4)};s4main=Counter()
 for ordinal,(request,label) in enumerate(first):
  cohort='NEW' if ordinal%2==0 else 'REPEAT';pair=ordinal//2;family=pair%4
  check(type(label['sequence_index']) is int and label['sequence_index']==ordinal and type(label['pair_index']) is int and label['pair_index']==pair,'Ordinal/pair metadata mismatch')
  check(label['cohort']==cohort and label['session_id']==f'MX1-{cohort}-{pair:06d}','Cohort/session contract mismatch')
  check(label['generator_seed']==2026110304,'Wrong frozen seed');payload_oracle(request,label)
  check(label['prompt_sha256']==hashlib.sha256(label['prompt'].encode('utf-8')).hexdigest(),'Text hash mismatch')
  normalized=grammar.normalize(label['prompt']);check(normalized not in seen and normalized not in primes,'Duplicate normalized prompt or exact prime overlap')
  check(label['session_id'] not in ids,'Duplicate label session');seen.add(normalized);ids.add(label['session_id']);cohorts[cohort]+=1
  if cohort=='NEW':
   idx=label['NEW_source_index'];check(type(idx) is int and 1000000<=idx<=1002999 and idx%4==family and idx not in new_indices and label['REPEAT_source_index'] is None,'NEW source scope/replacement error')
   arithmetic_oracle(label);check(fact_key(label) not in old_facts and label['expected_integer_answer'] not in old_answers and normalized not in old_new_text,'NEW overlaps old32K semantic facts/answers/text')
   check(label['expected_integer_answer'] not in new_answers,'NEW answer collision')
   new_answers.add(label['expected_integer_answer']);new_indices.add(idx);new_by_family[family].append(idx);operations[label['operation']]+=1
   check(label['intent_id']==f'NEW-{label["operation"]}-{idx}','NEW intent metadata changed')
  else:
   idx=label['REPEAT_source_index'];check(type(idx) is int and 0<=idx<32768 and idx%4==family and idx not in repeat_indices and label['NEW_source_index'] is None,'REPEAT source scope/replacement error')
   intent=f'S{family+1}';variant=idx//4;suffix=variant%8;main=(variant//8)%16;context=(variant//128)%8;prefix=variant//1024
   expected=grammar.PREFIXES[prefix]+grammar.CONTEXTS[context]+grammar.MAINS[intent][main]+grammar.SUFFIXES[suffix]
   check(label['intent_id']==intent==label['prime_intent_id'] and label['prompt']==expected,'Natural REPEAT grammar/semantic family mismatch or added noise')
   repeat_indices.add(idx);repeat_by_family[family].append(idx);intents[intent]+=1
   if intent=='S4':s4main[main]+=1
 check(cohorts=={'NEW':3000,'REPEAT':3000} and set(new_indices)==set(range(1000000,1003000)),'Master counts/full NEW permutation mismatch')
 for family in range(4):
  expected_new=[1000000+4*i+family for i in random.Random(2026110304+10+family).sample(range(750),750)]
  expected_repeat=[4*i+family for i in random.Random(2026110304+100+family).sample(range(8192),750)]
  check(new_by_family[family]==expected_new and repeat_by_family[family]==expected_repeat,'Frozen independent family RNG order mismatch')
 prefixes={}
 for count in (600,2400,4800,6000):
  pairs=first[:count];population=Counter(r[1]['cohort'] for r in pairs)
  check(population=={'NEW':count//2,'REPEAT':count//2},'Tier prefix changes50/50')
  prefixes[str(count)]={'count':count,'cohorts':dict(population),'requests_sha256':stream_sha(pairs,0),'labels_sha256':stream_sha(pairs,1)}
 actual_requests=(DATA/'requests.jsonl').read_bytes();actual_labels=(DATA/'labels.jsonl').read_bytes();audit=json.loads((DATA/'workload-audit.json').read_text(encoding='utf-8'))
 check(actual_requests==b''.join(encoded(r[0]) for r in first[:600]) and actual_labels==b''.join(encoded(r[1]) for r in first[:600]),'Actual C1 is not the exact frozen master first600 bytes')
 check(hashlib.sha256(actual_requests).hexdigest()=='8f6d4f5034e250327bc4689d02511c3ac3bc9f163945a5847c3623ca6dd83241','C1 request freeze mismatch')
 check(hashlib.sha256(actual_labels).hexdigest()=='f3139b7710635eee3872a75522a862c675fd060ba6d64e3713363097fedf8889','C1 label freeze mismatch')
 lengths_chars=stats([len(r[1]['prompt']) for r in first[:600]]);lengths_bytes=stats([len(r[1]['prompt'].encode('utf-8')) for r in first[:600]])
 check(audit['requests']==600 and audit['planned_cohorts']=={'NEW':300,'REPEAT':300} and audit['text_unicode_codepoints']==lengths_chars and audit['text_utf8_bytes']==lengths_bytes,'Actual length/count audit mismatch')
 check(audit['real_Qwen_input_token_length'] is None and audit['context_limit_not_input_length'] is True and audit['actual_Mock_output_units']=={'minimum':20,'maximum':80,'SSE_body_unit_group':8,'units_are_real_model_tokens':False},'Token/context/output scope drift')
 check(audit['generator_sha256']==sha(BASE/'matrix_workload_v1.py') and audit['input_sha256']==sha(DATA/'requests.jsonl') and audit['labels_sha256']==sha(DATA/'labels.jsonl') and audit['seed']==2026110304,'Actual source/data audit hashes changed')
 negative_checks=[]
 sample=next(r for r in first if r[1]['cohort']=='NEW')
 for name,which,mutate,checker in [('wrong_arithmetic_answer',1,lambda r:r.update(expected_integer_answer=str(int(r['expected_integer_answer'])+1)),lambda pair:arithmetic_oracle(pair[1])),('UUID_noise_in_prompt',1,lambda r:r.update(prompt=r['prompt']+' '+r['session_id']),lambda pair:arithmetic_oracle(pair[1])),('model_alias_drift',0,lambda r:r['payload'].update(model='Qwen27B'),lambda pair:payload_oracle(*pair))]:
  bad=copy.deepcopy(sample);mutate(bad[which])
  try:checker(bad)
  except AssertionError:negative_checks.append({'case':name,'rejected':True})
  else:raise AssertionError('Negative oracle failed:'+name)
 old_text,old_label=grammar.novel_prompt(0);check(fact_key(old_label) in old_facts and old_label['expected_integer_answer'] in old_answers,'Old-fact collision negative population not recognized');negative_checks.append({'case':'old_numeric_fact_tuple_and_answer','rejected':True})
 result={'schema':'matrix_workload_independent_review_v1','at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'accepted':True,'scope':'Pure6000 Mock diagnostic matrix master and actualc001 first600 bytes; no HTTP or load acceptance','master_rows':6000,'cohorts':dict(cohorts),'repeat_intents':dict(intents),'NEW_operations':dict(operations),'normalized_unique_prompts':len(seen),'unique_session_IDs':len(ids),'unique_NEW_answers':len(new_answers),'NEW_old32768_fact_answer_text_intersections':{'fact_tuples':0,'answers':0,'normalized_NEW_text':0},'prime_literal_overlap':0,'full_master_twice_equal':True,'seed':2026110304,'NEW_source_index_range':[1000000,1002999],'REPEAT_per_intent_population':750,'REPEAT_allowed_variant_population_per_intent':8192,'selection_uses_parser_score_or_hit_results':False,'S4_main_variant_counts':dict(s4main),'S4_prior_low_recall_main10_retained':s4main[10],'prefixes':prefixes,'actual_c001':{'requests':600,'cohorts':{'NEW':300,'REPEAT':300},'requests_sha256':sha(DATA/'requests.jsonl'),'labels_sha256':sha(DATA/'labels.jsonl'),'audit_sha256':sha(DATA/'workload-audit.json'),'text_unicode_codepoints':lengths_chars,'text_utf8_bytes':lengths_bytes,'model_alias':'DeepSeek33BV3','temperature':0,'max_tokens':512,'stream':True,'real_Qwen_input_token_length':None},'negative_oracle_checks':negative_checks,'source_sha256':{str(p):sha(p) for p in [Path(__file__),BASE/'matrix_workload_v1.py',BASE/'workload.py',grammar.SOURCE]},'new_service_or_load_started':False,'formal_holdout_or_official_acceptance':False,'limitations':['This is a new60s diagnostic matrix dataset, not the fixed65536 scored screen or an independent formal holdout.','Frozen full-prefix input is50/50; finite native60s issued/completed populations can differ by one at the tail and must be reported completely without trimming/refilling/recycling.','Same-seed per-family permutations are random without replacement within the declared source population, not unrestricted random facts or human-language semantic equivalence proof.','REPEAT uses unchanged original natural wording; current recall/parser may reject some valid variants. No parser/score/performance-based selection.','NEW facts are verified against the original32768 NEW grammar population and fourprimes; no exhaustive claim over unknown external historical requests.','Mock synthetic units and actual20..80 output range are not Qwen tokenizer tokens; max_tokens512 and gateway context32768 do not prove input32K or real-model generation.','materialize() is authorized only for parent-selected new task-owned paths; this review exercised actualmatrix-001/data/c001, not arbitrary caller paths.']}
 with OUTPUT.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
 text='''已独立接受纯6000条母序列与真实C1前600条输入，不代表HTTP或性能验收。\n\n母序列双生成字节一致，NEW/REPEAT3000:3000；四运算与四REPEAT意图各750；600/2400/4800/6000各冻结前缀均50/50。6000个规范化prompt/session均唯一，无四prime字面复用。NEW1,000,000..1,002,999的运算事实、答案和文本均与旧32768 NEW人口无交集；独立四运算oracle逐项核对，未用Mock正文证明算术正确。\n\n每个REPEAT意图从原8192自然措辞无放回抽750，与冻结seed2026110304一致；没有parser/score/hit筛选。S4原第10个“几条数据记录”措辞仍有%d条，未为命中率移除。UUID仅在session/label，不进正文。\n\n真实C1的600条requests/labels字节等于母序列前缀；长度单位是Unicode codepoint和UTF8 byte，Qwen token长度保持null。payload固定DeepSeek33BV3/T0/max512/streamtrue，生成仍Mock20..80工作单位，不是Qwen实测或32K输入。四个独立反例（错误答案、UUID噪声、模型标签漂移、旧事实碰撞）均被拒。\n\n60秒实际发出/完成分母必须完整报告；不能trim/refill/循环来制造实际50/50。该随机矩阵不是formal holdout；既有65536短筛与官方10分钟缺口保持独立。\n'''%s4main[10]
 with MARKDOWN.open('x',encoding='utf-8') as f:f.write(text)
 print(json.dumps({'accepted':True,'master6000_double_generation_equal':True,'actualC1_rows':600,'review_sha256':sha(OUTPUT),'markdown_sha256':sha(MARKDOWN),'script_sha256':sha(__file__)},ensure_ascii=False))
if __name__=='__main__':main()
