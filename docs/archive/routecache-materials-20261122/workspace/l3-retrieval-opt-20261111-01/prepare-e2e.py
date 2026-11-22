from pathlib import Path
out=Path(__file__).resolve().parent
audit=out.parent/'routecache-audit-opt-20261111-01'
text=(audit/'e2e.py').read_text(encoding='utf-8')
text=text.replace("HERE = Path(__file__).resolve().parent", "HERE = Path(__file__).resolve().parent\nAUDIT = HERE.parent / 'routecache-audit-opt-20261111-01'")
text=text.replace("HERE / 'build/mock-backend.exe'", "AUDIT / 'build/mock-backend.exe'")
text=text.replace("HERE / 'build/gateway.exe'", "HERE / 'bin/candidate-gateway.exe'")
for suffix in ('gocache','tmp','toolchain/go/bin'):
    text=text.replace("HERE / '"+suffix+"'", "AUDIT / '"+suffix+"'")
(out/'e2e-v4.py').write_text(text,encoding='utf-8')
