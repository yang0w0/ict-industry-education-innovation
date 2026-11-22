import zipfile,re
from pathlib import Path
M=Path(__file__).resolve().parent
z=zipfile.ZipFile(M/'attempt-02/inputs/source.zip')
ranges={'internal/api/server.go':[(1744,1765),(802,814)],'internal/api/semantic_overlap.go':[(130,190)],'internal/cache/semantic.go':[(149,180)],'internal/config/latency_phases.go':[(18,27)]}
for n,rs in ranges.items():
    ls=z.read(n).decode('utf-8',errors='replace').splitlines()
    print('\n'.join(f'{n}:{i+1}:{ls[i]}' for lo,hi in rs for i in range(lo-1,min(hi,len(ls)))))
for n in ('internal/api/server.go','internal/api/request_execution.go','internal/api/live_stream.go','internal/api/ordinary_stream.go','internal/api/response_commit.go'):
    ls=z.read(n).decode('utf-8',errors='replace').splitlines()
    print('\n'.join(f'{n}:{i+1}:{l}' for i,l in enumerate(ls) if re.search(r'body.ready|body_ready|headers.*elapsed|headers_received|WriteHeader|markHeadersReceived|semantic_observation',l,re.I)))
