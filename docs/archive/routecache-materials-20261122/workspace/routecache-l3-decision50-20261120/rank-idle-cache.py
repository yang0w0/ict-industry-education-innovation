"""Avoid saving generation-only prompt state in a memoryless encoder."""

from pathlib import Path
import sys

from rank_loop_profile import replace


def patch(source):
    return replace(source,'''        if (params_base.cache_idle_slots) {
            if (params_base.cache_ram_mib == 0) {''','''        // Memoryless encoders issue a complete non-causal forward for each
        // input. This generation prompt cache cannot be read by their tasks.
        if (params_base.cache_idle_slots && params_base.embedding && !llama_get_memory(ctx_tgt)) {
            params_base.cache_idle_slots = false;
            SRV_INF("%s", "memoryless encoder skips idle prompt snapshots\\n");
        }
        if (params_base.cache_idle_slots) {
            if (params_base.cache_ram_mib == 0) {''')


if __name__ == '__main__':
    original = Path(sys.argv[1]).read_text(encoding='utf-8')
    with Path(sys.argv[2]).open('x',encoding='utf-8',newline='\n') as destination:
        destination.write(patch(original))
