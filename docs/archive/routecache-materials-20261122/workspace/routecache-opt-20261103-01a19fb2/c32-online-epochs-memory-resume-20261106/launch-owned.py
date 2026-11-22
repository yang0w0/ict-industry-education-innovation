"""Launch each memory-resume controller once and retain exact process ownership."""
from pathlib import Path
from datetime import datetime, timezone
import argparse, hashlib, json, os, subprocess, sys
import psutil

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent


def identity(path):
    path = Path(path)
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(path=str(path), bytes=path.stat().st_size, sha256=digest)


def save(path, value, exclusive=False):
    with path.open('x' if exclusive else 'w', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.flush()
        os.fsync(stream.fileno())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('verify', 'admission', 'admit', 'A1', 'B1', 'B2', 'A2', 'close'))
    action = parser.parse_args().action
    argv = [sys.executable, '-B', str(HERE / 'control.py')]
    if action in ('A1', 'B1', 'B2', 'A2'):
        argv.extend(('run', str(('A1', 'B1', 'B2', 'A2').index(action) + 1)))
    else:
        argv.append(action)
    folder = HERE / 'controller-processes'
    folder.mkdir(exist_ok=True)
    record, log = folder / (action + '.json'), folder / (action + '.log')
    if record.exists() or log.exists():
        raise FileExistsError('Consumed controller is never repeated: ' + action)
    row = dict(action=action, argv=argv, executable=identity(argv[0]), controller=identity(argv[2]),
               wrapper=identity(__file__), wrapper_pid=os.getpid(),
               wrapper_create_time=psutil.Process().create_time(),
               started_at_utc=datetime.now(timezone.utc).isoformat(), state='launching', log=str(log))
    save(record, row, exclusive=True)
    env = dict(os.environ, PYTHONUTF8='1', PYTHONIOENCODING='utf-8', PYTHONDONTWRITEBYTECODE='1')
    with log.open('xb') as output:
        process = subprocess.Popen(argv, cwd=HERE, env=env, stdout=output, stderr=subprocess.STDOUT,
                                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        row.update(pid=process.pid, create_time=psutil.Process(process.pid).create_time(), state='running')
        save(record, row)
        print(json.dumps(dict(action=action, pid=row['pid'], create_time=row['create_time'], state='running')), flush=True)
        code = process.wait()
        output.flush()
        os.fsync(output.fileno())
    alive = False
    try:
        other = psutil.Process(row['pid'])
        alive = other.is_running() and abs(other.create_time() - row['create_time']) < .001
    except psutil.NoSuchProcess:
        pass
    row.update(state='exited', exit_code=code, original_child_still_alive=alive,
               finished_at_utc=datetime.now(timezone.utc).isoformat(), log_identity=identity(log),
               exit_evidence='Popen.wait and exact PID/create_time; service identities remain separately recorded')
    save(record, row)
    print(json.dumps(dict(action=action, exit_code=code, original_child_still_alive=alive)), flush=True)
    raise SystemExit(code)


if __name__ == '__main__':
    main()
