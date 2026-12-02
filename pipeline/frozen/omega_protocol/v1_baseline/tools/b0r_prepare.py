from pathlib import Path
import csv, hashlib, json, difflib
B=Path(__file__).resolve().parents[1];P=B.parent/'v1_pilot';F=B.parent/'v1_freeze';D=B.parent/'v1_diagnostics'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text(encoding='utf-8'))
def save(p,obj):
    with p.open('x',encoding='utf-8') as f:json.dump(obj,f,indent=2,ensure_ascii=False)
def main():
    record=P/'wrapper_record.json';parent=P/'wrapper/pipeline.py'
    assert sha(B/'MAIN_BATCH_PLAN.json')=='9cfba8d875995c312f917436d72f4999167310c94874b448484790a0af9b8595','STOP_MAIN_BATCH_PLAN_CHANGED'
    assert sha(record)=='694dd80537102372eb04a4fb24df8546f04ce5711011c55c4fed18bbe771a355'
    assert sha(parent)==load(record)['wrapper_source_sha256']
    with (F/'code_hash_list.csv').open(encoding='utf-8-sig') as f:registry=list(csv.DictReader(f))
    for row in registry:assert sha(Path(row['path']))==row['sha256'],'STOP_CODE_HASH_MISMATCH'
    for p in (P/'wrapper').rglob('*'):
        if p.is_file():assert all(Path(x['path'])!=p and x['sha256']!=sha(p) for x in registry),'STOP_WRAPPER_IS_FROZEN_SCIENTIFIC_CODE'
    for p,expected in [(F/'freeze_record.json','74bb80b5afbf6ef20d53ac84fc40a9116c7cb853ce30c1d20cee2524ed3982d6'),(D/'diagnostic_record.json','1d28c4d256de33fe9fe531b1859e10849228d5bb0c06f31be0591fd6000b0e7a'),(P/'pilot_record.json','1c1f586ebe08880ce148ed015f778060ab30ac5f4572f74e8e6e7b175eb729b7'),(F/'seed_manifest.csv','234bc802519f488882731f6cc32976e2858331987106940ae4be5f1321371aea')]:assert sha(p)==expected
    old=parent.read_text(encoding='utf-8')
    a=old.index('def invoke(');z=old.index('    env=os.environ.copy()',a)
    replacement="""def effective_config(name,argv,meta):
    # One resolved profile is used for the child environment, checked CLI and audit.
    cfg=load(CONFIG)
    area=meta['area']
    require(area in ('HISTORICAL','PILOT','TUNING'),'Unknown execution area')
    explicit=meta.get('effective_config')
    if area=='TUNING':
        require(explicit is not None,'Missing explicit TUNING profile')
    if explicit is None and area!='HISTORICAL':
        explicit=dict(TRIALS=1,MAX_FOLDER_RSN=15000,WORKERS=1,SAMPLING_SEED=meta.get('actual_decoder_seed',''))
    if explicit is None:
        explicit=dict(TRIALS=meta.get('internal_trials',cfg['TRIALS']),MAX_FOLDER_RSN=meta.get('H_max',cfg['MAX_FOLDER_RSN']),SAMPLING_SEED=meta.get('actual_decoder_seed',cfg['SAMPLING_SEED']))
    cfg.update(meta.get('primary_abundance_and_channel',{}))
    cfg.update(explicit)
    if area!='HISTORICAL':
        require(int(cfg['TRIALS'])==1 and int(cfg['WORKERS'])==1 and int(cfg['MAX_FOLDER_RSN']) in (15000,20000),'Invalid operational profile')
        if name!='encoder':
            require(str(cfg['SAMPLING_SEED'])==str(meta['manifest_uint32']) and str(cfg['SAMPLING_SEED'])!= '20260808','Invalid operational sampling seed')
    if name!='encoder':
        fields={'--workers':'WORKERS'}
        if name in ('fallback','sample'):
            stage='FILE' if name=='sample' else 'FOLDER'
            fields.update({'--seed':'SAMPLING_SEED','--bias-seed':'BIAS_SEED','--weight-mean':'WEIGHT_MEAN','--bias-multiplier':'BIAS_MULTIPLIER','--file-sigma-mean':'FILE_SIGMA_MEAN','--file-sigma-sd':'FILE_SIGMA_SD','--file-sigma-min':'FILE_SIGMA_MIN','--file-sigma-max':'FILE_SIGMA_MAX','--sub-rate':stage+'_SUB_RATE','--del-rate':stage+'_DEL_RATE','--ins-rate':stage+'_INS_RATE'})
        if name=='sample':
            fields.update({'--trials':'TRIALS','--sampling-numbers':'BASE_FILE_RSN'})
        if name=='fallback':
            start=argv.index('--folder-rsns')+1
            expected=list(map(str,range(int(cfg['FOLDER_STEP']),int(cfg['MAX_FOLDER_RSN'])+1,int(cfg['FOLDER_STEP']))))
            require(argv[start:start+len(expected)]==expected and (start+len(expected)==len(argv) or argv[start+len(expected)].startswith('--')),'CLI/checkpoint profile mismatch')
        for cli,key in fields.items():
            require(float(flag(argv,cli))==float(cfg[key]),'CLI/config mismatch: '+key)
    return cfg

def invoke(logdir,name,argv,parent,meta,cwd):
    verify(parent);verify(CONFIG)
    cfg=effective_config(name,argv,meta)
    workers=int(cfg['WORKERS'])
"""
    new=old[:a]+replacement+old[z:]
    new=new.replace("rec=dict(**meta,stage=name,argv=argv,","rec=dict(**meta,resolved_config=cfg,child_thread_settings={k:env[k] for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS')},stage=name,argv=argv,")
    out=B/'wrapper_v2_tuning_binding';out.mkdir()
    wp=out/'pipeline.py';wp.write_bytes(new.encode())
    compile(new,str(wp),'exec')
    diff=out/'binding.diff';diff.write_bytes(''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile='original/pipeline.py',tofile='wrapper_v2_tuning_binding/pipeline.py')).encode())
    (B/'tmp').mkdir(exist_ok=True)
    repair=dict(classification='OPERATIONAL_WRAPPER_BINDING_REPAIR',parent_wrapper_record_sha256=sha(record),parent_wrapper_source_sha256=sha(parent),new_wrapper_source_sha256=sha(wp),modified_files=[str(wp)],exact_diff_reference=str(diff),diff_sha256=sha(diff),repair_reason='TUNING_CHILD_ENV_HISTORICAL_OVERRIDE',frozen_code_membership=False,code_list_sha256=sha(F/'code_hash_list.csv'),scientific_binary_changed=False,encoder_changed=False,decoder_changed=False,RNG_changed=False,protocol_changed=False,tuning_scientific_measurement_started=False)
    save(B/'WRAPPER_BINDING_REPAIR_RECORD.json',repair)
    print('Membership PASS; OPERATIONAL_WRAPPER_BINDING_REPAIR recorded before scientific executions.')
if __name__=='__main__':main()
