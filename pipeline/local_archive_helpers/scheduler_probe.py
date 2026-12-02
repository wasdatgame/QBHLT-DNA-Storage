"""Run two synthetic scheduler tasks and confirm durable reuse in the isolated restored tree."""
from restore_runtime import *
G=Path(SRC_ORIG)/"omega_protocol/v1_global_stage"
names=["g2_s7_operational_audit_v1/controller.py","g2_s7_operational_audit_v1/operating_guard.py",
       "g2_s7_readiness_v1/readiness_controller.py","g2_s7_readiness_v1/replay_readiness.py","g1_tuning/windows_process_tree_v8.py"]
def main():
    if len(sys.argv)==1:
        for n in names:
            original=G/n;stage(original,project_path(original))
        env=environment()
        execute=subprocess.run([str(WIN/"python.exe"),"-B",str(Path(__file__)),"--worker"],cwd=W,env=env,check=False)
        raise SystemExit(execute.returncode)
    assert Path(sys.executable).is_relative_to(WIN)
    d=project_path(G/"g2_s7_operational_audit_v1")
    sys.path.insert(0,str(d))
    from controller import AuditController,sha
    assert d in Path(sys.modules["controller"].__file__).parents
    settings=dict(task_limit=400_000_000,emergency_floor=20_000_000_000,archive_buffer=1_000_000_000,
                  retained_limit=None,ram_floor=3_000_000_000,per_worker_ram=700_000_000)
    plan=[dict(key="small_a",seed=11,mode="synthetic"),dict(key="small_b",seed=29,mode="synthetic")]
    def work(j,ctx):
        value=str(j["seed"])
        program="from pathlib import Path; Path('token.txt').write_text("+repr(value)+", encoding='ascii')"
        st=ctx.stage([str(WIN/"python.exe"),"-B","-c",program],ctx.folder,environment(),15,"virtual")
        return dict(token=sha(ctx.folder/"token.txt"),process_tree_empty=st["tree"]["active_processes"]==0)
    test=d/"fixtures/phase5_synthetic"
    first=AuditController(test,settings).run(plan,work,workers=2)
    def never(*args):raise RuntimeError("completed task was re-launched")
    second=AuditController(test,settings).run(plan,never,workers=2)
    assert all(x["disposition"]=="EXECUTED" and x["process_tree_empty"] for x in first)
    assert all(x["disposition"]=="REUSED" and x["process_tree_empty"] for x in second)
    write_json(OUT/"EVIDENCE/SCHEDULER_SMOKE.json",dict(status="PASS",source="frozen AuditController, synthetic path only",
                primary=[dict(path=str(project_path(G/name)),sha256=dg(project_path(G/name))) for name in names],
                first=first,second=second,production_controller_executed=False))
if __name__=="__main__":main()
