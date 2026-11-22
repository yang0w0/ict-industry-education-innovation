"""Create a separately reviewed exact-five executor; never execute replacement."""
import hashlib
from pathlib import Path

here = Path(__file__).resolve().parent
parent = here / 'apply_storage_proposal.py'
source = parent.read_text('utf-8')
changes = (
    ("WORK=HERE/'archive-proposal-002'", "WORK=HERE/'archive-proposal-003'"),
    ("auth.get('status')!='user_delegated_exact_scope_choice'", "auth.get('status')!='user_authorized_exact_scope_choice'"),
    ("auth.get('user_reply')!='你的优先最高'", "auth.get('user_reply') not in ('允许按清单归档这5个目录','你的优先最高')"),
    ('len(groups)!=8 or len(entries)!=930 or len({os.path.normcase(p) for p in names})!=930',
     'len(groups)!=5 or len(entries)!=451 or len({os.path.normcase(p) for p in names})!=451'),
    ('Only exact eight roots and930 unique files authorized', 'Only exact five roots and451 unique files authorized'),
    ("'selected_files':930", "'selected_files':451"),
    ('exact930_verified_owned_db_representation_replacement', 'exact451_verified_owned_db_representation_replacement'),
)
for old, new in changes:
    if source.count(old) != 1:
        raise RuntimeError('Exact reviewed execution anchor changed')
    source = source.replace(old, new)
target = here / 'apply_storage_proposal_v3.py'
with target.open('x', encoding='utf-8', newline='\n') as out:
    out.write(source)
print({'parent_sha256': hashlib.sha256(parent.read_bytes()).hexdigest(),
       'executor_sha256': hashlib.sha256(target.read_bytes()).hexdigest(),
       'execution_performed': False})
