"""Pure record evaluator for the adopted typed-mount/accounting/absence contract.

No collector, OS target, volume, process, token, HTTP or scanner call is made.
Graph PASS is explicitly synthetic/historical and cannot establish resource admission.
"""
import copy
import math
import ntpath
from provider import DisabledMeasurementProvider

CONTRACT_SHA256='afbf6803f4b53675458c0932747ddc263d0012f3b4c38e67ad674670c82d1828'
ROOT_SET_SHA256='3c81dbb22a142830e9073a77a7b3ed3be789150750a36a1dd5c616539f239d69'
IO_REPARSE_TAG_MOUNT_POINT=0xA0000003


class InvalidRecord(ValueError):pass


def require(value,message):
    if not value:raise InvalidRecord(message)


def identity(node):
    require(isinstance(node,dict),'object_record_not_mapping')
    value=node.get('identity')
    require(isinstance(value,list) and len(value)==2 and all(isinstance(x,str) and x for x in value),'missing_full_object_identity')
    return tuple(value)


def norm(path):
    require(isinstance(path,str) and path and '\x00' not in path,'invalid_path')
    require('..' not in path.replace('/','\\').split('\\'),'parent_traversal_forbidden')
    return ntpath.normcase(ntpath.normpath(path))


def within(path,root):
    path=norm(path);root=norm(root).rstrip('\\')
    return path==root or path.startswith(root+'\\')


def component(name):
    require(isinstance(name,str) and name not in {'','.','..'} and not any(c in name for c in '\\/:\x00'),
            'invalid_exact_component')
    return name


def nonnegative(value,name):
    require(type(value) is int and value>=0,'unknown_or_invalid_'+name)
    return value


def validate_metadata(node):
    key=identity(node);meta=node.get('metadata',{})
    require(isinstance(meta,dict),'metadata_record_not_mapping')
    require(meta.get('source') in {'same_handle','same_bulk_directory_record'} and meta.get('verified') is True,
            'unverified_or_mixed_metadata_source')
    require(meta.get('read_complete') is True,'short_or_unknown_metadata_read')
    require(meta.get('identity_before')==list(key)==meta.get('identity_after'),'object_identity_changed')
    return key


def absolute_absence_path(path):
    require(isinstance(path,str) and path and '/' not in path and '\x00' not in path,'absence_path_not_absolute_canonical')
    drive,tail=ntpath.splitdrive(path)
    require(len(drive)==2 and drive[0].isalpha() and drive[1]==':' and tail.startswith('\\') and
            ':' not in tail and not any(part in {'.','..'} for part in tail.split('\\')),
            'absence_path_not_absolute_drive_path')
    return norm(path)


def validate_name_lookup(lookup,parent_path,parent_identity,name,child_identity=None,child_path=None):
    require(isinstance(lookup,dict) and lookup.get('complete_reply') is True and
            lookup.get('nonfollowing') is True,'short_or_following_name_lookup')
    require(lookup.get('anchor_identity')==parent_identity and
            absolute_absence_path(lookup.get('anchor_path'))==absolute_absence_path(parent_path),
            'name_lookup_wrong_parent_path_or_identity')
    require(component(lookup.get('queried_name')).casefold()==name.casefold(),'name_lookup_wrong_component')
    queried_path=ntpath.join(parent_path,name)
    require(absolute_absence_path(lookup.get('queried_path'))==absolute_absence_path(queried_path),
            'name_lookup_wrong_queried_path')
    if child_identity is not None:
        require(lookup.get('kind')=='FOUND' and lookup.get('returned_identity')==child_identity and
                absolute_absence_path(lookup.get('resolved_path'))==absolute_absence_path(child_path),
                'ancestor_edge_not_bound_to_child_path_and_identity')


def validate_absence_chain(record,scope_bindings,before,after):
    require(isinstance(scope_bindings,list),'declared_absence_scope_unbound')
    target=absolute_absence_path(record.get('target'))
    declared_target=absolute_absence_path(record.get('declared_scope_target'))
    matches=[scope for scope in scope_bindings if isinstance(scope,dict) and
             absolute_absence_path(scope.get('target_root'))==declared_target]
    require(len(matches)==1 and within(target,matches[0]['target_root']),'declared_absence_scope_unbound')
    scope=matches[0]
    root=absolute_absence_path(record.get('declared_root'))
    require(root==absolute_absence_path(scope.get('anchor_root')),'declared_root_path_mismatch')
    require(scope.get('root_set_reference_sha256')==ROOT_SET_SHA256,'absence_scope_reference_mismatch')
    parent_path=absolute_absence_path(record.get('parent_path'))
    require(within(parent_path,record['declared_root']),'parent_outside_declared_root')
    ancestors=record.get('ancestors')
    require(isinstance(ancestors,list) and ancestors,'ancestor_chain_unknown')
    previous=None
    for ancestor in ancestors:
        require(isinstance(ancestor,dict),'ancestor_record_invalid')
        path=absolute_absence_path(ancestor.get('path'))
        key=ancestor.get('identity_before')
        identity({'identity':key})
        require(key==ancestor.get('identity_after') and ancestor.get('reparse') is False and
                ancestor.get('read_permission')=='GRANTED','ancestor_not_anchored_or_permission_unknown')
        require(path==absolute_absence_path(ancestor.get('canonical_path_before'))==
                absolute_absence_path(ancestor.get('canonical_path_after')),'ancestor_canonical_path_not_bound')
        if previous is None:
            require(path==root and key==scope.get('anchor_identity') and
                    ancestor.get('parent_identity_before') is None and ancestor.get('parent_identity_after') is None and
                    ancestor.get('edge_name') is None,'declared_root_identity_or_path_unbound')
        else:
            name=component(ancestor.get('edge_name'))
            expected=ntpath.join(previous['path'],name)
            require(path==absolute_absence_path(expected) and ntpath.dirname(path)==absolute_absence_path(previous['path']),
                    'ancestor_path_not_next_component')
            require(ancestor.get('parent_identity_before')==previous['identity_before']==
                    ancestor.get('parent_identity_after'),'ancestor_parent_identity_mismatch')
            for moment in ['before','after']:
                validate_name_lookup(ancestor.get('lookup_'+moment),previous['path'],previous['identity_'+moment],
                                     name,key,ancestor['path'])
        previous=ancestor
    require(absolute_absence_path(previous['path'])==parent_path,'ancestor_chain_does_not_end_at_parent')
    for witness in [before,after]:
        require(absolute_absence_path(witness.get('path'))==parent_path==
                absolute_absence_path(witness.get('canonical_path')) and witness.get('identity')==previous['identity_after'],
                'parent_witness_path_or_identity_unbound')


def assess_absence(record,scope_bindings=None):
    """New point-only protocol; changed shared-parent stamp is separately retained."""
    record=record if isinstance(record,dict) else {}
    before=record.get('parent_before',{});after=record.get('parent_after',{})
    before=before if isinstance(before,dict) else {};after=after if isinstance(after,dict) else {}
    result=dict(target=record.get('target'),status='UNKNOWN_MISSING_EXACT_CHILD_RESULT',
        parent_changed=before!=after,parent_identity_same=(before.get('identity')==after.get('identity')
             if before.get('identity') and after.get('identity') else None),
        parent_stamp_before=before.get('directory_stamp'),parent_stamp_after=after.get('directory_stamp'),
        absent_at_two_points=None,continuous_absence=None,continuous_zero_growth=None,actual_writer=None)
    result['missing_evidence']=[key for key in ['declared_root','declared_scope_target','first_missing_component','parent_path','case_semantics','ancestors','queries']
                                if record.get(key) is None]
    try:
        require(record.get('case_semantics')=='DECLARED_CASE_INSENSITIVE','case_or_path_semantics_unknown')
        name=component(record.get('first_missing_component'))
        parent=record.get('parent_path');target=record.get('target')
        require(within(target,ntpath.join(parent,name)),'missing_component_not_on_target_chain')
        require(before.get('identity') and before.get('identity')==after.get('identity'),'parent_identity_changed_or_unknown')
        identity(before);identity(after)
        validate_absence_chain(record,scope_bindings,before,after)
        queries=record.get('queries')
        require(isinstance(queries,list) and len(queries)==2,'missing_exact_child_query')
        for query in queries:
            require(query.get('kind')=='NOT_FOUND' and query.get('os_error') in {2,3},'result_is_not_exact_notfound')
            validate_name_lookup(query,record['parent_path'],before['identity'],name)
            require(type(query.get('at_clock')) in (int,float) and math.isfinite(query['at_clock']) and
                    query.get('clock_domain'),'child_query_clock_unknown')
        require(queries[0]['clock_domain']==queries[1]['clock_domain'] and
                queries[0]['at_clock']<=queries[1]['at_clock'],'query_clock_domain_or_order_mismatch')
        result.update(status='ABSENT_AT_TWO_RECORDED_POINTS_ONLY',absent_at_two_points=True)
    except (InvalidRecord,TypeError,KeyError,AttributeError) as error:
        result['reason']=str(error)
    return result


class GraphEvaluator:
    def __init__(self,records):
        self.records=records;self.nodes=records.get('nodes',{});self.errors=[];self.edges=[]
        self.active=set();self.signatures={};self.host={};self.inner={};self.mounts={};self.reverse={}
        self.mount_backings=set();self.aliases=0;self.edge_limit=records.get('edge_limit',10000)

    def fail(self,code,path):
        self.errors.append(dict(code=str(code),path=path))

    def node(self,node_id):
        require(node_id in self.nodes,'missing_node_or_subtree')
        return self.nodes[node_id]

    def signature(self,node):
        children=node.get('children',[])
        require(isinstance(children,list) and all(isinstance(edge,dict) for edge in children),
                'malformed_directory_membership')
        return (node.get('kind'),node.get('domain'),node.get('logical_bytes'),node.get('allocated_bytes'),
                node.get('footer_sha256'),node.get('volume'),
                tuple((edge.get('name'),tuple(self.node(edge.get('node')).get('identity',[])))
                      for edge in children))

    def mount_chain(self,node,path):
        require(node.get('reparse_kind')=='SUPPORTED_VOLUME_MOUNT','unknown_or_unsupported_reparse')
        candidate=self.records.get('mount_candidates',{}).get(node.get('candidate_key'))
        require(candidate and norm(candidate['mount_path'])==norm(path),'mount_not_exact_candidate')
        chain=node.get('current_chain')
        require(isinstance(chain,dict),'current_target_chain_missing')
        require(all(type(chain.get(key)) is int and 0<=chain[key]<=0xFFFFFFFF for key in
                    ['raw_tag_before','raw_tag','raw_tag_after']),'raw_tag_missing_or_invalid')
        require(chain['raw_tag']==IO_REPARSE_TAG_MOUNT_POINT,'raw_tag_not_supported_mount_point')
        require(chain['raw_tag_before']==chain['raw_tag']==chain['raw_tag_after'],'raw_tag_changed')
        require(chain.get('raw_tag_verified') is True and chain.get('raw_target_complete') is True,
                'raw_reparse_target_or_tag_unknown')
        grant=chain.get('owning_read_scope',{})
        # This is record-model authorization only, never an actual user grant.
        require(grant.get('basis')==self.records['provenance']['kind'] and grant.get('caller_sid'),
                'record_scope_not_bound_to_provenance')
        require(grant.get('exact_mount_path')==candidate['mount_path'],'mount_scope_mismatch')
        require(grant.get('target_path')==candidate.get('target_path'),'typed_target_out_of_owning_scope')
        target=self.node(node.get('target_node'));backing=self.node(chain.get('backing_node'))
        target_id=validate_metadata(target);backing_id=validate_metadata(backing)
        volume=target.get('volume',{});geometry=volume.get('geometry')
        require(volume.get('guid')==candidate.get('target_guid')==chain.get('observed_target_guid'),
                'target_GUID_mismatch')
        require(volume.get('serial')==candidate.get('target_serial')==chain.get('observed_target_serial'),
                'target_serial_mismatch')
        require(geometry and geometry==candidate.get('geometry')==chain.get('observed_geometry'),'target_geometry_mismatch')
        require(type(geometry.get('virtual_bytes')) is int and 16*1024**2<=geometry['virtual_bytes']<=2*1024**3 and
                geometry.get('cluster_bytes')==4096 and geometry.get('filesystem')=='NTFS','unsupported_geometry')
        require(target.get('domain')=='namespace' and target_id[0]==volume.get('key'),'target_volume_identity_mismatch')
        require(chain.get('target_identity_before')==list(target_id)==chain.get('target_identity_after'),
                'target_identity_changed')
        require(chain.get('backing_identity_before')==list(backing_id)==chain.get('backing_identity_after')==
                candidate.get('backing_identity'),'backing_identity_mismatch')
        require(backing.get('kind')=='file' and backing.get('domain')=='host','backing_not_host_file')
        require(chain.get('backing_EOF_bytes')==backing.get('logical_bytes')==candidate.get('backing_EOF_bytes') and
                chain.get('backing_allocated_bytes')==backing.get('allocated_bytes'),'backing_metadata_mismatch')
        footer=backing.get('footer_sha256')
        require(isinstance(footer,str) and len(footer)==64 and all(c in '0123456789abcdef' for c in footer) and footer==candidate.get('footer_sha256')==
                chain.get('backing_footer_sha256'),'backing_footer_unknown_or_mismatch')
        footer_record=chain.get('fixed_footer',{})
        require(footer_record.get('disk_type')==2 and footer_record.get('virtual_bytes')==geometry['virtual_bytes'] and
                footer_record.get('sha256')==footer and backing['logical_bytes']==geometry['virtual_bytes']+512 and
                backing['allocated_bytes']>=backing['logical_bytes'],'fixed_backing_geometry_or_allocation_unproved')
        require(chain.get('raw_target')==chain.get('target_path')==candidate.get('target_path'),'raw_target_path_mismatch')
        require(chain.get('raw_target_before')==chain.get('raw_target')==chain.get('raw_target_after'),
                'raw_target_changed')
        relation=chain.get('volume_backing_relation',{})
        observed_relation=relation.get('before',{})
        require(relation.get('read_complete') is True and observed_relation and observed_relation==relation.get('after') and
                observed_relation.get('physical_device_id') and observed_relation.get('volume_guid')==volume['guid'] and
                observed_relation.get('backing_identity')==list(backing_id),'actual_volume_backing_relation_unknown')
        rights=chain.get('current_rights',{})
        require(all(rights.get(role)=='GRANTED' for role in ['mount','target','backing']) and
                rights.get('caller_sid')==grant['caller_sid'] and rights.get('scope_id')==grant.get('scope_id') and
                grant.get('scope_id') and grant.get('target_guid')==volume['guid'] and
                grant.get('backing_identity')==list(backing_id),'current_permissions_or_scope_unknown')
        bitmap=chain.get('bitmap',{})
        require(bitmap.get('complete') is True and bitmap.get('volume_guid')==volume['guid'] and
                bitmap.get('volume_serial')==volume['serial'] and bitmap.get('short_read') is False,
                'bitmap_short_or_wrong_volume')
        used=nonnegative(bitmap.get('used_bytes'),'bitmap_used_bytes')
        total=nonnegative(bitmap.get('total_bytes'),'bitmap_total_bytes')
        require(0<total<=geometry['virtual_bytes'] and used<=total,'bitmap_exceeds_geometry')
        require(volume['key'] not in self.mounts or self.mounts[volume['key']]['backing']==backing_id,
                'ambiguous_volume_to_backing_mapping')
        require(backing_id not in self.reverse or self.reverse[backing_id]==volume['key'],
                'ambiguous_backing_to_volume_mapping')
        observed_mount=dict(backing=backing_id,bitmap_used_bytes=used,target_identity=target_id)
        require(volume['key'] not in self.mounts or self.mounts[volume['key']]==observed_mount,
                'conflicting_alias_volume_evidence')
        self.mounts[volume['key']]=observed_mount
        self.reverse[backing_id]=volume['key'];self.mount_backings.add(backing_id)
        return node['target_node'],dict(domain='namespace',root=candidate['target_path'],
                                      volume_key=volume['key'],backing=backing_id)

    def walk(self,node_id,path,context):
        key=None;entered=False
        try:
            require(len(self.edges)<self.edge_limit,'graph_edge_budget_exhausted')
            require(within(path,context['root']),'namespace_out_of_scope')
            node=self.node(node_id);key=validate_metadata(node)
            require(node.get('domain')==context['domain'],'object_accounting_domain_mismatch')
            require(key[0]==context['volume_key'],'namespace_volume_crossing_without_typed_mount')
            require(key not in self.active,'namespace_cycle')
            signature=self.signature(node)
            require(key not in self.signatures or self.signatures[key]==signature,'same_identity_conflicting_records')
            if key in self.signatures:self.aliases+=1
            self.signatures[key]=signature
            self.edges.append(dict(path=path,identity=list(key),kind=node.get('kind'),domain=context['domain'],
                                   included_via_container=list(context['backing']) if context.get('backing') else None))
            self.active.add(key);entered=True
            kind=node.get('kind')
            if kind=='reparse':
                target,target_context=self.mount_chain(node,path)
                self.walk(target,target_context['root'],target_context)
            elif kind=='directory':
                enumeration=node.get('enumeration',{})
                children=node.get('children')
                require(isinstance(children,list) and enumeration.get('complete') is True and
                        enumeration.get('short_read') is False,'incomplete_or_short_directory_enumeration')
                names=[component(edge.get('name')) for edge in children]
                require(len(set(name.casefold() for name in names))==len(names),'duplicate_namespace_component')
                require(enumeration.get('observed_names')==names and enumeration.get('entry_count')==len(children),
                        'missing_or_extra_subtree_membership')
                for edge in children:
                    try:
                        child=self.node(edge.get('node'))
                        require(edge.get('witness_identity')==list(identity(child)) and
                                edge.get('read_permission')=='GRANTED','edge_identity_or_permission_unknown')
                        self.walk(edge['node'],ntpath.join(path,edge['name']),context)
                    except (InvalidRecord,KeyError,TypeError,AttributeError) as error:self.fail(error,ntpath.join(path,str(edge.get('name'))))
            elif kind=='file':
                require(node.get('domain')==context['domain'],'file_accounting_domain_mismatch')
                logical=nonnegative(node.get('logical_bytes'),'logical_bytes')
                allocated=nonnegative(node.get('allocated_bytes'),'allocated_bytes')
                if context['domain']=='host':self.host[key]=(logical,allocated)
                else:
                    require(context.get('backing') is not None,'namespace_container_mapping_unknown')
                    self.inner[key]=(logical,allocated,context['backing'])
            else:raise InvalidRecord('unknown_object_kind')
        except (InvalidRecord,KeyError,TypeError,AttributeError) as error:
            self.fail(error,path)
        finally:
            if entered:self.active.remove(key)

    def run(self):
        require(self.records.get('schema')=='TYPED_MOUNT_RECORD_GRAPH_V2','unknown_record_schema')
        require(isinstance(self.nodes,dict),'node_table_not_mapping')
        require(self.records.get('contract_sha256')==CONTRACT_SHA256 and
                self.records.get('root_set_reference_sha256')==ROOT_SET_SHA256,'contract_or33root_reference_mismatch')
        provenance=self.records.get('provenance',{}).get('kind')
        require(provenance in {'SYNTHETIC','SEALED_HISTORY'},'actual_measurement_provider_unavailable')
        roots=self.records.get('roots')
        require(isinstance(roots,list) and roots,'declared_graph_roots_missing')
        require(all(ntpath.isabs(root['path']) and len(ntpath.splitdrive(root['path'])[0])==2 and
                    ntpath.splitdrive(root['path'])[0][1]==':' for root in roots),'host_root_not_absolute_drive_path')
        require(len({norm(root['path']) for root in roots})==len(roots),'duplicate_graph_root')
        for root in roots:
            try:
                node=self.node(root['node']);key=validate_metadata(node)
                require(node.get('domain')=='host','root_cannot_bypass_typed_namespace_mount')
                self.walk(root['node'],root['path'],dict(domain='host',root=root['path'],volume_key=key[0],backing=None))
            except (InvalidRecord,KeyError,TypeError,AttributeError) as error:self.fail(error,root.get('path'))
        for key in self.mount_backings:
            if key not in self.host:self.fail('backing_not_covered_by_actual_host_enumeration',str(key))
        for volume,record in self.mounts.items():
            inner_alloc=sum(value[1] for key,value in self.inner.items() if key[0]==volume)
            if inner_alloc>record['bitmap_used_bytes']:self.fail('namespace_allocated_exceeds_complete_bitmap',volume)
        absence=[assess_absence(row,self.records.get('absence_scope_bindings')) for row in self.records.get('absences',[])]
        for row in absence:
            if row['absent_at_two_points'] is not True:self.fail('exact_child_absence_unknown',row['target'])
        logical=sum(x[0] for x in self.host.values());allocated=sum(x[1] for x in self.host.values())
        namespace_totals=dict(logical_bytes=sum(x[0] for x in self.inner.values()),
                              allocated_bytes=sum(x[1] for x in self.inner.values()))
        complete=not self.errors
        return dict(status=provenance+'_CONTRACT_'+('PASS' if complete else 'FAIL'),provenance=provenance,
            graph_complete=complete,production33_scope_complete=False,formal_admission='NOT_EVALUATED',
            current_resource_measurement=None,continuous_bound=None,frozen_growth_bound=None,actual_quota=None,
            host_stock_bytes=max(logical,allocated) if complete else None,
            host_totals=dict(logical_bytes=logical,allocated_bytes=allocated) if complete else None,
            partial_observed_host=dict(logical_bytes=logical,allocated_bytes=allocated),
            unique_host_files=len(self.host),unique_namespace_files=len(self.inner),alias_observations=self.aliases,
            namespace_file_totals_separate=namespace_totals if complete else None,
            partial_observed_namespace_file_totals=namespace_totals,observed_counts_partial=not complete,
            namespace_not_added_to_host_stock=True,namespace_edges=self.edges,typed_mounts=[
                dict(volume=volume,backing_identity=list(value['backing']),bitmap_used_bytes_separate=value['bitmap_used_bytes'])
                for volume,value in self.mounts.items()],absence_points=absence,errors=self.errors,
            native_or_kernel_or_volume_or_HTTP_calls=0)


def collect(provider=None):
    provider=provider if provider is not None else DisabledMeasurementProvider()
    return GraphEvaluator(provider.snapshot()).run()


def replay_frozen_inventory(window,result):
    """No synthetic target/child records are fabricated from incomplete old witnesses."""
    before={row['path']:row['parent'] for row in window['absent_before']}
    after={row['path']:row['parent'] for row in window['absent_after']}
    points=[assess_absence(dict(target=path,parent_before=parent,parent_after=after.get(path,{})))
            for path,parent in before.items()]
    return dict(status='SEALED_HISTORY_ORIGINAL_FAIL_REPLAY',original_status=result['status'],
        original_errors=copy.deepcopy(result['errors']),original_inventory_complete=window['inventory']['complete'],
        original_inventory_error_count=len(window['inventory']['errors']),
        original_reparse_errors=copy.deepcopy(window['inventory']['errors']),
        exact_child_results=points,new_protocol_actual_child_results_available=False,
        current_target_permission_chain=None,current_complete_totals=None,
        graph_complete=False,production33_scope_complete=False,formal_admission='NOT_EVALUATED',
        original_FAIL_reinterpreted=False,native_or_kernel_or_volume_or_HTTP_calls=0)
