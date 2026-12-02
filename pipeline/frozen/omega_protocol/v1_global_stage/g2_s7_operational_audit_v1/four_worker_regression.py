"""Windows checks for the anchored Controller's four-slot and OS-lock boundaries."""
from controller_v2 import *
from anchor_regression import SET
import subprocess

def main():
    root=OUT/'fixtures/wave4'
    jobs=[dict(key='wave'+str(n),seed=700+n,pool='fixture',publication=[('logs/dummy_EXIT.json.pending','logs/dummy_EXIT.json')])
          for n in range(4)]
    c=AnchoredController(root,SET)
    def worker(job,ctx):
        if job['key']=='wave0':
            script="import sys; from pathlib import Path; from controller_v2 import AnchoredController; from anchor_regression import SET; AnchoredController(Path(sys.argv[1]),SET).run([],lambda *args:None)"
            blocked=subprocess.run([sys.executable,'-B','-c',script,str(root)],cwd=OUT,capture_output=True,timeout=15)
            verify(blocked.returncode!=0 and b'STOP_DUPLICATE_CONTROLLER' in blocked.stderr,'STOP_DUPLICATE_PROCESS_GUARD')
        result=ctx.stage([sys.executable,'-B','-c',"from pathlib import Path; import time; Path('raw').write_bytes(b'abc'); time.sleep(1)"],
                         ctx.folder,os.environ.copy(),20,'dummy')
        return dict(tree=result['tree'])
    seen=c.run(jobs,worker,workers=4)
    verify(len(seen)==4 and all(x['tree']['active_processes']==0 for x in seen),'STOP_TREE_CENSUS')
    caps=[d for n,d in c.events if n=='RAM_ADMISSION']
    verify(max(d['active'] for d in caps)==3 and not c.guard.active,'STOP_DID_NOT_EXERCISE_FOUR_SLOTS')
    try:AnchoredController(root,SET).run(jobs,worker,workers=5)
    except RuntimeError as e:verify(str(e)=='STOP_WORKER_CAP','STOP_BAD_WORKER_TEST',e)
    else:raise RuntimeError('STOP_FIFTH_WORKER_ALLOWED')
    receipt(OUT/'FOUR_WORKER_GUARD_AUDIT.json',dict(status='PASS',actual_worker_cap=4,simultaneous_jobs_tested=4,
           Windows_separate_process_duplicate_rejected=True,verified_empty_child_tree=4,fifth_worker_blocked=True,
           actual_available_ram_samples=[d['available'] for d in caps],ram_thresholds_fixture_only=True))
if __name__=='__main__':main()
