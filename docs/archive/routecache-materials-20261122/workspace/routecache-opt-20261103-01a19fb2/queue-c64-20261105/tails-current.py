"""Apply the identical closed-request tail attribution to the new AB/BA arms."""
import gzip
import json
from pathlib import Path
import types

HERE=Path(__file__).resolve().parent
source=(HERE/'tails.py').read_text('utf-8')
changes={"for index in (2,3,5,8,9,12):":"for index in (1,2,3,4,5,6):",
         "BASE/f'ov05/a{index:02d}/batches/c064-gateway'":"BASE/(f'q25f3/a{index-4:02d}/batches/c064-gateway' if index>4 else f'{\"q25r2\" if index in (3,4) else \"q25\"}/a{index:02d}/batches/c064-gateway')",
         "BASE/f'overhead-c64-20261105/arm-{index:02d}/requests.csv'":"HERE/f'arm-{index:02d}/requests.csv'",
         "HERE/'queue-requests.csv'":"HERE/'candidate-queue-requests.csv'",
         "HERE/'queue-tail-evidence.json'":"HERE/'candidate-tail-evidence.json'",
         "bindings[str(source)]=sha(source)":"bindings[str(source if source.exists() else Path(str(source)+'.gz'))]=sha(source if source.exists() else Path(str(source)+'.gz'))"}
for old,new in changes.items():
    assert source.count(old)==1,old
    source=source.replace(old,new)
module=types.ModuleType('_queue_current_tails');module.__file__=str(HERE/'tails.py')
exec(compile(source,str(__file__)+'::same-tail-method','exec'),module.__dict__)
def read(path):
    path=Path(path)
    if not path.exists():path=Path(str(path)+'.gz')
    with (gzip.open(path,'rt',encoding='utf-8') if path.suffix=='.gz' else path.open(encoding='utf-8')) as f:return json.load(f)
module.read=read
if __name__=='__main__':module.main()
