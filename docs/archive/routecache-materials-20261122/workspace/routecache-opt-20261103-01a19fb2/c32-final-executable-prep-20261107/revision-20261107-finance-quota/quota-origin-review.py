"""Read named existing sources only; never import or run inventory/controllers."""
import hashlib
import json
from pathlib import Path
import re
from pypdf import PdfReader

OUT=Path(__file__).resolve().parent
PREP=OUT.parent
ROOT=PREP.parent
OLD=ROOT.parent/'extreme-load-20261101-084255-7e42'
CL10=ROOT.parent/'cl10-20261102-7e42'
TESTS=ROOT.parent/'ict-industry-education-innovation-develop/tests/l3-acceptance'
PDF=ROOT.parent/'ict-industry-education-innovation-develop/docs/reference/competition-problem-07-maas-smart-routing-and-multilevel-cache.pdf'
SOURCES={
 'official_pdf':(PDF,[]),
 'original_budget':(OLD/'budget-plan.json',[(1,5),(27,27),(32,35)]),
 'original_generator_current':(TESTS/'extreme_load.py',[(193,209)]),
 'cl10_protocol':(CL10/'protocol.json',[(150,166)]),
 'cl10_budget':(CL10/'budget-plan.json',[(1,4)]),
 'time_revision':(OLD/'main/user-time-scale-revision.txt',[(1,3),(34,36)]),
 'full_range_requirement':(OLD/'main/user-full-range-requirement.txt',[(1,3),(49,50),(57,57)]),
 'inherited_admission':(ROOT/'admission.py',[(6,13),(21,31)]),
 'dedup_inventory_v1':(ROOT/'storage_inventory.py',[(94,105),(116,140)]),
 'dedup_inventory_v3':(ROOT/'storage_inventory_v3.py',[(119,121),(137,138),(189,195),(234,245)]),
 'dedup_inventory_v5':(ROOT/'storage_inventory_v5.py',[(108,111),(160,163),(247,257),(339,341),(357,363)]),
 'earlier_path_sum_inventory':(TESTS/'semantic_perf.py',[(398,400),(433,449)]),
 'owning_cl10_gate':(CL10/'entry/closed_loop_load_v300.py',[(415,430)]),
 'layout':(PREP/'layout/LAYOUT.json',[]),
 'layout_generator':(PREP/'layout/build_layout.py',[(187,203),(224,232)]),
 'active_admit':(PREP/'executor/admit.py',[]),
 'active_core':(PREP/'executor/core.py',[(139,144)]),
 'active_diagnostic':(PREP/'plans/diagnostic-plan.json',[]),
 'actual_ledger':(ROOT/'load-ledger.jsonl',[]),
}


def identity(path):
    raw=path.read_bytes()
    return {'path':str(path),'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}


def main():
    records={}
    for key,(path,ranges) in SOURCES.items():
        record=identity(path)
        if ranges:
            lines=path.read_text(encoding='utf8').splitlines()
            record['excerpts']=[dict(start_line=a,end_line=z,text='\n'.join(lines[a-1:z])) for a,z in ranges]
        records[key]=record
    pdf=PdfReader(PDF);pages=[];matches=[]
    for i,page in enumerate(pdf.pages,1):
        text=page.extract_text() or ''
        pages.append(dict(page=i,extracted_text_sha256=hashlib.sha256(text.encode()).hexdigest(),text_characters=len(text)))
        matches.extend(dict(page=i,text=line) for line in text.splitlines() if re.search(r'24|32|GiB|\bGB\b|磁盘|存储空间|硬盘',line,re.I))
    layout=json.loads(SOURCES['layout'][0].read_text(encoding='utf8'))
    diag=json.loads(SOURCES['active_diagnostic'][0].read_text(encoding='utf8'))
    projection=layout['planned_projected_gate_bytes'];early=26*1024**3
    assert projection==26888025008 and early==27917287424 and early-projection==1029262416
    for key,(path,_) in SOURCES.items():assert identity(path)['sha256']==records[key]['sha256'],key
    receipt={
      'schema':'routecache_quota_origin_readonly_review_v1','status':'PROPOSAL_ONLY_ACTIVE_QUOTAS_UNCHANGED',
      'sources':records,
      'official_pdf_review':{'pages_reviewed':len(pdf.pages),'page_text_hashes':pages,'matching_lines':matches,
        'numeric_24_32_GiB_disk_cap_found':False,'scope':'Only the supplied official PDF and named user requirements; no claim about unprovided external contracts'},
      'origin_conclusion':{'classification':'historical_engineering_frozen_early_quota',
        'primary_owning_sources':['original_budget','cl10_protocol','cl10_budget'],
        'generator_current_historical_hash_equivalence':'NOT_PROVED for extreme_load.py; owning frozen JSON independently contains24/32',
        'requires_explicit_new_group_amendment':True,'historical_limits_not_rewritten':True},
      'measurement':{'v1_v3_v5':'max(sum_unique_physical_logical,sum_unique_physical_allocated)',
        'not':'sum(max(each_file_logical,each_file_allocated))',
        'earliest_semantic_perf':'records file_id but sums path entries; do not retrofit dedup to that historical function',
        'planning_forecast':'saved stock gate plus conservative row growth and full future reservation; not a fresh inventory',
        'scan_atomic':False},
      'proposal':{'group':'final-executable-prep-20261107','session_nonce':diag['nonce'].replace('-',''),
        'active_early_bytes':24*1024**3,'proposed_group_only_early_bytes':early,
        'unchanged_aggregate_hard_bytes':32*1024**3,'saved_planned_projected_gate_bytes':projection,
        'nominal_planning_margin_bytes':early-projection,'strict_additional_bytes_max':early-projection-1,
        'not_fresh_admission':True,'active_change':False},
      'actions':{'new_inventory_calls':0,'volume_API_calls':0,'services_started':0,'HTTP_requests':0,
        'old_tests_run':0,'ledger_writes':0,'active_source_edits':0,'archive_delete_or_MC_actions':0},
      'source_bytes_unchanged_after_review':True,
      'preparation_failure_retained':{'attempt':1,'error':'Exclusive mkdir found the already root-created revision directory; no existing file touched'}}
    with (OUT/'SOURCE-RECEIPT.json').open('x',encoding='utf8') as stream:json.dump(receipt,stream,ensure_ascii=False,indent=2);stream.write('\n')
    print(json.dumps({'source_receipt':identity(OUT/'SOURCE-RECEIPT.json'),'source_count':len(records),'nominal_margin':early-projection},ensure_ascii=True))


if __name__=='__main__':main()
