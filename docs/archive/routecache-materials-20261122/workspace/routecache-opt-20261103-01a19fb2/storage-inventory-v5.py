"""Contract2 bulk inventory; coherent records and explicit non-atomic limits.

All inventory handles share READ|WRITE|DELETE (7). A scan is not atomic. Any
observed membership, object identity, parent/anchor, type or reparse transition
invalidates the whole scan. File accounting uses one bulk directory record,
never a path stat paired with a different object's handle allocation.
"""
from __future__ import annotations
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import threading
import struct
import contextlib
import time
import storage_inventory_v3 as layout

DEPENDENCY_EXCLUSIONS=layout.DEPENDENCY_EXCLUSIONS
GIB=layout.GIB
SHARE_FLAGS=7
_KERNEL_STATE=threading.local()


class Standard(ctypes.Structure):
    _fields_=[('allocation',ctypes.c_longlong),('end',ctypes.c_longlong),('links',wintypes.DWORD),
              ('delete_pending',ctypes.c_ubyte),('directory',ctypes.c_ubyte)]


class CanonicalMismatch(RuntimeError):pass


def _kernel():
    cached=getattr(_KERNEL_STATE,'kernel',None)
    if cached is not None:return cached
    kernel=layout._kernel()
    kernel.GetFinalPathNameByHandleW.argtypes=[wintypes.HANDLE,wintypes.LPWSTR,wintypes.DWORD,wintypes.DWORD]
    kernel.GetFinalPathNameByHandleW.restype=wintypes.DWORD
    _KERNEL_STATE.kernel=kernel
    return kernel


def _open(kernel,path,*,enumerate_directory=False,pin=False):
    if pin:raise ValueError('v5 never pins a writer with denyDELETE sharing')
    handle=kernel.CreateFileW(layout._native_path(path),0x80|(1 if enumerate_directory else 0),
        SHARE_FLAGS,None,3,0x02000000|0x00200000,None)
    if handle==layout._INVALID:raise ctypes.WinError(ctypes.get_last_error())
    return handle


def _canonical(kernel,handle):
    capacity=32768;buffer=ctypes.create_unicode_buffer(capacity)
    size=kernel.GetFinalPathNameByHandleW(handle,buffer,capacity,0)
    if not size:raise ctypes.WinError(ctypes.get_last_error())
    if size>=capacity:raise RuntimeError('Canonical handle path exceeded bound')
    value=buffer.value
    if value.startswith('\\\\?\\UNC\\'):value='\\\\'+value[8:]
    elif value.startswith('\\\\?\\'):value=value[4:]
    return os.path.normcase(os.path.normpath(value))


def _metadata(kernel,handle,path,canonical=True):
    # Both identity and attributes come from this directory handle; no Standard
    # query is needed for directory accounting, whose bytes are never counted.
    fid=layout._query(kernel,handle,18,layout.FileID)
    basic=layout._query(kernel,handle,0,layout.Basic)
    actual=_canonical(kernel,handle) if canonical else None
    if actual is not None and actual!=os.path.normcase(os.path.normpath(str(path))):
        raise CanonicalMismatch('Handle canonical path differs from requested anchored path: '+actual)
    return dict(path=str(path),identity=[int(fid.volume),int.from_bytes(bytes(fid.file_id),'little')],
        kind='directory' if basic.attributes&16 else 'file',reparse=bool(basic.attributes&1024),
        directory_stamp=(int(basic.written),int(basic.changed),int(basic.attributes)),
        canonical_path=actual,metadata_source='same_directory_handle',same_handle_verified=True,
        share_flags=7,logical_bytes=None,allocated_bytes=None)


def path_witness(path):
    path=Path(os.path.abspath(path));kernel=observed_kernel();handle=_open(kernel,path)
    try:return _metadata(kernel,handle,path)
    finally:kernel.CloseHandle(handle)


def _record(path,record,directory,phase='initial'):
    return dict(path=str(path),identity=record['identity'],kind=record['kind'],reparse=record['reparse'],
        logical_bytes=record['logical_bytes'],allocated_bytes=record['allocated_bytes'],
        metadata_source='same_bulk_directory_record',same_handle_verified=False,
        directory_handle_verified=True,directory_path=directory['path'],directory_identity=directory['identity'],
        record_name=record['name'],enumeration_phase=phase,share_flags=7)


_ENTRY=struct.Struct('<II6q4I16s')

def _enumerate(kernel,handle,volume,check,buffer):
    view=memoryview(buffer).cast('B');records={};first=True
    while True:
        check();kind=20 if first else 19;first=False
        if not kernel.GetFileInformationByHandleEx(handle,kind,buffer,len(buffer)):
            code=ctypes.get_last_error()
            if code==18:break
            raise ctypes.WinError(code)
        offset=0
        while True:
            if offset+_ENTRY.size>len(view):raise RuntimeError('Invalid directory record bounds')
            fields=_ENTRY.unpack_from(view,offset);next_offset=fields[0];length=fields[9]
            if length%2 or offset+_ENTRY.size+length>len(view):raise RuntimeError('Invalid directory name bounds')
            name=view[offset+_ENTRY.size:offset+_ENTRY.size+length].tobytes().decode('utf-16-le')
            if name not in ('.','..'):
                if name in records:raise RuntimeError('Duplicate bulk record name')
                records[name]=dict(name=name,identity=[volume,int.from_bytes(fields[12],'little')],
                    logical_bytes=fields[6],allocated_bytes=fields[7],attributes=fields[8],
                    kind='directory' if fields[8]&16 else 'file',reparse=bool(fields[8]&1024))
            if not next_offset:break
            if next_offset<_ENTRY.size or next_offset%8:raise RuntimeError('Invalid directory next offset')
            offset+=next_offset
    return records

_IO=threading.local()

def new_io():
    return dict(open_calls=0,open_seconds=0.0,metadata_calls=0,metadata_seconds=0.0,
        canonical_calls=0,canonical_seconds=0.0,close_calls=0,close_seconds=0.0,
        api_errors=0,enum_end_calls=0,history_append_attempts=0,history_write_calls=0,
        history_write_bytes=0,history_write_seconds=0.0)

@contextlib.contextmanager
def io_session():
    prior=getattr(_IO,'value',None);value=new_io();_IO.value=value
    try:yield value
    finally:_IO.value=prior

class ObservedKernel:
    def __init__(self,raw,value):self.raw,self.value=raw,value
    def __getattr__(self,name):return getattr(self.raw,name)
    def _call(self,name,category,*args):
        start=time.perf_counter();result=getattr(self.raw,name)(*args)
        self.value[category+'_calls']+=1;self.value[category+'_seconds']+=time.perf_counter()-start
        if name=='CreateFileW' and result==layout._INVALID:self.value['api_errors']+=1
        elif name in ('GetFileInformationByHandleEx','GetFinalPathNameByHandleW') and not result:
            if name=='GetFileInformationByHandleEx' and args[1] in (19,20) and ctypes.get_last_error()==18:self.value['enum_end_calls']+=1
            else:self.value['api_errors']+=1
        return result
    def CreateFileW(self,*args):return self._call('CreateFileW','open',*args)
    def GetFileInformationByHandleEx(self,*args):return self._call('GetFileInformationByHandleEx','metadata',*args)
    def GetFinalPathNameByHandleW(self,*args):return self._call('GetFinalPathNameByHandleW','canonical',*args)
    def CloseHandle(self,*args):return self._call('CloseHandle','close',*args)

def observed_kernel(value=None):
    return ObservedKernel(_kernel(),value if value is not None else getattr(_IO,'value',None) or new_io())

def inventory(roots,exclusions=DEPENDENCY_EXCLUSIONS,*,deadline=None,clock=time.monotonic,
              entry_hook=None,witness_roots=(),directory_hook=None,metadata_hook=None):
    """Facts-only full scan. Hooks are bounded fixture seams, absent by default.

    entry_hook receives the coherent original directory record, not file-handle
    verification. Directory hooks run after the real enumeration handle closes;
    no ordinary-file metadata handle is opened by this inventory. Canonical
    path is verified before directory enumeration and on the post-path check.
    """
    if metadata_hook is not None:raise ValueError('No ordinary-file metadata-hook in v5 record-only scanner')
    started=layout.utc();begin=clock();io=getattr(_IO,"value",None) or new_io();io_before=dict(io);kernel=observed_kernel(io);errors=[];rows=[];seen=set();buffer=ctypes.create_string_buffer(65536)
    roots=tuple(Path(os.path.abspath(p)) for p in roots)
    dynamic=tuple(Path(os.path.abspath(p)) for p in witness_roots)
    excludes=tuple(exclusions);totals=[0,0];aliases=[0,0]
    handles={};handle_stats=dict(share_flags=SHARE_FLAGS,deny_delete_handles=0,opens=0,closes=0,
        maximum_simultaneous=0,maximum_held_seconds=0.0,total_held_seconds=0.0,open_error_counts={})
    initial_anchors={};bulk_directories=0;dynamic_checks=0;anchor_failure=False;anchor_identity_changed=False
    def check():
        if deadline is not None and clock()>=deadline:raise TimeoutError('inventory_deadline_exceeded')
    def open_handle(path,enumerate_directory=False):
        check()
        try:handle=_open(kernel,path,enumerate_directory=enumerate_directory)
        except OSError as error:
            code=str(getattr(error,'winerror',None) or getattr(error,'errno',None))
            handle_stats['open_error_counts'][code]=handle_stats['open_error_counts'].get(code,0)+1;raise
        handles[handle]=time.monotonic();handle_stats['opens']+=1
        handle_stats['maximum_simultaneous']=max(handle_stats['maximum_simultaneous'],len(handles));return handle
    def close_handle(handle):
        if handle is None:return
        held=time.monotonic()-handles.pop(handle);kernel.CloseHandle(handle)
        handle_stats['closes']+=1;handle_stats['total_held_seconds']+=held
        handle_stats['maximum_held_seconds']=max(handle_stats['maximum_held_seconds'],held)
    def fresh(path):
        handle=open_handle(path)
        try:return _metadata(kernel,handle,path)
        finally:close_handle(handle)
    def chain(path):
        values=[];failures=[]
        for component in reversed((Path(path),*Path(path).parents)):
            try:
                value=fresh(component);values.append(dict(path=value['path'],identity=value['identity'],kind=value['kind'],reparse=value['reparse'],canonical_verified=True))
                if value['kind']!='directory' or value['reparse']:
                    failures.append(dict(path=str(component),cause='reparse_or_nondirectory_parent'));break
            except (OSError,RuntimeError,ValueError) as error:
                failures.append(dict(path=str(component),cause='anchor_verification_timeout' if isinstance(error,TimeoutError) else 'anchor_verification_failed',deadline_provenance=isinstance(error,TimeoutError),error=repr(error),os_error=getattr(error,'winerror',None) or getattr(error,'errno',None)));break
        return values,failures
    def same_chain(left,right):
        return len(left)==len(right) and all(a['path']==b['path'] and a['identity']==b['identity']
            and b['kind']=='directory' and not b['reparse'] for a,b in zip(left,right))
    def scope(path):
        matches=[p for p in dynamic if Path(path).is_relative_to(p)]
        return max(matches,key=lambda p:len(p.parts)) if matches else None
    def code(error):return getattr(error,'winerror',None) or getattr(error,'errno',None)
    def failure_cause(error):
        if isinstance(error,TimeoutError):return 'deadline_exceeded'
        if isinstance(error,CanonicalMismatch):return 'canonical_path_mismatch'
        if code(error)==5:return 'permission_denied'
        if code(error)==32:return 'sharing_conflict'
        if code(error) in (2,3):return 'entry_disappeared'
        return 'metadata_io_error'
    def emit(path,cause,error,*,old=None,new=None,old_handle=None,new_handle=None,parents=(),explicit_root=None,absence=False):
        nonlocal anchor_failure,anchor_identity_changed
        active=scope(path);anchor=active or explicit_root
        original=initial_anchors.get(str(anchor),[]) if anchor else []
        current,anchor_errors=chain(anchor) if anchor else ([],[])
        current_parents,parent_errors=chain(Path(path).parent)
        anchors_stable=not anchor_errors and same_chain(original,current)
        if not anchors_stable:
            anchor_failure=True
            if not anchor_errors and original and current and not same_chain(original,current):anchor_identity_changed=True
        errors.append(dict(path=str(path),cause=cause,error=repr(error),os_error=code(error),integrity=False,
            old_witness=old,new_witness=new,target_witness=old,
            old_same_handle=old_handle,new_same_handle=new_handle,
            new_witness_verified=bool(new and(new.get('directory_handle_verified') or new.get('same_handle_verified'))),
            absence_observed=absence,absence_source='verified_complete_directory_enumeration' if absence else None,
            parents_witness=list(parents),current_parents_witness=current_parents,current_parents_errors=parent_errors,
            root_anchor_witnesses=original,current_root_anchor_witnesses=current,anchor_errors=anchor_errors,
            anchors_stable=anchors_stable,active_scope_root=str(active) if active else None,
            retryable_candidate=False,classification='facts_only_default_deny'))
    def current_or_error(path):
        try:return fresh(path),None
        except (OSError,RuntimeError,ValueError) as error:return None,error
    def plain(value,kind):
        if value['reparse']:raise ValueError('reparse_point')
        if value['kind']!=kind:raise ValueError('object_type_changed')
    def directory_now(path,old,parents,root):
        new,error=current_or_error(path)
        if error:
            cause='directory_disappeared' if code(error) in (2,3) else failure_cause(error)
            emit(path,cause,error,old=old,old_handle=old,parents=parents,explicit_root=root);return False
        if new['reparse'] or new['kind']!='directory':
            emit(path,'reparse_point' if new['reparse'] else 'object_type_changed',ValueError('Directory became nonplain'),
                old=old,new=new,old_handle=old,new_handle=new,parents=parents,explicit_root=root);return False
        if new['identity']!=old['identity']:
            emit(path,'directory_identity_mismatch',RuntimeError('Directory pathname now names a different object'),
                old=old,new=new,old_handle=old,new_handle=new,parents=parents,explicit_root=root);return False
        return True
    def file_entry(path,record,parents,root,counts,originals):
        # No ordinary-file metadata handle. Observations remain one coherent
        # directory record; lifecycle evidence comes from verified re-enumeration.
        old=_record(path,record,parents[-1])
        if entry_hook is not None:entry_hook(path,dict(old))
        logical,allocated=record['logical_bytes'],record['allocated_bytes']
        if logical<0 or allocated<0:
            emit(path,'invalid_byte_fields',ValueError('Negative same-record bytes'),old=old,parents=parents,explicit_root=root);return
        counts[0]+=1;counts[1]+=logical;counts[2]+=allocated;key=tuple(record['identity'])
        if key in seen:aliases[0]+=1;aliases[1]+=logical
        else:seen.add(key);counts[3]+=logical;counts[4]+=allocated
    def walk(path,expected,parents,root,counts):
        nonlocal bulk_directories
        handle=None;target=None
        try:
            handle=open_handle(path,True);target=_metadata(kernel,handle,path,canonical=True);plain(target,'directory')
            if expected is not None and target['identity']!=expected['identity']:
                target=_metadata(kernel,handle,path,canonical=True)
                emit(path,'directory_identity_mismatch',RuntimeError('Directory changed before open'),old=expected,new=target,
                    new_handle=target,parents=parents,explicit_root=root);return
            before=target['directory_stamp']
            entries=_enumerate(kernel,handle,target['identity'][0],check,buffer);bulk_directories+=1
                        # Windows can deny ancestor rename even with share7 when a child
            # handle remains open. Never retain enum handles across recursion.
            close_handle(handle);handle=None
            if directory_hook:directory_hook('after_enumeration',path,dict(directory_witness=target,entries={n:_record(path/n,r,target) for n,r in entries.items()},initial_complete=True))
            # Child directory opens still verify expected ID and canonical
            # path. A rotated parent invalidates the scan in the post-open
            # check below, without an extra immediate metadata query here.
            # Parent-chain proof needs the verified identity/type and canonical
            # outcome, not duplicate stamps/unused directory byte placeholders.
            parent_fact=dict(path=target['path'],identity=target['identity'],kind=target['kind'],
                reparse=target['reparse'],canonical_verified=bool(target['canonical_path']))
            children=(*parents,parent_fact);originals={}
            for name,record in entries.items():
                check();child=path/name
                if record['kind']=='directory' and name in excludes:continue
                old=_record(child,record,target)
                if record['reparse']:
                    new,unused=current_or_error(child)
                    emit(child,'reparse_point',ValueError('Enumerated reparse object'),old=old,new=new,new_handle=new,parents=children,explicit_root=root);continue
                if record['kind']=='directory':walk(child,old,children,root,counts)
                else:file_entry(child,record,children,root,counts,originals)
            handle=open_handle(path,True);post=_metadata(kernel,handle,path,canonical=True)
            if post['identity']!=target['identity'] or post['reparse'] or post['kind']!='directory':
                post=_metadata(kernel,handle,path,canonical=True)
                close_handle(handle);handle=None
                emit(path,'directory_identity_mismatch',RuntimeError('Directory changed before final enumeration'),
                    old=target,new=post,old_handle=target,new_handle=post,parents=parents,explicit_root=root);return
            after_stamp=post['directory_stamp']
            after=_enumerate(kernel,handle,target['identity'][0],check,buffer) if after_stamp!=before else None
            close_handle(handle);handle=None
            if after_stamp!=before:
                changes=0
                for name,record in entries.items():
                    if record['kind']=='directory' and name in excludes:continue
                    child=path/name;old=_record(child,record,target)
                    if name not in after:
                        cause='directory_disappeared' if record['kind']=='directory' else 'entry_disappeared'
                        emit(child,cause,RuntimeError('Absent in complete verified directory re-enumeration'),old=old,
                            parents=children,explicit_root=root,absence=True);changes+=1
                    elif any(after[name][key]!=record[key] for key in ('identity','kind','reparse')):
                        current=_record(child,after[name],post,'post')
                        emit(child,'directory_identity_mismatch' if record['kind']=='directory' else 'identity_mismatch',
                            RuntimeError('Coherent second record changed identity/type'),old=old,new=current,
                            parents=children,explicit_root=root);changes+=1
                for name,record in after.items():
                    if name in entries or(record['kind']=='directory' and name in excludes):continue
                    child=path/name;current=_record(child,record,post,'post')
                    emit(child,'directory_added' if record['kind']=='directory' else 'entry_added',
                        RuntimeError('Positive new object directory record'),new=current,parents=children,explicit_root=root);changes+=1
                if not changes:emit(path,'unattributed_directory_change',RuntimeError('Directory stamp changed without stable attributable name/identity delta'),
                    old=target,new=target,old_handle=target,new_handle=target,parents=parents,explicit_root=root)
        except (OSError,RuntimeError,ValueError) as error:
            cause=str(error) if str(error) in ('reparse_point','object_type_changed') else failure_cause(error)
            if code(error) in (2,3):cause='directory_disappeared'
            emit(path,cause,error,old=target or expected,old_handle=target,parents=parents,explicit_root=root)
        finally:close_handle(handle)
    # One anchored identity witness chain per explicit root and active storage;
    # these are metadata observations only, never retained denyDELETE handles.
    for anchor in dict.fromkeys((*roots,*dynamic)):
        values,failures=chain(anchor);initial_anchors[str(anchor)]=values
        if failures:
            anchor_failure=True
            errors.append(dict(path=str(anchor),cause='anchor_verification_timeout' if any(f.get('deadline_provenance') for f in failures) else 'anchor_unverifiable',error=repr(failures),os_error=None,
                integrity=False,old_witness=None,new_witness=None,root_anchor_witnesses=values,
                current_root_anchor_witnesses=values,anchor_errors=failures,anchors_stable=False,
                active_scope_root=None,retryable_candidate=False,classification='facts_only_default_deny'))
    for root in roots:
        counts=[0,0,0,0,0];root_chain=initial_anchors.get(str(root),[])
        if root_chain and root_chain[-1]['path']==str(root) and all(v['kind']=='directory' and not v['reparse'] for v in root_chain):
            walk(root,root_chain[-1],tuple(root_chain[:-1]),root,counts)
        count,logical,allocated,own_l,own_a=counts;totals[0]+=own_l;totals[1]+=own_a
        rows.append(dict(root=str(root),files=count,logical_path_sum_bytes=logical,allocated_path_sum_bytes=allocated,
            unique_logical_bytes=own_l,unique_allocated_bytes=own_a))
        if deadline is not None and clock()>=deadline:break
    for anchor in dict.fromkeys((*roots,*dynamic)):
        current,failures=chain(anchor);prior=initial_anchors.get(str(anchor),[])
        if failures or not same_chain(prior,current):
            anchor_failure=True
            if not failures:anchor_identity_changed=True
            anchor_cause='anchor_verification_timeout' if any(f.get('deadline_provenance') for f in failures) else 'anchor_verification_failed' if failures else 'anchor_identity_mismatch'
            errors.append(dict(path=str(anchor),cause=anchor_cause,error=repr(failures or 'Stable anchor changed'),
                os_error=None,integrity=False,old_witness=prior[-1] if prior else None,new_witness=current[-1] if current else None,
                root_anchor_witnesses=prior,current_root_anchor_witnesses=current,anchor_errors=failures,
                anchors_stable=False,active_scope_root=str(anchor) if anchor in dynamic else None,
                retryable_candidate=False,classification='facts_only_default_deny'))
    if len(rows)!=len(roots):errors.append(dict(path=str(roots[len(rows)]),cause='deadline_exceeded',error='Remaining explicit roots unscanned',
        os_error=None,integrity=False,anchors_stable=False,retryable_candidate=False,classification='facts_only_default_deny'))
    if handles:raise RuntimeError('Inventory handle leak')
    return dict(schema='explicit_roots_windows_inventory_v1',implementation='contract2_reusable_buffer_record_inventory_v5',
        started_at_utc=started,finished_at_utc=layout.utc(),scan_seconds=clock()-begin,scan_is_atomic=False,
        integrity_passed=not errors,complete=not errors,logical_bytes=totals[0] if not errors else None,
        allocated_bytes=totals[1] if not errors else None,gate_bytes=max(totals) if not errors else None,
        partial_logical_bytes=totals[0],partial_allocated_bytes=totals[1],
        partial_semantics='Observed same-record contributions; not a complete current snapshot or a true peak upper bound.',
        hardlink_alias_count=aliases[0],hardlink_alias_logical_bytes=aliases[1],exclusions=list(excludes),roots=rows,errors=errors,
        bulk_directory_count=bulk_directories,dynamic_same_handle_checks=dynamic_checks,
        handle_observations=handle_stats,io_observations={k:io[k]-io_before[k] for k in io},ordinary_file_metadata_opens=0,bulk_buffer_bytes=65536,stable_anchor_violation=anchor_identity_changed,stable_anchor_verification_failed=anchor_failure,
        initial_anchor_witnesses=initial_anchors,
        accounting_source='Original/current fileID/EOF/allocation each come from a verified directory handle record; file records are never marked same_handle_verified.')
