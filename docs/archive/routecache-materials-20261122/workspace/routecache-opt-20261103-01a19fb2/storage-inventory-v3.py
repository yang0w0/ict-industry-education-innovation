"""Windows bulk directory inventory with coherent per-record accounting.

No cached root totals. Every directory is enumerated on every scan. Names,
128-bit file identity, EOF and allocation come from one kernel directory record.
Pinned plain directory handles prevent parent rename/reparse replacement while
their children are visited. A changed directory is re-enumerated locally to
report observed additions, removals and replacements, never silently accepted.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import datetime as dt
import os
from pathlib import Path
import struct
import time

DEPENDENCY_EXCLUSIONS = ('venv', 'tiktoken-cache', 'uv-cache')
GIB = 1024 ** 3
_REPARSE = 0x400
_DIRECTORY = 0x10
_INVALID = ctypes.c_void_p(-1).value
_ENTRY = struct.Struct('<II6q4I16s')


class FileID(ctypes.Structure):
    _fields_ = [('volume', ctypes.c_ulonglong), ('file_id', ctypes.c_ubyte * 16)]


class AttributeTag(ctypes.Structure):
    _fields_ = [('attributes', wintypes.DWORD), ('tag', wintypes.DWORD)]


class Basic(ctypes.Structure):
    _fields_ = [('created', ctypes.c_longlong), ('accessed', ctypes.c_longlong),
                ('written', ctypes.c_longlong), ('changed', ctypes.c_longlong),
                ('attributes', wintypes.DWORD)]


def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def _kernel():
    if os.name != 'nt':raise RuntimeError('Windows inventory requires Windows')
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,
                                  ctypes.c_void_p,wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE]
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.GetFileInformationByHandleEx.argtypes = [wintypes.HANDLE,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD]
    kernel.GetFileInformationByHandleEx.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    return kernel


def _native_path(path):
    value = str(path)
    if value.startswith('\\\\?\\'):return value
    if value.startswith('\\\\'):return '\\\\?\\UNC\\' + value[2:]
    return '\\\\?\\' + value


def _open(kernel,path,*,enumerate_directory=False,pin=False):
    # OPEN_REPARSE_POINT applies to the final component; pinned verified parents
    # prevent an intermediate component changing after its own verification.
    handle = kernel.CreateFileW(_native_path(path),0x80 | (1 if enumerate_directory else 0),
                                3 if pin else 7,None,3,0x02000000 | 0x00200000,None)
    if handle == _INVALID:raise ctypes.WinError(ctypes.get_last_error())
    return handle


def _query(kernel,handle,kind,structure):
    value = structure()
    if not kernel.GetFileInformationByHandleEx(handle,kind,ctypes.byref(value),ctypes.sizeof(value)):
        raise ctypes.WinError(ctypes.get_last_error())
    return value


def _witness(kernel,handle,path):
    file_id = _query(kernel,handle,18,FileID)
    attributes = _query(kernel,handle,9,AttributeTag)
    return dict(path=str(path),identity=[int(file_id.volume),int.from_bytes(bytes(file_id.file_id),'little')],
                kind='directory' if attributes.attributes & _DIRECTORY else 'file',
                reparse=bool(attributes.attributes & _REPARSE))


def path_witness(path):
    """Fresh same-handle identity/type without following the final reparse point."""
    path = Path(os.path.abspath(path));kernel = _kernel();handle = _open(kernel,path)
    try:return _witness(kernel,handle,path)
    finally:kernel.CloseHandle(handle)


def _directory_stamp(kernel,handle):
    value = _query(kernel,handle,0,Basic)
    return int(value.written),int(value.changed),int(value.attributes)


def _enumerate(kernel,handle,volume,check_deadline):
    records = {};buffer = ctypes.create_string_buffer(64 * 1024);first=True
    while True:
        check_deadline()
        kind=20 if first else 19;first=False
        if not kernel.GetFileInformationByHandleEx(handle,kind,buffer,len(buffer)):
            code=ctypes.get_last_error()
            if code==18:break  # ERROR_NO_MORE_FILES
            raise ctypes.WinError(code)
        offset=0
        while True:
            if offset+_ENTRY.size>len(buffer):raise RuntimeError('Invalid bulk directory record bounds')
            fields=_ENTRY.unpack_from(buffer,offset)
            next_offset=fields[0];name_length=fields[9]
            if name_length % 2 or offset+_ENTRY.size+name_length>len(buffer):
                raise RuntimeError('Invalid bulk directory filename bounds')
            name=buffer.raw[offset+_ENTRY.size:offset+_ENTRY.size+name_length].decode('utf-16-le')
            if name not in ('.','..'):
                if name in records:raise RuntimeError('Duplicate name in bulk directory enumeration')
                records[name]=dict(name=name,identity=[volume,int.from_bytes(fields[12],'little')],
                    logical_bytes=fields[6],allocated_bytes=fields[7],attributes=fields[8],
                    kind='directory' if fields[8] & _DIRECTORY else 'file',reparse=bool(fields[8] & _REPARSE))
            if not next_offset:break
            if next_offset<_ENTRY.size or next_offset % 8:raise RuntimeError('Invalid bulk directory next offset')
            offset+=next_offset
    return records


def inventory(roots, exclusions=DEPENDENCY_EXCLUSIONS, *, deadline=None, clock=time.monotonic,
              entry_hook=None, witness_roots=()):
    """Full explicit-root scan. Errors invalidate all complete byte fields.

    entry_hook(path,record_witness) is a synchronous fixture seam, absent in
    production. witness_roots requests extra identity/type checks for currently
    authorized dynamic files, not a restriction on the roots being inventoried.
    """
    started=utc();begin=clock();kernel=_kernel();seen=set();rows=[];errors=[]
    totals=[0,0];alias_count=alias_bytes=0;bulk_directories=dynamic_checks=0
    exclusions=tuple(exclusions)
    roots=[Path(os.path.abspath(p)) for p in roots]
    dynamic=tuple(Path(os.path.abspath(p)) for p in witness_roots)
    def check_deadline():
        if deadline is not None and clock()>=deadline:raise TimeoutError('inventory_deadline_exceeded')
    def error(path,cause,exception,*,target=None,parents=(),retry=False):
        code=getattr(exception,'winerror',None) or getattr(exception,'errno',None)
        errors.append(dict(path=str(path),cause=cause,error=repr(exception),os_error=code,
            integrity=False,target_witness=target,parents_witness=list(parents),retryable_candidate=retry))
    def classify(exception):
        code=getattr(exception,'winerror',None) or getattr(exception,'errno',None)
        if isinstance(exception,TimeoutError):return 'deadline_exceeded'
        if code==5:return 'permission_denied'
        if code in (2,3):return 'entry_disappeared'
        return 'metadata_io_error'
    def plain(witness,directory):
        if witness['reparse']:raise ValueError('reparse_point')
        if witness['kind']!=('directory' if directory else 'file'):raise ValueError('object_type_changed')
    def walk(path,expected,parents,counts):
        nonlocal alias_count,alias_bytes,bulk_directories,dynamic_checks
        handle=None;target=None
        try:
            check_deadline();handle=_open(kernel,path,enumerate_directory=True,pin=True)
            target=_witness(kernel,handle,path);plain(target,True)
            if expected is not None and target['identity']!=expected['identity']:
                error(path,'directory_identity_mismatch',RuntimeError('Directory replaced after enumeration'),target=expected,parents=parents);return
            chain=(*parents,target);before_stamp=_directory_stamp(kernel,handle)
            entries=_enumerate(kernel,handle,target['identity'][0],check_deadline);bulk_directories+=1
            for name,record in entries.items():
                check_deadline();child=path/name
                if record['kind']=='directory' and name in exclusions:continue
                witness=dict(path=str(child),identity=record['identity'],kind=record['kind'],reparse=record['reparse'])
                if record['reparse']:
                    error(child,'reparse_point',ValueError('reparse point requires explicit review'),target=witness,parents=chain);continue
                if record['kind']=='directory':walk(child,witness,chain,counts);continue
                if entry_hook is not None:
                    try:entry_hook(child,dict(witness))
                    except Exception as exc:
                        error(child,'fixture_hook_error',exc,target=witness,parents=chain);continue
                if any(child.is_relative_to(root) for root in dynamic):
                    dynamic_checks+=1;file_handle=None
                    try:
                        file_handle=_open(kernel,child);current=_witness(kernel,file_handle,child);plain(current,False)
                        if current['identity']!=witness['identity']:
                            error(child,'identity_mismatch',RuntimeError('File replaced after enumeration'),target=witness,parents=chain);continue
                    except (OSError,ValueError) as exc:
                        cause=str(exc) if isinstance(exc,ValueError) else classify(exc)
                        error(child,cause,exc,target=witness,parents=chain,retry=cause=='entry_disappeared');continue
                    finally:
                        if file_handle is not None:kernel.CloseHandle(file_handle)
                logical,allocated=record['logical_bytes'],record['allocated_bytes']
                if logical<0 or allocated<0:
                    error(child,'invalid_byte_fields',ValueError('Negative same-record byte fields'),target=witness,parents=chain);continue
                counts[0]+=1;counts[1]+=logical;counts[2]+=allocated
                identity=tuple(record['identity'])
                if identity in seen:alias_count+=1;alias_bytes+=logical
                else:seen.add(identity);counts[3]+=logical;counts[4]+=allocated
            check_deadline();after_stamp=_directory_stamp(kernel,handle)
            if after_stamp!=before_stamp:
                after=_enumerate(kernel,handle,target['identity'][0],check_deadline);changes=0
                for name,old in entries.items():
                    if old['kind']=='directory' and name in exclusions:continue
                    if name not in after:
                        witness=dict(path=str(path/name),identity=old['identity'],kind=old['kind'],reparse=old['reparse'])
                        error(path/name,'entry_disappeared',FileNotFoundError(2,'Entry disappeared after enumeration',str(path/name)),
                              target=witness,parents=chain,retry=old['kind']=='file' and not old['reparse']);changes+=1
                    elif after[name]['identity']!=old['identity'] or after[name]['kind']!=old['kind'] or after[name]['reparse']!=old['reparse']:
                        witness=dict(path=str(path/name),identity=old['identity'],kind=old['kind'],reparse=old['reparse'])
                        error(path/name,'identity_mismatch',RuntimeError('Entry identity/type replaced during scan'),target=witness,parents=chain);changes+=1
                for name,new in after.items():
                    if name not in entries and not(new['kind']=='directory' and name in exclusions):
                        error(path/name,'entry_added',RuntimeError('New entry observed after enumeration'),parents=chain);changes+=1
                if not changes:error(path,'directory_changed',RuntimeError('Directory changed without attributable stable name delta'),target=target,parents=parents)
            current=path_witness(path)
            if current['identity']!=target['identity'] or current['reparse']:
                error(path,'directory_identity_mismatch',RuntimeError('Directory path no longer names pinned directory'),target=target,parents=parents)
        except (OSError,RuntimeError,ValueError) as exc:
            cause=str(exc) if isinstance(exc,ValueError) else classify(exc)
            error(path,cause,exc,target=target or expected,parents=parents)
        finally:
            if handle is not None:kernel.CloseHandle(handle)
    for root in roots:
        counts=[0,0,0,0,0];pins=[];chain=[]
        try:
            # Reject aliases before a resolve() call could erase their reparse
            # components; keep every ancestor pinned until this root finishes.
            for component in reversed((root,*root.parents)):
                check_deadline();handle=_open(kernel,component,pin=True);pins.append(handle)
                witness=_witness(kernel,handle,component);plain(witness,True);chain.append(witness)
            walk(root,chain[-1],tuple(chain[:-1]),counts)
        except (OSError,RuntimeError,ValueError) as exc:
            cause=str(exc) if isinstance(exc,ValueError) else classify(exc)
            error(root,cause,exc,parents=chain)
        finally:
            for handle in reversed(pins):kernel.CloseHandle(handle)
        count,logical,allocated,own_logical,own_allocated=counts
        totals[0]+=own_logical;totals[1]+=own_allocated
        rows.append(dict(root=str(root),files=count,logical_path_sum_bytes=logical,allocated_path_sum_bytes=allocated,
                         unique_logical_bytes=own_logical,unique_allocated_bytes=own_allocated))
        if deadline is not None and clock()>=deadline:break
    if len(rows)!=len(roots) and not any(e['cause']=='deadline_exceeded' for e in errors):
        error(roots[len(rows)],'deadline_exceeded',TimeoutError('Remaining explicit roots unscanned'))
    return dict(schema='explicit_roots_windows_inventory_v1',implementation='bulk_file_id_extd_inventory_v3',
        started_at_utc=started,finished_at_utc=utc(),scan_seconds=clock()-begin,scan_is_atomic=False,
        integrity_passed=not errors,complete=not errors,
        logical_bytes=totals[0] if not errors else None,allocated_bytes=totals[1] if not errors else None,
        gate_bytes=max(totals) if not errors else None,partial_logical_bytes=totals[0],partial_allocated_bytes=totals[1],
        partial_semantics='Observed unique same-record contributions only; not a complete current snapshot or a proven peak bound.',
        hardlink_alias_count=alias_count,hardlink_alias_logical_bytes=alias_bytes,
        exclusions=list(exclusions),roots=rows,errors=errors,
        bulk_directory_count=bulk_directories,dynamic_same_handle_checks=dynamic_checks,
        accounting_source='One FILE_ID_EXTD_DIR_INFO record supplies file ID, EOF and AllocationSize; no path stat/handle size splice.')
