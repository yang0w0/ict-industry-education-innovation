"""Bounded readonly bulk-record coverage; never performs a writer operation."""
from pathlib import Path
import ctypes, json, os, re, threading, time
from stop_control import Cancelled

UUID=re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z')
def require(ok,message):
    if not ok:raise RuntimeError(message)
def unit(path,shard):
    path=Path(path);shard=Path(shard)
    if path.parent==shard/'segments':
        if UUID.fullmatch(path.name):return 'uuid'
        if path.name.endswith('.deleted') and UUID.fullmatch(path.name[:-8]):return 'deleted'
    if path.parent==shard/'temp_segments' and path.name.startswith('segment_builder_') and len(path.name)>16:return 'builder'
    return None
def direct_rotation(old,new,shard):
    if old['kind']!='directory' or new['kind']!='directory' or old['reparse'] or new['reparse'] or old['identity']!=new['identity']:return False
    a,b=unit(old['path'],shard),unit(new['path'],shard)
    return (a=='uuid' and b=='deleted' and Path(new['path']).name==Path(old['path']).name+'.deleted') or (a=='builder' and b=='uuid')
class Coverage:
    def __init__(self,shard,emit):self.shard=Path(shard);self.emit=emit;self.previous=None;self.baseline_entries=0;self.directory_history={};self.creations=set();self.deletions=set();self.replacements=[];self.rotations=[];self.events=0;self.bytes=0
    def event(self,kind,**more):
        row=dict(event=kind,**more);raw=(json.dumps(row,ensure_ascii=False)+'\n').encode('utf-8');self.events+=1;self.bytes+=len(raw)
        require(self.events<=4096 and self.bytes<=8*1024**2,'Coverage evidence bound exhausted')
        self.emit(raw)
    def observe(self,current,elapsed):
        for path,new in current.items():require(new['kind'] in ('file','directory') and not new['reparse'],'Nonplain coverage target')
        if self.previous is None:
            self.baseline_entries=len(current)
            for path,new in current.items():
                if new['kind']=='directory' and unit(path,self.shard):self.directory_history[tuple(new['identity'])]=new
            self.previous=current;self.event('coverage_baseline',entries=len(current),elapsed_seconds=elapsed);return
        for path,new in current.items():
            require(new['kind'] in ('file','directory') and not new['reparse'],'Nonplain coverage target')
            key=(path,tuple(new['identity']))
            old=self.previous.get(path)
            if old is not None:require(old['kind']==new['kind'],'Coverage same-path object type changed')
            if new['kind']=='file':
                if old is None or old['identity']!=new['identity']:
                    self.creations.add(key);self.event('file_created',new=new,elapsed_seconds=elapsed)
                if old is not None and old['kind']=='file' and old['identity']!=new['identity']:
                    self.replacements.append((old,new));self.event('same_path_file_replaced',old=old,new=new,elapsed_seconds=elapsed)
            elif unit(path,self.shard):
                identity=tuple(new['identity']);prior=self.directory_history.get(identity)
                if prior is not None and direct_rotation(prior,new,self.shard):
                    pair=(prior['path'],new['path'],identity)
                    if pair not in self.rotations:self.rotations.append(pair);self.event('direct_directory_rotation',old=prior,new=new,elapsed_seconds=elapsed)
                self.directory_history[identity]=new
        for path,old in self.previous.items():
            new=current.get(path)
            if old['kind']=='file' and (new is None or new['identity']!=old['identity']):
                self.deletions.add((path,tuple(old['identity'])));self.event('file_disappeared',old=old,elapsed_seconds=elapsed)
        require(len(self.directory_history)<=4096,'Directory coverage identity bound')
        self.previous=current
    def result(self):return dict(baseline_entries=self.baseline_entries,file_creations=len(self.creations),file_disappearances=len(self.deletions),same_path_file_replacements=len(self.replacements),direct_directory_rotations=len(self.rotations),events=self.events,bytes=self.bytes)
class Watch:
    def __init__(self,scanner,storage,collection,deadline,output,control=None):
        self.scanner=scanner;self.storage=Path(storage);self.shard=self.storage/'collections'/collection/'0';self.deadline=deadline;self.output=Path(output);self.stop=threading.Event();self.errors=[];self.rounds=0;self.invalidated=[];self.buffer=ctypes.create_string_buffer(65536)
        self.control=control
        self.coverage=Coverage(self.shard,self.emit);self.thread=threading.Thread(target=self.run,daemon=True)
        self.fixed={}
    def checkpoint(self):
        if self.control is not None:self.control.check('coverage_directory_boundary')
        if self.stop.is_set():raise Cancelled('Coverage close requested')
        self.deadline.remaining()
    def emit(self,raw):
        with self.output.open('ab') as f:f.write(raw);f.flush();os.fsync(f.fileno())
    def directory(self,path,*,fixed=False,expected=None):
        self.checkpoint();s=self.scanner;k=s._kernel();handle=None
        try:
            handle=s._open(k,Path(path),enumerate_directory=True);w=s._metadata(k,handle,Path(path),canonical=True)
            require(w['kind']=='directory' and not w['reparse'],'Coverage directory type/reparse')
            if fixed:
                key=str(path)
                if key in self.fixed:require(self.fixed[key]==tuple(w['identity']),'Coverage stable anchor changed')
                self.fixed[key]=tuple(w['identity'])
            if expected is not None:require(tuple(w['identity'])==tuple(expected['identity']),'Coverage directory changed before enumeration')
            records=s._enumerate(k,handle,w['identity'][0],self.checkpoint,self.buffer)
            self.checkpoint()
            values={}
            for name,record in records.items():
                values[name]=dict(path=str(Path(path)/name),identity=list(record['identity']),kind=record['kind'],reparse=record['reparse'],logical_bytes=record['logical_bytes'],allocated_bytes=record['allocated_bytes'],metadata_source='same_bulk_directory_record',same_handle_verified=False,directory_handle_verified=True,directory_path=str(path),directory_identity=list(w['identity']))
            return values
        except FileNotFoundError as exc:
            if fixed or expected is None:raise
            # This coverage sample is explicitly invalidated, never used as a
            # complete capacity sample or fabricated destination/rename fact.
            row=dict(event='managed_directory_sample_invalidated',old=expected,error=repr(exc),elapsed_seconds=self.deadline.elapsed())
            self.invalidated.append(row);require(len(self.invalidated)<=256,'Coverage invalidation bound');self.coverage.event('managed_directory_sample_invalidated',old=expected,error=repr(exc),elapsed_seconds=self.deadline.elapsed());return {}
        finally:
            if handle is not None:k.CloseHandle(handle)
    def snapshot(self):
        current={};shard=self.directory(self.shard,fixed=True)
        for anchor in ('segments','wal'):
            require(anchor in shard and shard[anchor]['kind']=='directory' and not shard[anchor]['reparse'],'Coverage initialized shard anchors missing')
        segments=self.directory(self.shard/'segments',fixed=True,expected=shard['segments']);units={}
        for record in segments.values():
            if unit(record['path'],self.shard):units[record['path']]=record
        if 'temp_segments' in shard:
            parent=shard['temp_segments'];require(parent['kind']=='directory' and not parent['reparse'],'Temporary segment parent type')
            for record in self.directory(self.shard/'temp_segments',expected=parent).values():
                if unit(record['path'],self.shard):units[record['path']]=record
        for path,record in units.items():
            require(record['kind']=='directory' and not record['reparse'],'Segment unit type')
            current[path]=record;children=self.directory(Path(path),expected=record)
            for child in children.values():
                if child['kind']=='file':current[child['path']]=child
                elif child['reparse']:raise RuntimeError('Coverage reparse child')
                elif Path(child['path']).name=='payload_index' or Path(child['path']).name.startswith('.atomicwrite'):
                    current[child['path']]=child
                    for nested in self.directory(Path(child['path']),expected=child).values():
                        if nested['kind']=='file':current[nested['path']]=nested
                        elif nested['reparse']:raise RuntimeError('Coverage reparse nested target')
        for record in self.directory(self.shard/'wal',fixed=True,expected=shard['wal']).values():
            current[record['path']]=record
            if record['kind']=='directory' and Path(record['path']).name.startswith('.atomicwrite'):
                current.update({x['path']:x for x in self.directory(Path(record['path']),expected=record).values()})
        return current
    def run(self):
        try:
            while not self.stop.is_set() and not(self.control is not None and self.control.stop.is_set()):
                self.checkpoint();self.rounds+=1;require(self.rounds<=8192,'Coverage round bound')
                current=self.snapshot();self.checkpoint();self.coverage.observe(current,self.deadline.elapsed());self.stop.wait(.025)
        except Cancelled:pass
        except BaseException as exc:
            self.errors.append(repr(exc))
            if self.control is not None:self.control.fail('coverage',exc)
    def close(self):
        self.stop.set();self.thread.join(timeout=min(2,self.deadline.remaining(cleanup=True)));require(not self.thread.is_alive(),'Coverage observer did not stop')
    def result(self):return dict(**self.coverage.result(),rounds=self.rounds,invalidated_samples=len(self.invalidated),errors=self.errors,all_observer_cost_included=True)
