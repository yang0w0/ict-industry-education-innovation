"""Preserve failed fixture; add its missing positive-clock precondition only."""
import hashlib
import json
from pathlib import Path

here=Path(__file__).resolve().parent
old=here/'independent-v15-existing-target_test.go'
raw=old.read_text(encoding='utf-8')
target=' close(finish)\n select{case<-done:case<-time.After(time.Second):t.Fatal("cleanup not completed")} '
# Exact body boundary is unique; do not relax its positive-hold assertion.
target=' close(finish)\n select{case<-done:case<-time.After(time.Second):t.Fatal("cleanup not completed")}\n'
assert raw.count(target)==1
insert=''' clockSeen:=time.Now()
 for time.Since(clockSeen)<=0 {
  if time.Now().After(clockSeen.Add(time.Second)){close(finish);<-done;t.Fatal("positive hold precondition clock did not advance")}
  time.Sleep(time.Microsecond)
 }
'''
new=here/'independent-v15-existing-target-003_test.go'
with new.open('x',encoding='utf-8') as stream:stream.write(raw.replace(target,insert+target))
overlay=json.loads((here/'independent-v15-existing-target-overlay.json').read_text(encoding='utf-8'))
assert len(overlay['Replace'])==1
overlay['Replace']={name:str(new) for name in overlay['Replace']}
with (here/'independent-v15-existing-target-overlay-003.json').open('x',encoding='utf-8') as stream:json.dump(overlay,stream,indent=2)
with (here/'independent-v15-fixture-refinement.json').open('x',encoding='utf-8') as stream:
    json.dump({'old_path':str(old),'old_sha256':hashlib.sha256(old.read_bytes()).hexdigest(),
      'new_path':str(new),'new_sha256':hashlib.sha256(new.read_bytes()).hexdigest(),
      'old_failure':'Finished1/active0/holdNS0 is legitimate when wrapper and release share one Windows monotonic clock tick',
      'change':'Guarantee a distinct later clock sample while release callback is blocked; retain original >0 assertion and all other fixture/source bytes',
      'production_source_changed':False},stream,indent=2)
print('new fixture precondition prepared; failed bytes preserved')
