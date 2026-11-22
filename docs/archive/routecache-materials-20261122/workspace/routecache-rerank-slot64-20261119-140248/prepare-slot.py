from pathlib import Path
import ast
import sys

directory = Path(sys.argv[1])
baseline = Path(sys.argv[2]) / "b2048" / "run.py"
cuda_source = Path(sys.argv[3])
run = baseline.read_text(encoding="utf-8")
cuda = cuda_source.read_text(encoding="utf-8")

def edit(text, before, after):
    if text.count(before) != 1:
        raise RuntimeError(f"missing unique template anchor {before[:75]!r}")
    return text.replace(before, after)


signature = 'def reranker_command(binary: Path, model: Path, port: int, *, verbosity: int = 4) -> list[str]:'
cuda = edit(cuda, signature, signature.replace('verbosity: int = 4','verbosity: int = 4, slots: int = 16'))
cuda = edit(cuda, '"-c", "4096", "-np", "16"', '"-c", str(256 * slots), "-np", str(slots)')

run = edit(run, 'root=Path(__file__).resolve().parent',
'''root=Path(__file__).resolve().parent
slots=int((root/"slot-count").read_text())
if slots not in (16,64):
    raise RuntimeError("expected 16 or 64 CUDA reranker slots")''')
run = edit(run, 'def start_gateway(folder, stack):',
'''def gpu_memory(device):
    output=subprocess.check_output(
        ["nvidia-smi","-i",device,"--query-gpu=memory.total,memory.used,memory.free",
         "--format=csv,noheader,nounits"],text=True,timeout=8)
    total,used,free=map(int,output.split(","))
    return {"total_mib":total,"used_mib":used,"free_mib":free}

def slot_context(log, full=True):
    text=log.read_text(encoding="utf-8")
    row=re.search(r"initializing, n_slots\\s*=\\s*(\\d+), n_ctx_slot\\s*=\\s*(\\d+)",text)
    if not row or tuple(map(int,row.groups()))!=(slots,256):
        raise RuntimeError("startup slot configuration disagrees with the selected arm")
    values={"n_slots":int(row[1]),"n_ctx_slot":int(row[2])}
    if full:
        for key,expected in {"n_ctx":256*slots,"n_ctx_seq":256,"n_batch":512,"n_ubatch":512}.items():
            match=re.search(r"llama_context:\\s+"+key+r"\\s*=\\s*(\\d+)",text)
            if not match or int(match[1])!=expected:
                raise RuntimeError("unexpected llama context field "+key)
            values[key]=int(match[1])
    elif "setting n_batch = n_ubatch = 512" not in text:
        raise RuntimeError("live server did not record expected batch normalization")
    return values

def start_gateway(folder, stack):''')
run = edit(run, '    audited=start("reranker-preflight",reranker_command(cuda_bin,rerank_model,19482),cuda_env,cwd=cuda_bin.parent)',
'''    memory_before=gpu_memory(requested)
    audited=start("reranker-preflight",reranker_command(cuda_bin,rerank_model,19482,slots=slots),cuda_env,cwd=cuda_bin.parent)''')
run = edit(run, '    proof=offload_proof(folder/"reranker-preflight.log",19482)',
'''    proof=offload_proof(folder/"reranker-preflight.log",19482)
    configured_context=slot_context(folder/"reranker-preflight.log")
    if proof["offloaded_layers"] != 13 or proof["layers"] != 13:
        raise RuntimeError("expected 13/13 reranker layers on CUDA")''')
run = edit(run, '    x=start("reranker",reranker_command(cuda_bin,rerank_model,19482,verbosity=3),cuda_env,cwd=cuda_bin.parent)',
'''    arguments=reranker_command(cuda_bin,rerank_model,19482,verbosity=3,slots=slots)
    x=start("reranker",arguments,cuda_env,cwd=cuda_bin.parent)''')
run = edit(run, '    ready(rerank+"/health",x)',
'''    ready(rerank+"/health",x)
    live_context=slot_context(folder/"reranker.log",full=False)
    memory_live=gpu_memory(requested)
    if memory_live["free_mib"] <= 0:
        raise RuntimeError("no GPU memory headroom after reranker startup")
    dump(folder/"reranker-slot-proof.json",{
        "argv":arguments,"preflight_context":configured_context,"running_context":live_context,
        "physical_device":requested,"gpu_memory_before":memory_before,"gpu_memory_live":memory_live,
    })''')
run = edit(run, '    env["ROUTECACHE_EMBEDDING_TIMING_FILE"]=str(folder/"embedding-timing.tsv")',
'''    env["ROUTECACHE_EMBEDDING_TIMING_FILE"]=str(folder/"embedding-timing.tsv")
    env["ROUTECACHE_RERANK_HTTP_TIMING"]="1"''')
run = edit(run, '        dump(directory/"embedding-timing-offset.json",{"bytes":(folder/"embedding-timing.tsv").stat().st_size})',
'''        dump(directory/"embedding-timing-offset.json",{"bytes":(folder/"embedding-timing.tsv").stat().st_size})
        dump(directory/"reranker-log-offset.json",{
            "bytes":(folder/"reranker.log").stat().st_size,"unix_ns":time.time_ns(),
        })''')
run = edit(run, '            rows.extend(warm(gateway,seed) for seed in seeds)',
'''            rows.append(warm(gateway,seeds[0]))
            dump(folder/"gateway-smoke.json",rows[0]|{"expected":seeds[0]["expected"],"done":True})
            for seed in seeds[1:]:
                rows.append(warm(gateway,seed))''')
run = edit(run, '        snapshot(folder,"before",hosts)',
'''        snapshot(folder,"before",hosts)
        with (folder/"gateway.log").open(encoding="utf-8") as log:
            traced={"semantic_observation":False,"rerank_http_timing_start":False}
            for line in log:
                for key in traced:
                    if f'"{key}"' in line:
                        traced[key]=True
        if not all(traced.values()):
            raise RuntimeError("required gateway timing unavailable before measurement: "+str(traced))
        print(f"READY slots={slots} context={slots*256} smoke verified",flush=True)''')
run = edit(run, 'receipt={"command":command,"arm":arm,"started":time.time(),"backend_urls":urls}',
'''receipt={"command":command,"arm":arm,"started":time.time(),"backend_urls":urls,"reranker_slots":slots}''')
for name, source in (("run.py",run),("cuda_reranker.py",cuda)):
    ast.parse(source)
    (directory/name).write_text(source,encoding="utf-8",newline="\n")
