"""Exercise only the new §8 controller wiring with synthetic receipts and analysis inputs."""
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from confirm_common import *
from production_confirm import run

class Engine:
    def __init__(self, root, cells, room):
        self.state=root/'control'
        self.out=root/'out'
        self.calls=[]
        self.result={}
        self.guard=SimpleNamespace(retained_total=0,retained={},check_volume=lambda **_:room)
        self.cells=cells
    def restore(self, cells):
        need(cells==self.cells,'STOP_TEST_RESTORE_ORDER')
    def run_phase(self,cells,h,*,reuse):
        need(reuse is False,'STOP_TEST_PRIOR_MEASUREMENT_REUSE')
        self.calls.append((h,tuple(c['arm'] for c in cells)))
        r=dict(files={'review/raw.tar.xz':'0'*64})
        for c in cells:self.result[h,c['key']]=r
        return [r for _ in cells]

def main():
    p=production()
    denied=subprocess.run([sys.executable,'-B','-X','utf8',str(HERE/'production_confirm.py')],capture_output=True)
    need(denied.returncode!=0 and b'STOP_SECTION8_PERFORMANCE_APPROVAL_REQUIRED' in denied.stderr
         and not (HERE/'m').exists() and not (HERE/'live_state').exists(),'STOP_TEST_LAUNCH_NOT_BLOCKED')
    c=SimpleNamespace(rows=[dict(arm=a,family=1,trial=1,key=a+'/r01_t01') for a in ('G0','G2a')],
                      plan='0'*64, key_order=['ACA'],boot=b'frozen-looking test fixture',failed=set(),pools={})
    from paired_audit import PairMismatch
    result={}
    with TemporaryDirectory(prefix='s8_isolated_',dir=HERE) as tmp:
        for label,h20,fail,budget in [('H15',False,False,400_000_000_000),
             ('H20',True,False,400_000_000_000),('pair_fault',False,True,400_000_000_000),
             ('disk_fault',False,False,30_000_000_000)]:
            e=Engine(Path(tmp)/label,c.rows,budget)
            count=[]
            def analyze(*args,**kwargs):
                count.append(kwargs['extension_trigger_and_common_prefix_pass'])
                need(kwargs['paired_audit_pass'] and kwargs['local_identity_pass'] and
                     args[3]==c.boot,'STOP_TEST_ANALYSIS_BINDING')
                return {'gate':'SYNTHETIC_TERMINAL'}
            def compare(*args):
                if fail:raise PairMismatch('SYNTHETIC_PAIR_FAULT',(1,1))
                return {'status':'PASS','horizon':args[3]}
            pair=SimpleNamespace(audit=compare,verify_known_inf=lambda *x:None,PairMismatch=PairMismatch)
            def load_component(name,path,sha):
                return pair if name=='paired_audit_confirm' else SimpleNamespace(analyze_confirmation=analyze)
            with patch.multiple(p,verified_import=load_component,normalize=lambda *x:({},{},{},()),
                 masks_from=lambda *x:{},roster=lambda *x:(),extend_needed=lambda *x:h20,stage_rows=lambda *x:{}):
                try:
                    gate=run(p,e,c)
                except RuntimeError as exc:
                    reason='STOP_PAIRED_AUDIT' if fail else 'STOP_H15_PHASE_CAPACITY'
                    need((fail or budget<100_000_000_000) and str(exc).startswith(reason) and not count and
                         not(e.state/'ANALYSIS_INTENT.json').exists(),'STOP_TEST_LATCH_ON_FAULT',str(exc))
                else:
                    need(not fail and budget>100_000_000_000 and gate=='SYNTHETIC_TERMINAL' and count==[h20]
                         and (20 in {x[0] for x in e.calls})==h20,'STOP_TEST_PHASE_DELTA',label)
                    need(run(p,e,c)==gate and count==[h20],'STOP_TEST_DUPLICATE_ANALYSIS')
            result[label]={'status':'PASS','analysis_calls':len(count),'dispatched_phases':e.calls}
    p.immutable(HERE/'FOCUSED_CONTROLLER_TESTS.json',dict(status='PASS',approval_gate='PASS no state and no data created',
        cases=result,scope='New control-flow only with synthetic seams; parent scientific arithmetic and scheduler evidence reused. No read/CRC/peeling launched.'))
    print('focused controller checks PASS')
if __name__=='__main__':
    main()

