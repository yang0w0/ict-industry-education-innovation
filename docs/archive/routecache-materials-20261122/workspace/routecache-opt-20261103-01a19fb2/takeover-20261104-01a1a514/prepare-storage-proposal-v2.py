"""Preserve failed v1; select only the eight still-populated inventoried trees."""
import hashlib
import inspect
from pathlib import Path
import prepare_storage_proposal as prior

expected = 'ad408adf10e991ee1fa32e2dc427f37d5deffb86fd59fd86bbc995d86b1cd093'
if hashlib.sha256(Path(prior.__file__).read_bytes()).hexdigest()!=expected:
    raise RuntimeError('Pinned copies-only preparer changed')
prior.WORK = prior.HERE/'archive-proposal-002'
source = inspect.getsource(prior.main)
anchor = "selected = audit['closed_DB_archive_candidates'][:8]"
if source.count(anchor)!=1:
    raise RuntimeError('Exact selection anchor changed')
source = source.replace(anchor,"selected = [audit['closed_DB_archive_candidates'][i] for i in (1,3,5,6,7,8,9,10)]")
exec(compile(source,__file__+'::copies-only-exact-eight','exec'),prior.__dict__)
if __name__=='__main__':
    with prior.bench.dispatch_guard('copies_only_closed_db_proposal_v2'):
        prior.main()
