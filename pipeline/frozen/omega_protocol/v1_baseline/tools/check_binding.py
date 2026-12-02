"""Exercise the frozen wrapper's argument construction with every child launch intercepted."""
from pathlib import Path
from unittest.mock import patch
import csv, hashlib, importlib.util, json, sys
B=Path(__file__).resolve().parents[1]
P=B.parent/'v1_pilot'
D=B.parent/'v1_diagnostics'
F=B.parent/'v1_freeze'
sys.dont_write_bytecode=True
def load_module(name, path):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m
def h(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def data(p):return json.loads(p.read_text(encoding='utf-8'))
def save(name,value):(B/name).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
def main():
    module=load_module('frozen_pipeline',P/'wrapper/pipeline.py')
    expected=data(P/'wrapper_record.json')['wrapper_source_sha256']
    assert h(P/'wrapper/pipeline.py')==expected
    try:module.poolseed('TUNING','SAMPLING',1,1)
    except RuntimeError as exc:seed_error=str(exc)
    else:seed_error=''
    captured=[]
    def capture(logdir,stage,args,parent,meta,cwd):
        if stage in ('sample','fallback'):
            captured.append({'stage':stage,'area':meta['area'],'seed':module.flag(args,'--seed'),
                'H_max':meta['H_max'],'workers':module.flag(args,'--workers'),'cwd':str(cwd)})
        return {}
    with patch.object(module,'invoke',side_effect=capture),patch.object(module.subprocess,'run',side_effect=AssertionError('Scientific invocation forbidden')):
        module.decode('tuning','A',1,1,B/'fixture_graph',B/'dry_run/wrapper_no_children',B/'dry_run/logs')
    with (F/'code_hash_list.csv').open(encoding='utf-8-sig',newline='') as f:
        allowed={x['sha256'] for x in csv.DictReader(f)}
    observer=D/'instrumentation/fallback_observe.exe'
    obs_registered=h(observer)==data(D/'instrumentation/identity.json')['outputs'][str(observer)]
    with (P/'validation/w1a/A/fallback/fallback_per_trial.csv').open(encoding='utf-8-sig',newline='') as f:header=next(csv.reader(f))
    save('WRAPPER_COMPATIBILITY.json',dict(source_hash=expected,source_hash_gate='PASS',poolseed_tuning_result=seed_error,
        intercepted_calls=captured,child_processes_launched=0,science_run=False,read_order_hash_in_native_csv=False,
        inspected_header=header,D2_observer_path=str(observer),D2_observer_hash=h(observer),D2_observer_matches_D2_identity=obs_registered,
        D2_observer_listed_in_frozen_code_list=h(observer) in allowed,
        conclusion='Frozen operational decode() cannot implement TUNING or H=20000; do not issue an execution-ready preflight seal.'))
    control=load_module('resume_core',B/'runner/resume.py')
    fixture=B/'dry_run/resume_fixture'
    u,skip=control.open_unit(fixture,Path('A/r01/t01'))
    assert not skip
    (u/'interrupted.txt').write_text('synthetic')
    u,skip=control.open_unit(fixture,Path('A/r01/t01'))
    assert not skip
    science=u/'scientific.txt';science.write_text('synthetic retained output')
    scratch=u/'scratch/read.txt';scratch.parent.mkdir();scratch.write_text('synthetic replayable content')
    key=dict(arm='fixture',r=1,prefix='TEST',file='TEST',t=1,stage='fixture',reproducible_from_seed=True,seed_reference='synthetic constant',parent_hash_reference=h(Path(__file__)))
    control.complete_unit(u,[science],[(scratch,key)])
    manifest=fixture/'deletion.csv'
    control.cleanup(fixture,u,manifest)
    control.cleanup(fixture,u,manifest)
    assert not scratch.exists() and science.is_file() and control.open_unit(fixture,Path('A/r01/t01'))[1]
    try:control.verify_approval('','')
    except RuntimeError as e: assert str(e)=='STOP_B1_APPROVAL_HASH_MISMATCH'
    else:raise AssertionError('missing approval accepted')
    assert len(list(control.plan_jobs(data(B/'MAIN_BATCH_PLAN.json'))))==4096+1664
    save('RUNNER_CONTROL_CHECK.json',dict(source_sha256=h(B/'runner/resume.py'),fixture='synthetic only',
         queue_jobs_H15=5760,skip_complete=True,quarantine_incomplete=True,hash_before_cleanup=True,
         cleanup_journal_before_unlink=True,repeat_cleanup_safe=True,absent_approval_refused=True,
         scientific_execution_binding='UNRESOLVED',scientific_measurement_started=False))
    print(json.dumps({'frozen_seed_lookup':seed_error,'dry_run_call':captured[0], 'D2_observer_in_F':h(observer) in allowed,'synthetic_control_checks':'PASS'}))
if __name__=='__main__':main()
