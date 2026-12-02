"""One Windows dummy child path for the pinned Job Object import and approval boundary."""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import sys
import production as p

def main():
    denied=subprocess.run([sys.executable,'-B','-X','utf8',str(p.HERE/'production.py')],
                          cwd=p.HERE,capture_output=True,timeout=30)
    p.need(denied.returncode != 0 and b'STOP_SECTION7_TEAM_LAUNCH_APPROVAL_REQUIRED' in denied.stderr
           and not (p.HERE/'live_state').exists() and not (p.PRE/'m').exists(),'STOP_UNAPPROVED_ENTRY_PATH')
    with TemporaryDirectory(prefix='bind_smoke_',dir=p.HERE) as tmp:
        root=Path(tmp)
        scheduler=p.Scheduler(root/'control',root/'out')
        key='G0/r01_t02'
        out=scheduler.out/'H15'/key
        calls={}
        for stage in ('sample','cluster','local','trace'):
            cmd=[sys.executable,'-B','-c','pass']
            directory=str(out/'tmp'/stage)
            calls[stage]={'command':cmd,'argv':cmd,'cwd':str(out),'timeout_seconds':15,
                          'controlled_environment':{'TMP':directory,'TEMP':directory}}
        cell={'key':key,'arm':'G0','family':1,'trial':2,'calls':calls,'reuse':None}
        closed=scheduler.locked(lambda:scheduler.run_phase([cell],15,pack=False))[0]
        outputs=[p.read(Path(closed['attempt'])/(stage+'_EXIT.json')) for stage in calls]
        p.need(closed['empty'] and all(x['tree']['active_processes']==0 and x['returncode']==0 for x in outputs),
               'STOP_PINNED_TREE_SMOKE')
        mod,h=p.VERIFIED_IMPORTS['windows_process_tree_v8']
        p.immutable(p.HERE/'LAUNCH_BOUNDARY_AND_TREE_SMOKE.json',
                    {'status':'PASS','unapproved_start_rejected':True,'production_output_created':False,
                     'windows_job_tree_calls':len(outputs),'all_empty':True,'job_tree_sha256':p.digest(mod.__file__),
                     'expected_job_tree_sha256':h,'job_tree_loaded_from':mod.__file__})

if __name__=='__main__':
    main()

