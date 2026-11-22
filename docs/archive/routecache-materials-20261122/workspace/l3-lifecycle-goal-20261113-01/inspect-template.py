import json
import benchlib as b
folder=b.ROOT/'banks/raw-template'
logs=folder/'startup-02'
logs.mkdir(exist_ok=False)
b.qconfig(folder)
proc,log=b.start_q(folder,logs)
try:
    point=next(b.points(False))
    b.save(folder/'first-point.json',point)
    print(json.dumps(dict(count=b.a.h.count(b.COLLECTION),first_point=point),ensure_ascii=True),flush=True)
finally:b.a.close_owned(proc,log,logs/'qdrant-closed.json')
