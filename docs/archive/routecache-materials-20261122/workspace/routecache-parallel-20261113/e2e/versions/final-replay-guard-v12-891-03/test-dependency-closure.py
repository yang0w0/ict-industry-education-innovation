"""Offline exact-cache checksum, recursion, gap and trust controls; never Go."""
import copy,json
from pathlib import Path
from prepare import ROOT,read,save,sha
import dependency_closure as d

report=read(ROOT/'DEPENDENCY-CLOSURE-INVENTORY.json');proof=read(ROOT/'DEPENDENCY-INITIAL-GRAPH.json')
private=ROOT/'runtime/modcache';positive=[];negative=[]
nodes={(n['module'],n['version']):n for n in report['nodes']}
assert report['root_require_count']==13 and report['source_go_mod_files']==['go.mod']
assert proof['loaded_count']==14 and not proof['errors']
positive.append('one root go.mod/13 declarations/17 logical modules; initial pruned graph14 versions')
for key in map(tuple,proof['loaded_mod_versions']):
    node=nodes[key];path=private/'cache/download'/d.escape(key[0])/'@v'/(d.escape(key[1])+'.mod')
    assert path.is_file() and sha(path)==node['selected_mod']['sha256'] and d.h1_mod(path.read_bytes())==node['expected_mod_h1']
positive.append('all14 initial graph .mod bytes and trusted go.sum h1 match')
source_count=0
for requirement in report['root_mod']['require']:
    key=tuple(requirement);directory=private/d.module_rel(*key)
    if directory.is_dir():
        assert d.h1_source(directory,*key)==nodes[key]['expected_source_zip_h1'],key
        source_count+=1
assert source_count==12
positive.append('12 existing root dependency source trees match trusted module h1; procfs source absence remains explicit')
check=('gopkg.in/check.v1','v0.0.0-20161208181325-20d25e280405')
check_path=private/'cache/download'/d.escape(check[0])/'@v'/(check[1]+'.mod')
assert sha(check_path)=='5c306e0d633cd66a11b40e2e5fbbc6da42110db7d72ea3c1524ceb45ee40c33f'
assert check in map(tuple,proof['loaded_mod_versions'])
positive.append('actual yaml old-check requirement recursively reached and repaired with exact pinned bytes')
assert len(report['missing_recursive_mod'])==22 and len(report['unverified_recursive_mod'])==2
for gap in report['unverified_recursive_mod']:
    path=private/'cache/download'/d.escape(gap['module'])/'@v'/(d.escape(gap['version'])+'.mod')
    assert not path.exists()
positive.append('65 historical nodes retain22 missing+2 unanchored gaps; unanchored metadata not staged')
provenance=read(ROOT/'DEPENDENCY-COPY-PROVENANCE.json')
assert len(provenance['added_relative_to_frozen02'])==56
for item in provenance['copies']:
    assert sha(item['source'])==item['sha256']==sha(private/item['destination_relative'])
positive.append('56 added metadata files have local source/destination byte provenance')
assert len(read(ROOT/'DEPENDENCIES-SHA256.json')['files'])==2197
assert len(read(ROOT/'DEPENDENCY-PRIVATE-AVAILABILITY.json')['nodes'])==65
positive.append('private2197-file inventory and separate source/zip/info/mod availability explicit')
fixture=d.parse_mod(b'module "example.com/root"\ngo 1.27.4\nrequire (\n "example.com/dep" v1.2.3 // indirect\n)\n')
assert fixture['require']==[['example.com/dep','v1.2.3']]
positive.append('quoted module/require and comments handled without running Go')
bad=copy.deepcopy(report)
for node in bad['nodes']:
    if (node['module'],node['version'])==check:node['selected_mod']=None
assert d.initial_graph(bad)['errors'];negative.append('removing required old-check .mod refuses initial closure')
assert d.h1_mod(check_path.read_bytes()+b'\n//tampered\n')!=nodes[check]['expected_mod_h1']
negative.append('mutated cached .mod fails exact go.sum checksum')
for label,module,version in [('path traversal','../escape','v1.0.0'),('version traversal','example.com/safe','../escape')]:
    try:d.module_rel(module,version)
    except AssertionError:negative.append(label+' rejected')
    else:raise AssertionError(label+' accepted')
for label,raw in [('missing require version',b'module example.com/root\nrequire example.com/dep\n'),
                  ('unknown directive',b'module example.com/root\nunknown example\n'),
                  ('unclosed block',b'module example.com/root\nrequire (\n')]:
    try:d.parse_mod(raw)
    except (AssertionError,ValueError):negative.append(label+' rejected')
    else:raise AssertionError(label+' accepted')
result={'status':'PASS_OFFLINE_DEPENDENCY_CONTROLS','positive':positive,'negative':negative,
        'positive_count':len(positive),'negative_count':len(negative),'Go_network_Job':'NOT_RUN',
        'full_recursive_historical_closure':'INCOMPLETE_EXPLICIT22_MISSING_2_UNANCHORED',
        'actual_CGO0_and_CGO1_package_graph':'UNKNOWN_NOT_RUN','source891_go_mod_go_sum_modified':False}
save(ROOT/'DEPENDENCY-OFFLINE-CONTROLS.json',result);print(json.dumps(result))
