"""Adapt the reviewed preparation boundary in the new output directory only."""
from preflight import P,E,sha,put
import json
def main():
    old=E/'g1_tuning_preparation_v1'
    source=old/'g1_fail_closed_runner.py'
    assert sha(source)=='af254f1d504e264401b12f5a6c13508f9a597a7482dc1e3f56a02034bdfb2539'
    b=json.loads((old/'INPUT_BINDING.json').read_text(encoding='utf-8-sig'))
    b.update(run_root=str(P),erratum_sha256=sha(P/'Global_Stage_PreRules_v1_ERRATUM_01.md'),preparation_scope='USER_APPROVED_TUNING_ONLY_H15000')
    put('INPUT_BINDING.json',b)
    (P/'INPUT_BINDING.sha256').write_text(sha(P/'INPUT_BINDING.json')+'\n',encoding='ascii')
    s=source.read_text(encoding='utf-8-sig')
    s=s.replace("h in (15000,20000)","h == 15000")
    s=s.replace("global_tuple_id='G1_RESIDUAL_RSD_B5000_v1',GLOBAL_POLICY='FROZEN_G1_PMF',global_policy='FROZEN_G1_PMF'","global_tuple_id='G1',GLOBAL_POLICY='G1_RESIDUAL_RSD_B5000_v1',global_policy='G1_RESIDUAL_RSD_B5000_v1'")
    start=s.index("    if h==20000:")
    end=s.index("    return cfg",start)
    s=s[:start]+s[end:]
    start=s.index("    if c['MAX_FOLDER_RSN']==20000:")
    end=s.index("    if verify_files:",start)
    s=s[:start]+s[end:]
    start=s.index("    prep=obj(P/'G1_TUNING_PREPARATION_RECORD.json')")
    end=s.index("    root,enc,work=locations(c);stage=c['stage']",start)
    s=s[:start]+'''    approval=obj(P/'EXECUTION_READY.json')
    require(approval['status']=='PASS','STOP_G1_PREFLIGHT_INCOMPLETE')
    for p,h in approval['code_hashes'].items():require_input(P/p,h)
    require_input(P/'INPUT_BINDING.json',approval['input_binding_sha256'])
    for p,h in b['protected_input_hashes'].items():require_input(p,h)
'''+s[end:]
    s=s.replace("    if batch>1:","    if batch>1 and stage!='encoder':")
    s=s.replace("'STOP_GLOBAL_STAGE_LOCAL_DRIFT'","'STOP_G1_LOCAL_INVARIANCE_BROKEN'")
    s=s.replace("'STOP_UNCLASSIFIED_ENCODER_FAILURE'","'STOP_G1_ENCODER_ERROR'")
    s=s.replace("'STOP_NATIVE_STAGE_FAILURE'","'STOP_G1_DECODER_ERROR'")
    oldcall="with log.with_suffix('.stdout').open('xb') as out,log.with_suffix('.stderr').open('xb') as err:rc=subprocess.run(argv,cwd=work,env=environment,stdout=out,stderr=err).returncode"
    assert oldcall in s
    s=s.replace(oldcall,"""timeout=encoding_timeout(c) if stage=='encoder' else None
        put(log.with_suffix('.invocation.json'),{'config':c,'invocation':spec,'executable_sha256':sha(spec['executable']['path']),'global_pmf_sha256':sha(c['global_pmf_path']),'timeout_seconds':timeout})
        with log.with_suffix('.stdout').open('xb') as out,log.with_suffix('.stderr').open('xb') as err:
            try:rc=subprocess.run(argv,cwd=work,env=environment,stdout=out,stderr=err,timeout=timeout).returncode
            except subprocess.TimeoutExpired:raise RuntimeError('STOP_G1_ENCODE_TIMEOUT')""")
    # Timeout context is existing same-local G0 timing; missing timing uses 600s.
    function='''
def encoding_timeout(c):
    role='RB1' if c['local_tuple_id']=='RB1' else 'B'
    base=E.parent/('v1_rb1_tuning' if role=='RB1' else 'v1_baseline')
    root=base/'units/encode'/role/f"r{c['r']:02}"/c['prefix']
    path=root/'COMPLETE.json'
    if path.is_file():
        d=obj(path)
        seconds=d.get('encoding_seconds')
        if isinstance(seconds,(int,float)) and seconds>=0:return max(600.,20*seconds)
    path=root/'logs/encoder.json'
    if path.is_file():
        d=obj(path)
        seconds=d.get('elapsed_seconds')
        if isinstance(seconds,(int,float)) and seconds>=0:return max(600.,20*seconds)
    return 600.

'''
    s=s.replace('\ndef execute(c,spec=None):',function+'def execute(c,spec=None):')
    with (P/'runner.py').open('x',encoding='utf8',newline='\n') as f:f.write(s)
    put('RUNNER_ADAPTATION_RECORD.json',{'status':'DRAFT_NOT_READY_TO_EXECUTE','source_path':str(source),'source_sha256':sha(source),'new_sha256':sha(P/'runner.py'),'changes':['New authorized output root','Exact v1.1 policy and tuple fields','H15000 only; no extension dispatch','EXECUTION_READY hash lock','External per-encoding watchdog','Correct G1 STOP codes','All encoding integrity before decoding; prior batch barrier for decoding'],'scientific_processes_started':0})
    print('NEW_RUNNER_DRAFT_CREATED; execution locked pending full preflight')
if __name__=='__main__':main()
