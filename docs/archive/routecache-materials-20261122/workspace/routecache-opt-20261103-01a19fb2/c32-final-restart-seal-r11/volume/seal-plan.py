"""Pure UTF-8 plan generation; no Windows API, process or admission change."""
import argparse
import json
from pathlib import Path
from scope import MOUNT_ROOT, TOOLS, digest, validate_plan, verify_tools

HERE=Path(__file__).resolve().parent


def generate():
    source=HERE.parent/'layout'/'volume-plan.json'
    plan=json.loads(source.read_text(encoding='utf-8'))
    execution=Path(__file__).resolve().parents[2]/'c32-final-execution-r11-20261108'
    plan.update(execution_root=str(execution),backing_root=str(execution/'disks'),mount_root=str(MOUNT_ROOT),
        execution_admission='NOT_APPROVED_NO_GO_SPACE',layout_plan_sha256=digest(source),
        ordinary_user_sid='S-1-5-21-579795416-3976474933-1047004540-1001',
        ordinary_user_sid_source='Parent read-only whoami /user; leader\\33719; no token change; future helper must verify same UAC user',
        path_origin='Path(__file__).resolve().parents[2]; UTF-8 JSON read/write; no shell-encoded path literal',
        tool_sha256={name:digest(HERE/name) for name in sorted(TOOLS)})
    for row in plan['volumes']:
        row['backing_path']=str(execution/'disks'/(row['phase_id']+'-'+row['kind']+'.vhd'))
        row['mount_path']=str(MOUNT_ROOT/row['phase_id']/row['kind'])
    validate_plan(plan);verify_tools(plan,HERE)
    return plan


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.output.exists():raise FileExistsError('Plan generation never overwrites a prior receipt; preserve it explicitly first')
    a.output.write_text(json.dumps(generate(),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'status':'GENERATED_NOT_APPROVED','sha256':digest(a.output),'no_api_called':True}))


if __name__=='__main__':main()
