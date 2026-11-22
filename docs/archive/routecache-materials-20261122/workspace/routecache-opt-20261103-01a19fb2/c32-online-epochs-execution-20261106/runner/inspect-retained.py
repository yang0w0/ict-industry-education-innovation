from pathlib import Path
import importlib.util,sys,inspect,json,os,ast,dis
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
OLD=ROOT/'c32-toolchain-fixed-20261106/runner-src'
sys.dont_write_bytecode=True
sys.path.insert(0,str(OLD))
spec=importlib.util.spec_from_file_location('_execution_inspect_fixed',OLD/'run.py');fixed=importlib.util.module_from_spec(spec);spec.loader.exec_module(fixed)
def source(f):
    try:return inspect.getsource(f)
    except (OSError,IndexError):
        for value in f.__globals__.values():
            if isinstance(value,str) and 'def '+f.__name__+'(' in value:
                try:
                    for n in ast.walk(ast.parse(value)):
                        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==f.__name__ and n.lineno==f.__code__.co_firstlineno:return ast.get_source_segment(value,n)
                except SyntaxError:pass
        return 'SOURCE_NOT_RESOLVED\n'+dis.Bytecode(f).dis()
with patch('subprocess.Popen',side_effect=AssertionError('offline process forbidden')):
    m=fixed.retained();g=m.graph('P')
    rows=[]
    for cls in g.Stack.__mro__:
        methods={}
        for name in ('__init__','start_dependencies','start_arm','prime','set_role','_gateway_config','_spawn','snapshot','close'):
            if name in cls.__dict__ and inspect.isfunction(cls.__dict__[name]):
                f=cls.__dict__[name]
                methods[name]={'filename':f.__code__.co_filename,'source':source(f)}
        rows.append({'class':cls.__name__,'module':cls.__module__,'methods':methods})
    result={'graph_source':source(m.graph),'mro':rows,'g_keys':list(vars(g)),'m_keys':list(vars(m)),
        'g_native_module':getattr(g.native,'__file__',None),'services_started':0}
Path(__file__).with_name('retained-inspection.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'classes':[r['class'] for r in rows],'g_keys':result['g_keys'],'native':result['g_native_module']}))
