"""Delete-sharing Windows inventory facts; strict noninterference is not established.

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
    if pin:raise ValueError('v4 never pins a writer with denyDELETE sharing')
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


def _metadata(kernel,handle,path):
    witness=layout._witness(kernel,handle,path)
    standard=layout._query(kernel,handle,1,Standard)
    canonical=_canonical(kernel,handle)
    if canonical!=os.path.normcase(os.path.normpath(str(path))):
        raise CanonicalMismatch('Handle canonical path differs from requested anchored path: '+canonical)
    return dict(witness,logical_bytes=int(standard.end),allocated_bytes=int(standard.allocation),
        links=int(standard.links),delete_pending=bool(standard.delete_pending),
        canonical_path=canonical,metadata_source='same_handle',same_handle_verified=True,share_flags=SHARE_FLAGS)


def path_witness(path):
    path=Path(os.path.abspath(path));kernel=_kernel();handle=_open(kernel,path)
    try:return _metadata(kernel,handle,path)
    finally:kernel.CloseHandle(handle)


def _record(path,record):
    return dict(path=str(path),identity=record['identity'],kind=record['kind'],reparse=record['reparse'],
        logical_bytes=record['logical_bytes'],allocated_bytes=record['allocated_bytes'],
        metadata_source='same_bulk_directory_record',same_handle_verified=False)


def inventory(roots,exclusions=DEPENDENCY_EXCLUSIONS,*,deadline=None,clock=time.monotonic,
              entry_hook=None,witness_roots=(),directory_hook=None,metadata_hook=None):
    """Facts-only full scan. Hooks are bounded fixture seams, absent by default.

    entry_hook(path,old_witness) runs after the original same-handle facts have
    been captured and its handle closed. Directory handles never span child
    recursion. directory_hook('after_enumeration',path,facts) runs with only
    that directory handle open, sharing7. metadata_hook is an explicit negative
    fixture seam inside the unavoidable child metadata handle lifetime.
    """
    started=layout.utc();begin=clock();kernel=_kernel();errors=[];rows=[];seen=set()
    roots=tuple(Path(os.path.abspath(p)) for p in roots)
    dynamic=tuple(Path(os.path.abspath(p)) for p in witness_roots)
    excludes=tuple(exclusions);totals=[0,0];aliases=[0,0]
    handles={};handle_stats=dict(share_flags=SHARE_FLAGS,deny_delete_handles=0,opens=0,closes=0,
        maximum_simultaneous=0,maximum_held_seconds=0.0,total_held_seconds=0.0,open_error_counts={})
    initial_anchors={};bulk_directories=0;dynamic_checks=0;anchor_failure=False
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
                value=fresh(component);values.append(value)
                if value['kind']!='directory' or value['reparse']:
                    failures.append(dict(path=str(component),cause='reparse_or_nondirectory_parent'));break
            except (OSError,RuntimeError,ValueError) as error:
                failures.append(dict(path=str(component),error=repr(error),os_error=getattr(error,'winerror',None) or getattr(error,'errno',None)));break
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
        if code(error) in (2,3):return 'entry_disappeared'
        return 'metadata_io_error'
    def emit(path,cause,error,*,old=None,new=None,old_handle=None,new_handle=None,parents=(),explicit_root=None):
        nonlocal anchor_failure
        active=scope(path);anchor=active or explicit_root
        original=initial_anchors.get(str(anchor),[]) if anchor else []
        current,anchor_errors=chain(anchor) if anchor else ([],[])
        current_parents,parent_errors=chain(Path(path).parent)
        anchors_stable=not anchor_errors and same_chain(original,current)
        if not anchors_stable:anchor_failure=True
        errors.append(dict(path=str(path),cause=cause,error=repr(error),os_error=code(error),integrity=False,
            old_witness=old,new_witness=new,target_witness=old,
            old_same_handle=old_handle,new_same_handle=new_handle,
            new_witness_verified=bool(new and new.get('same_handle_verified')),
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
        nonlocal dynamic_checks
        old=_record(path,record);old_handle=None;prior=None
        try:
            if scope(path):
                dynamic_checks+=1
                try:
                    old_handle=open_handle(path);prior=_metadata(kernel,old_handle,path);plain(prior,'file')
                except (OSError,RuntimeError,ValueError) as error:
                    close_handle(old_handle);old_handle=None
                    cause='reparse_point' if str(error)=='reparse_point' else failure_cause(error)
                    emit(path,cause,error,old=old,new=prior,old_handle=None,new_handle=prior,parents=parents,explicit_root=root);return
                if prior['identity']!=old['identity']:
                    close_handle(old_handle);old_handle=None
                    emit(path,'identity_mismatch',RuntimeError('Original entry already replaced before handle validation'),
                        old=old,new=prior,new_handle=prior,parents=parents,explicit_root=root);return
                originals[str(path)]=prior
                if metadata_hook:metadata_hook(path,dict(prior))
                close_handle(old_handle);old_handle=None
            if entry_hook is not None:entry_hook(path,dict(prior or old))
            if scope(path):
                current,error=current_or_error(path)
                if error:
                    emit(path,failure_cause(error),error,old=old,old_handle=prior,parents=parents,explicit_root=root);return
                if current['reparse'] or current['kind']!='file':
                    emit(path,'reparse_point' if current['reparse'] else 'object_type_changed',ValueError('Current file is nonplain'),
                        old=old,new=current,old_handle=prior,new_handle=current,parents=parents,explicit_root=root);return
                if current['identity']!=old['identity']:
                    emit(path,'identity_mismatch',RuntimeError('Atomic replacement observed without blocking writer'),
                        old=old,new=current,old_handle=prior,new_handle=current,parents=parents,explicit_root=root);return
            logical,allocated=record['logical_bytes'],record['allocated_bytes']
            if logical<0 or allocated<0:raise ValueError('negative_same_record_byte_fields')
            counts[0]+=1;counts[1]+=logical;counts[2]+=allocated;key=tuple(record['identity'])
            if key in seen:aliases[0]+=1;aliases[1]+=logical
            else:seen.add(key);counts[3]+=logical;counts[4]+=allocated
        except (OSError,RuntimeError,ValueError) as error:
            emit(path,failure_cause(error),error,old=old,old_handle=prior,parents=parents,explicit_root=root)
        finally:close_handle(old_handle)
    def walk(path,expected,parents,root,counts):
        nonlocal bulk_directories
        handle=None;target=None
        try:
            handle=open_handle(path,True);target=_metadata(kernel,handle,path);plain(target,'directory')
            if expected is not None and target['identity']!=expected['identity']:
                emit(path,'directory_identity_mismatch',RuntimeError('Directory changed before open'),old=expected,new=target,
                    new_handle=target,parents=parents,explicit_root=root);return
            before=layout._directory_stamp(kernel,handle)
            entries=layout._enumerate(kernel,handle,target['identity'][0],check);bulk_directories+=1
            if directory_hook:directory_hook('after_enumeration',path,dict(directory_witness=target,entries={n:_record(path/n,r) for n,r in entries.items()}))
            # Windows can deny ancestor rename even with share7 when a child
            # handle remains open. Never retain enum handles across recursion.
            close_handle(handle);handle=None
            # Child directory opens still verify expected ID and canonical
            # path. A rotated parent invalidates the scan in the post-open
            # check below, without an extra immediate metadata query here.
            children=(*parents,target);originals={}
            for name,record in entries.items():
                check();child=path/name
                if record['kind']=='directory' and name in excludes:continue
                old=_record(child,record)
                if record['reparse']:
                    new,unused=current_or_error(child)
                    emit(child,'reparse_point',ValueError('Enumerated reparse object'),old=old,new=new,new_handle=new,parents=children,explicit_root=root);continue
                if record['kind']=='directory':walk(child,old,children,root,counts)
                else:file_entry(child,record,children,root,counts,originals)
            handle=open_handle(path,True);post=_metadata(kernel,handle,path)
            if post['identity']!=target['identity'] or post['reparse'] or post['kind']!='directory':
                close_handle(handle);handle=None
                emit(path,'directory_identity_mismatch',RuntimeError('Directory changed before final enumeration'),
                    old=target,new=post,old_handle=target,new_handle=post,parents=parents,explicit_root=root);return
            after_stamp=layout._directory_stamp(kernel,handle)
            after=layout._enumerate(kernel,handle,target['identity'][0],check) if after_stamp!=before else None
            close_handle(handle);handle=None
            if after_stamp!=before:
                changes=0
                for name,record in entries.items():
                    if record['kind']=='directory' and name in excludes:continue
                    child=path/name;old=_record(child,record)
                    if name not in after:
                        current,error=current_or_error(child)
                        if current is not None:
                            emit(child,'directory_identity_mismatch' if record['kind']=='directory' else 'identity_mismatch',
                                RuntimeError('Entry changed again during membership verification'),old=old,new=current,
                                old_handle=originals.get(str(child)),new_handle=current,parents=children,explicit_root=root)
                        else:
                            cause='directory_disappeared' if record['kind']=='directory' else 'entry_disappeared'
                            emit(child,cause,error or FileNotFoundError(2,'Entry disappeared',str(child)),old=old,
                                old_handle=originals.get(str(child)),parents=children,explicit_root=root)
                        changes+=1
                    elif any(after[name][key]!=record[key] for key in ('identity','kind','reparse')):
                        current,error=current_or_error(child)
                        emit(child,'directory_identity_mismatch' if record['kind']=='directory' else 'identity_mismatch',
                            error or RuntimeError('Membership identity/type changed'),old=old,new=current,
                            old_handle=originals.get(str(child)),new_handle=current,parents=children,explicit_root=root);changes+=1
                for name,record in after.items():
                    if name in entries or(record['kind']=='directory' and name in excludes):continue
                    child=path/name;current,error=current_or_error(child)
                    cause='directory_added' if record['kind']=='directory' else 'entry_added'
                    emit(child,cause,error or RuntimeError('Entry added after original enumeration'),new=current,
                        new_handle=current,parents=children,explicit_root=root);changes+=1
                if not changes:emit(path,'unattributed_directory_change',RuntimeError('Directory stamp changed without stable attributable name/identity delta'),
                    old=target,new=target,old_handle=target,new_handle=target,parents=parents,explicit_root=root)
            directory_now(path,target,parents,root)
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
            errors.append(dict(path=str(anchor),cause='anchor_unverifiable',error=repr(failures),os_error=None,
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
            errors.append(dict(path=str(anchor),cause='anchor_identity_mismatch',error=repr(failures or 'Stable anchor changed'),
                os_error=None,integrity=False,old_witness=prior[-1] if prior else None,new_witness=current[-1] if current else None,
                root_anchor_witnesses=prior,current_root_anchor_witnesses=current,anchor_errors=failures,
                anchors_stable=False,active_scope_root=str(anchor) if anchor in dynamic else None,
                retryable_candidate=False,classification='facts_only_default_deny'))
    if len(rows)!=len(roots):errors.append(dict(path=str(roots[len(rows)]),cause='deadline_exceeded',error='Remaining explicit roots unscanned',
        os_error=None,integrity=False,anchors_stable=False,retryable_candidate=False,classification='facts_only_default_deny'))
    if handles:raise RuntimeError('Inventory handle leak')
    return dict(schema='explicit_roots_windows_inventory_v1',implementation='nonblocking_bulk_same_record_inventory_v4',
        started_at_utc=started,finished_at_utc=layout.utc(),scan_seconds=clock()-begin,scan_is_atomic=False,
        integrity_passed=not errors,complete=not errors,logical_bytes=totals[0] if not errors else None,
        allocated_bytes=totals[1] if not errors else None,gate_bytes=max(totals) if not errors else None,
        partial_logical_bytes=totals[0],partial_allocated_bytes=totals[1],
        partial_semantics='Observed same-record contributions; not a complete current snapshot or a true peak upper bound.',
        hardlink_alias_count=aliases[0],hardlink_alias_logical_bytes=aliases[1],exclusions=list(excludes),roots=rows,errors=errors,
        bulk_directory_count=bulk_directories,dynamic_same_handle_checks=dynamic_checks,
        handle_observations=handle_stats,stable_anchor_violation=anchor_failure,
        initial_anchor_witnesses=initial_anchors,
        accounting_source='Same bulk record fileID/EOF/allocation, with additional original/current same-handle identity/type facts; no stat/handle splice.')
