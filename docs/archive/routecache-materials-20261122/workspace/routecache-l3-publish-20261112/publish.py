import datetime
import json
import os
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
review = json.loads((HERE / 'independent-publish-review.json').read_text(encoding='utf-8'))
assert review['all_checks_pass'] is True
env = dict(os.environ, GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='Never')
results = []


def git(repo, *args):
    result = subprocess.run(['git', '-C', str(repo), *args], capture_output=True, env=env)
    if result.returncode:
        raise RuntimeError(result.stderr.decode('utf-8', errors='replace') or result.stdout.decode('utf-8', errors='replace'))
    return result.stdout


def remote_head(repo):
    return git(repo, 'ls-remote', 'origin', 'refs/heads/main').decode().split()[0]


for label, full_name in [('ch15', 'ch15-55/ai-semantic-cache-gateway'),
                         ('yang', 'yang0w0/ict-industry-education-innovation')]:
    staged = json.loads((HERE / (label + '-staged.json')).read_text(encoding='utf-8'))
    repo = Path(staged['repo'])
    assert staged['all_checks_pass']
    assert remote_head(repo) == staged['base_head'], 'Remote changed; inspect before integrating.'
    assert git(repo, 'rev-parse', 'HEAD').decode().strip() == staged['base_head']
    assert git(repo, 'write-tree').decode().strip() == staged['tree']
    assert not git(repo, 'diff')
    commit_output = git(repo, 'commit', '-F', str(HERE / 'commit-message.txt'))
    (HERE / (label + '-commit.log')).write_bytes(commit_output)
    commit = git(repo, 'rev-parse', 'HEAD').decode().strip()
    row = {'repository': full_name, 'branch': 'main', 'parent': staged['base_head'],
           'commit': commit, 'tree': staged['tree'], 'file_count': staged['file_count'],
           'commit_url': 'https://github.com/' + full_name + '/commit/' + commit}
    (HERE / (label + '-committed.json')).write_text(json.dumps(row, indent=2) + '\n', encoding='utf-8')
    pushed = git(repo, 'push', '--porcelain', 'origin', 'HEAD:refs/heads/main')
    (HERE / (label + '-push.log')).write_bytes(pushed)
    assert remote_head(repo) == commit
    assert not git(repo, 'status', '--porcelain')
    row['remote_head_verified'] = True
    row['worktree_clean'] = True
    results.append(row)
    (HERE / 'publication.json').write_text(json.dumps({'at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'all_checks_pass': len(results) == 2, 'repositories': results}, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(row), flush=True)
