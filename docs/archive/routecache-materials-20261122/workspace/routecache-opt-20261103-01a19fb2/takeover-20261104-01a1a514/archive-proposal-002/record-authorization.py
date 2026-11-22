import datetime as dt
import hashlib
import json
from pathlib import Path

root=Path(__file__).resolve().parent
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
p=json.loads((root/'PROPOSAL.json').read_text('utf-8'))
manifests=[root/f"db-{g['index']:02d}"/'manifest.json' for g in p['groups']]
names=[e['source'] for m in manifests for e in json.loads(m.read_text('utf-8'))['entries']]
value={'status':'user_delegated_exact_scope_choice','at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
    'chat_id':'01a1a514-8ec2-7e30-8bb9-f6e4b6d292a3',
    'original_question':'公平 D/O 被 24GiB 证据库存早线阻止。已为清单内 8 个已闭合 Qdrant 目录的 930 个文件制作并独立核验可恢复 gzip 副本，净节省预计约 690MB。是否授权按归档清单替换这些原件的存储形式？',
    'user_reply':'你的优先最高',
    'interpretation':'User delegated this scoped choice to the assistant; the assistant transparently chose the proposed exact930-file reversible representation replacement to prioritize fair testing. This is not represented as a literal user answer containing 授权, and grants no broader deletion or resource-limit change.',
    'assistant_disclosed_choice':'优先恢复公平复验所需空间，只处理已列明并核验的930个原件，保留完整恢复副本。',
    'selected_action':'replace_only_manifested_originals_with_verified_gzip',
    'proposal_sha256':sha(root/'PROPOSAL.json'),'independent_review_sha256':sha(root/'INDEPENDENT-REVIEW.json'),
    'manifest_sha256':{str(m):sha(m) for m in manifests},
    'source_roots':[g['source_root'] for g in p['groups']],
    'source_list_sha256':hashlib.sha256('\n'.join(sorted(names)).encode('utf-8')).hexdigest(),
    'original_files':930,'replacement_or_restore_executed_at_record_time':False,
    'requires_independent_execution_code_review_and_fresh_checks':True}
with (root/'AUTHORIZATION.json').open('x',encoding='utf-8') as out:
    json.dump(value,out,indent=2,ensure_ascii=True)
    out.write('\n')
print(json.dumps({'recorded':True,'scope_files':len(names),'broader_authority':False}))
