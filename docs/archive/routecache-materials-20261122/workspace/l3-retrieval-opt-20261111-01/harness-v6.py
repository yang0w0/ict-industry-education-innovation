"""V6-only readiness; leave the sealed V4 harness unchanged."""
import time
import harness as h
from console_control_v5 import interrupt_owned_console

BINARY=h.OUT/'bin/candidate-v6-gateway.exe'
BaseGateway=h.Gateway
TERMINAL={'ready','timeout','canceled','too_large','incomplete','invalid','error','superseded'}

class Gateway(BaseGateway):
    def __init__(self,name,cfg,executable=None,diagnostics=False,extra_args=None):
        super().__init__(name,cfg,executable=executable or BINARY,diagnostics=diagnostics,extra_args=extra_args)

    def wait_index(self,expected,timeout=90):
        result=super().wait_index(expected,timeout)
        disabled=self.config['cache']['l3'].get('disable_vector_snapshot_warm',False)
        deadline=time.monotonic()+max(5,self.config['cache']['l3']['query_budget_ms']/1000+3)
        while time.monotonic()<deadline:
            stats=self.stats()['semantic_l3'];status=stats.get('vectorwarm_result')
            if disabled:
                if stats.get('vectorwarm_enabled') is not False or status!='disabled':
                    raise RuntimeError('optional vector-warm disable option did not reach runtime')
                assert stats['vectorwarm_attempts']==0 and stats['vectorwarm_success']==0 and stats['vectorwarm_errors']==0
                break
            if stats.get('vectorwarm_enabled') is not True:
                raise RuntimeError('optional vector-warm default changed')
            if stats.get('vectorwarm_attempts',0)>=1 and status in TERMINAL:break
            time.sleep(.1)
        else:raise TimeoutError('initial optional vector-warm client operation did not reach a terminal state')
        h.save(self.folder/'vector-warm-settled.json',dict(
            stats={key:value for key,value in stats.items() if key.startswith('vectorwarm_')},
            basis='initial optional client operation terminal, not proof remote server work stopped; ready requires full snapshot publication',
            disabled=disabled))
        return result

def install():
    h.owned.interrupt_owned_console=interrupt_owned_console
    h.Gateway=Gateway
