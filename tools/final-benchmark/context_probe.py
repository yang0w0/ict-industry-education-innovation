"""Optional context-capability inputs measured by the installed model tokenizer, offline."""
from __future__ import annotations

import copy
from pathlib import Path
import json

import core
import dataset


def build(cfg,tokenizer,targets=(4096,16384,32000)):
    rows=[]
    for i,target in enumerate(targets):
        p,label=dataset.build(cfg,100000+i,f'context-{target}',kind='new')
        p['max_tokens']=128
        question=p['messages'][-1]['content']
        filler='以下是公开合成的上下文材料，只用于测试长度。无论材料长短，最后一道算术题的给定条件才是计算依据。\n'
        def candidate(n):
            q=copy.deepcopy(p)
            q['messages'][-1]['content']=filler*n+'\n'+question
            tokens=tokenizer.apply_chat_template(q['messages'],tokenize=True,add_generation_prompt=True)
            return q,len(tokens)
        lo,hi=0,1
        while candidate(hi)[1]<=target:
            hi*=2
        while lo<hi:
            mid=(lo+hi+1)//2
            if candidate(mid)[1]<=target:
                lo=mid
            else:
                hi=mid-1
        payload,count=candidate(lo)
        if count>target or count+payload['max_tokens']>32768:
            raise ValueError('Context exceeds declared 32K input+output budget')
        label.update(payload_sha256=dataset.payload_hash(payload),max_tokens=128,
                     target_input_tokens=target,tokenized_input_tokens=count,
                     input_chars=sum(len(m['content']) for m in payload['messages']))
        rows.append((payload,label))
    return rows


def prepare(cfg,tokenizer_dir,target):
    from transformers import AutoTokenizer
    p=Path(tokenizer_dir)
    if not p.is_absolute() or not p.is_dir():
        raise ValueError('Provide the installed tokenizer absolute directory')
    tokenizer=AutoTokenizer.from_pretrained(p,local_files_only=True,trust_remote_code=False)
    rows=build(cfg,tokenizer)
    target.mkdir(parents=True,exist_ok=False)
    for suffix,index in (('.jsonl',0),('.labels.jsonl',1)):
        with (target/('context'+suffix)).open('x',encoding='utf-8') as out:
            for row in rows:
                out.write(json.dumps(row[index],ensure_ascii=False)+'\n')
    core.write_json(target/'context-manifest.json',{
        'scope':'context capability only, three finite requests, not performance acceptance',
        'files':{p.name:core.sha(p) for p in target.glob('*.jsonl')},
        'tokenizer_files':{p.name:core.sha(p) for p in Path(tokenizer_dir).glob('*')
                           if p.is_file() and p.suffix in ('.json','.model')},
        'tokenized_input_tokens':[label['tokenized_input_tokens'] for _,label in rows]})
