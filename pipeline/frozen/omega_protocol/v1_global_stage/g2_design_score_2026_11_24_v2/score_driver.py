from common import *
from concurrent.futures import ThreadPoolExecutor
from threading import Lock

TIMEOUT=600
BINARY_HASHES={
    E/'sampling_total_gaussian_file.py':'bd02444d8383209b39eff5db76c971733892a890fb4ecd3e122422eb215e157c',
    E/'decoding_file.py':'34d0434cb73dbdfbf15b464ffa40c1bd43f9939abe8fa1fa82a1f7e12294b752',
    E/'qblt_exact_cluster_consensus_crc.exe':'4821f785127b79f301665009cfbef622aba67ef2f91b2b31387739cba13831d0',
    TRACE:TRACE_HASH,CEIL:CEIL_HASH,
}
PATH_FLAGS={
    'sample':{'--input-file','--output-root'},
    'cluster':{'--input-root','--output-root'},
    'local':{'--clustered-root','--encoded-root','--output-dir'},
    'trace':{'--input-file','--file-decode-results','--file-clustered-root','--encoded-root','--output-dir'},
}
LOG_LOCK=Lock()

def val(argv,flag):
    need(argv.count(flag)==1,f'flag {flag}')
    return argv[argv.index(flag)+1]

def change_paths(argv,values,stage):
    need(set(values)==PATH_FLAGS[stage],stage+' path mapping')
    new=list(argv)
    for flag,p in values.items():
        val(argv,flag)
        new[argv.index(flag)+1]=pos(path_guard(p))
    expected_indices={i+1 for i,v in enumerate(argv) if v in values}
    need(all(a==b or i in expected_indices for i,(a,b) in enumerate(zip(argv,new,strict=True))),
         'non-path flag changed')
    return new

def bind():
    prep=rd(A/'PREFLIGHT_STATUS.json')
    need(sha(A/'PREFLIGHT_STATUS.json')=='84c33a7b94ec170e34ca308788bb207fc36b7a55f3903672c86c88dda57a6c6e'
         and prep['status']=='READY_FOR_CLAUDE_PREEXECUTION_AUDIT' and
         not prep['g2_performance_evaluated'],'preflight A/B lock')
    actual={Path(p):h for p,h in BINARY_HASHES.items()}
    actual.update({
        A/'REVIEW_PACKAGE_A_FINAL.zip':'d28cf74a8ee3e5911930f8f17149dd2a3c7df46cbe2238cf15bd6b773392762e',
        A/'G2_ENCODING_FILE_MANIFEST.csv':'9d8219c8041f5a6d69d1668114edb21005d1435eae07ae2fbbe3a4c755c3e1a7',
        G/'QBHLT_G2_SPLIT_REVIEWED_CODEX_PACKET_2026-11-24/DESIGN_ALL_576.csv':'25780ad7843eea0df56167072e4d906f9a51d4cf0eebabe4987ac030eb94eda1',
        HIST/'build/qblt_fallback_global_gaussian_exact.cpp':'94d3138ac43af84e6068c5192f80566ae51df7af95f390cd11e53e6a4d5e52a0',
        HIST/'TRACE_BUILD_RECORD.json':'3634a78e5fc41969ae016128b36e752a30c15377f6c91955fbdbea1fa23ae34d',
        HIST/'stage2_analysis.py':'bc2da4112055c0d1bfee5e2a20bbd39debbf8c7d42284e444ebbbed281348d95',
        HIST/'stage2_inputs.py':'a5211bd31bbdcd787e385f4fb182a88916e520ab472b7de825fa9c780b94b12e',
        A/'lock_packet/G2a_LOADER_INPUT.pmf':'4dbe275d2946e80cbfdc63dda622c5e207519213c93c2e105522c111dd4a95ef',
        A/'lock_packet/G2b_LOADER_INPUT.pmf':'1e2ec6426dd05d8bf64c85cc02fa14d0eeb19fd546e44faa682984b3e723829b',
        A/'lock_packet/G2a_CDF_WITH_ZERO.f64le':'46a9666f5c17818ca1b5293b24c9143bf700b20978bf025d6eb975be55340f66',
        A/'lock_packet/G2b_CDF_WITH_ZERO.f64le':'1c2720ae4388608d902cd9a5c94bc159d1d73f5782186379a1329b349b7ce2c4',
    })
    for p,h in actual.items(): need(sha(path_guard(p))==h,'bound hash '+str(p))
    def track(p,expected=None):
        p=path_guard(p)
        if p not in actual: actual[p]=sha(p)
        need(expected is None or actual[p]==expected,'source hash '+str(p))
        return actual[p]
    track(A/'PREFLIGHT_STATUS.json')
    for f in (OUT/'common.py',OUT/'score_driver.py',OUT/'score_audit.py',OUT/'score_swap.py',
              OUT/'run_pipeline.py',OUT/'TEAM_PRE_SCORE_OUTPUT_CONTRACT_APPROVAL.json',
              OUT/'DRIVER_BINDING_NOTES.md'):
        track(f)
    for folder in (PK,ADD,OUT/'P0_STOP_EVIDENCE'):
        for f in folder.iterdir(): track(f)
    for n in ('bash.exe','python3.12.exe','cygwin1.dll','cygstdc++-6.dll','cyggcc_s-seh-1.dll','cyggomp-1.dll'):
        p=C/n
        if p.is_file(): track(p)
    for p in (E/'qblt_exact_cluster_consensus_crc.cpp',CEIL.with_suffix('.cpp'),
              CEIL.with_name('fallback_parent.cpp'),HIST/'build/STAGE2_TRACE.diff',
              G/'g1_tuning/scientific_analysis.py',A/'BASELINE_AND_FUTURE_EXECUTION_BINDING.json',
              A/'G2_ENCODING_ONLY_APPLICATION_CHECK.json',A/'G0_NATIVE_LOADER_EQUIVALENCE.json',
              A/'RNG_PAIRING_PREFLIGHT.json',A/'WINDOWS_ENVIRONMENT_BINDING.json'):
        track(p)
    evidence=rd(A/'BASELINE_AND_FUTURE_EXECUTION_BINDING.json')
    need(evidence['existing_RB1_G0_B_baseline_unit_keys']==576 and
         rd(A/'G2_ENCODING_ONLY_APPLICATION_CHECK.json')['status']=='PASS','192 preflight')
    keys=read_keys()
    manifest=G/'QBHLT_G2_SPLIT_REVIEWED_CODEX_PACKET_2026-11-24/DESIGN_ALL_576.csv'
    expected={(int(x['r']),x['prefix'],x['barcode'],int(x['trial'])):x['sampling_seed_uint32'] for x in rows(manifest)}
    need(len(keys)==len(expected)==576 and set(keys)==set(expected) and
         {r for r,_,_,_ in keys}==set(FAMILIES) and
         all(x['sampling_seed']==expected[k] for k,x in keys.items()),'design key or seed mismatch')
    need(sha(PK/'DESIGN_UNIT_KEYS_576.csv')==sha(A/'DESIGN_UNIT_KEYS.csv') and
         sha(PK/'G2_ENCODING_FILE_MANIFEST.csv')==sha(A/'G2_ENCODING_FILE_MANIFEST.csv'),'identical preflight manifests')
    prior={}
    for d,reg in ((HIST,{2,23,44}),(EXP,{13,31,57})):
        track(d/'UNIT_RESULTS.csv',rd(d/'COMPLETE.json')['hashes']['UNIT_RESULTS.csv'])
        track(d/'EXECUTED_COMMANDS.jsonl')
        for x in rows(d/'UNIT_RESULTS.csv'):
            if x['arm']=='RB1_G0_B':
                k=(int(x['r']),x['prefix'],x['barcode'],int(x['t']))
                need(k[0] in reg and k not in prior,'past G0 key')
                prior[k]=x['tau']
    need(prior=={(int(x['r']),x['prefix'],x['barcode'],int(x['trial'])):x['tau']
         for x in rows(PK/'G0_REFERENCE_TAU_576.csv')} and set(prior)==set(keys),'G0 reference provenance')
    pfx=sorted({k[1] for k in keys})
    need(len(pfx)==32,'prefix scope')
    paths={}
    for row in rows(PK/'G2_ENCODING_FILE_MANIFEST.csv'):
        cid=row['candidate']
        if cid=='G0_NATIVE':
            continue
        r=int(row['r']); p=row['prefix']; kind=row['kind']
        need(cid in ('G0_LOADER','G2a','G2b') and r in FAMILIES and p in pfx and kind in ('H','oligo'),'encode key')
        file=path_guard(A/row['path'])
        need(file.is_relative_to(A/'encode'/cid/f'r{r:02d}'/p),'frozen input parent')
        track(file,row['sha256'])
        key=(cid,r,p,kind)
        need(key not in paths,'duplicate frozen encoding path')
        paths[key]=file
    need(len(paths)==1152,'H/oligo artifact coverage')
    for r in FAMILIES:
        for p in pfx:
            original=RB/'units/encode/RB1'/f'r{r:02d}'/p
            receipt=original/'COMPLETE.json'
            track(receipt)
            files=rd(receipt)['hashes']
            for b in 'ATC':
                src=original/f'source_{p}{b}.txt'
                track(src,files[src.name])
    paths_manifest=[]
    for arm in ARMS:
        cid='G0_LOADER' if arm=='G0' else arm
        for r in FAMILIES:
            enc=source_root(arm,r)
            enc.mkdir(parents=True)
            with (enc/'encoded_oligos_all_32_groups.txt').open('xb') as pool:
                for p in pfx:
                    child=enc/p
                    child.mkdir()
                    copied=[(paths[cid,r,p,'H'],paths[cid,r,p,'H'].name),
                            (paths[cid,r,p,'oligo'],f'encoded_oligos_{p}.txt')]
                    copied.extend((RB/'units/encode/RB1'/f'r{r:02d}'/p/f'source_{p}{b}.txt',f'source_{p}{b}.txt') for b in 'ATC')
                    for source,name in copied:
                        dest=child/name
                        shutil.copyfile(source,dest)
                        track(dest,actual[source])
                        paths_manifest.append(dict(arm=arm,r=r,prefix=p,source=str(source),staged=str(dest),sha256=actual[source]))
                    raw_oligo=(child/f'encoded_oligos_{p}.txt').read_bytes()
                    lines=raw_oligo.splitlines()
                    need(len(lines)==1500 and all(len(line)==208 and line[:4]==
                         (p+('ATC'[j//432] if j<1296 else 'G')).encode()
                         for j,line in enumerate(lines)),'oligo slot mapping')
                    pool.write(raw_oligo)
            pool=enc/'encoded_oligos_all_32_groups.txt'
            track(pool)
            if arm=='G0':
                ref=RB/'units/encode/RB1'/f'r{r:02d}'/pool.name
                need(track(ref)==actual[pool],'pool differs '+str(r))
    writecsv(OUT/'ENCODING_STAGING_MANIFEST.csv',paths_manifest)
    checks={}
    immutable_profile_fields=('sampling','channel','bias')
    for r in FAMILIES:
        cell=f'RB1_G0_B/{family(r)}'
        host=HIST if r in (2,23,44) else EXP
        entry=next(x for x in evidence['trace_evidence'] if x['r']==r)
        p=Path(entry['trace_path'])
        track(p,entry['trace_sha256'])
        prior_note=[json.loads(line) for line in (host/'EXECUTED_COMMANDS.jsonl').read_text(encoding='utf8').splitlines()]
        prior_start=[x for x in prior_note if x['event']=='START' and x['cell']==cell]
        need(len(prior_start)==1 and prior_start[0]['stage']=='trace','prior trace invocation cardinality')
        rec=prior_start[0]
        need(rec['executable_sha256']==TRACE_HASH and nt(rec['argv'][0])==TRACE,'prior trace binary/origin')
        seed={x['sampling_seed'] for k,x in keys.items() if k[0]==r}
        need(seed=={val(rec['argv'],'--seed')},'reference trace seed')
        old=legacy_measure(r)
        stages={}
        for stage in ('sample','cluster','local','fallback'):
            f=old/'logs'/(stage+'.json')
            track(f)
            inv=rd(f)
            need(inv['exit_code']==0 and val(inv['argv'],'--workers')=='1','historical worker')
            if stage=='sample':
                need(val(inv['argv'],'--trials')=='1' and val(inv['argv'],'--sampling-numbers')=='5000'
                     and {val(inv['argv'],'--seed')}==seed,'Stage1 fixed seed/config')
            if stage=='fallback':
                need(inv['argv'][1:]==rec['original_argv'][1:],'historic vs retained actual trace flags')
            else:
                args=inv['argv']
                real=nt(args[1]) if args[0]=='python3' else nt(args[0])
                need(track(real)==inv['exe_sha256'],'historic Stage1 source/exe')
            stages[stage]=dict(argv=inv['argv'],reference=str(f),reference_sha256=actual[f])
        root=host/'trace_native'/cell/'trace'
        for f in root.glob('*.csv'): track(f)
        orig_local=old/'scratch/local/decode_results_all.csv'
        track(orig_local)
        track(old/'scratch/clustered/summary_all.csv')
        for n in ('ceiling.csv','COMPLETE.json','invocation.json'):
            track(RB/'ceiling'/f'r{r:02d}'/n)
        for prefix in pfx:
            for b in 'ATC':
                before=old/'scratch/clustered'/(prefix+b)/'sampling_5000/sample_001_crc_passed_consensus.txt'
                track(before)
                track(old/'scratch/samples'/(prefix+b)/'sampling_5000/sample_001.txt')
        checks[str(r)]=dict(legacy=stages,trace=rec,trace_sha256=entry['trace_sha256'],original_trace=str(p),
              old_stage1=str(orig_local),old_clustered=str(old/'scratch/clustered'),
              old_per_trial=str(root/'fallback_per_trial.csv'))
    for p in (OUT/'ENCODING_STAGING_MANIFEST.csv',): track(p)
    return actual,checks,pfx

def build_calls(check,prefixes):
    all_calls={}
    for arm,rs,is_repeat in [(a,FAMILIES,False) for a in ARMS]+[(a,(2,),True) for a in ARMS[1:]]:
        for r in rs:
            q=raw(arm,r,is_repeat)
            enc=source_root(arm,r)
            pool=enc/'encoded_oligos_all_32_groups.txt'
            ref=check[str(r)]
            st=ref['legacy']
            opts={
                'sample':{'--input-file':pool,'--output-root':q/'samples'},
                'cluster':{'--input-root':q/'samples','--output-root':q/'clustered'},
                'local':{'--clustered-root':q/'clustered','--encoded-root':enc,'--output-dir':q/'local'},
                'trace':{'--input-file':pool,'--file-decode-results':q/'local/decode_results_all.csv',
                         '--file-clustered-root':q/'clustered','--encoded-root':enc,'--output-dir':q/'fallback'}}
            chain=[(name,change_paths(st[name]['argv'] if name!='trace' else ref['trace']['argv'],
                         opts[name],name)) for name in opts]
            chain.append(('ceiling',[pos(CEIL),pos(pool),pos(enc),pos(q/'ceiling/local_positive'),
                                     'primary',pos(q/'ceiling/ceiling.csv')]))
            records=[]
            for name,argv in chain:
                env=dict(ref['trace']['effective_controlled_environment'])
                env.pop('OMEGA_STAGE2_TRACE_PATH',None)
                t=q/'tmp'/name
                env.update(TEMP=str(t),TMP=str(t),TMPDIR=pos(t))
                if name=='trace':
                    env['OMEGA_STAGE2_TRACE_PATH']=pos(tracefile(arm,r,is_repeat))
                command=[str(C/'bash.exe'),'--noprofile','--norc','-c','exec '+shlex.join(argv)]
                records.append(dict(stage=name,argv=argv,command=command,
                                    cwd=ref['trace']['cwd'],controlled_environment=env,timeout=TIMEOUT))
            all_calls[f'{arm}/{family(r)}'+('/repeat' if is_repeat else '')]=records
    return all_calls

def prepare():
    base,docs=preserve_inputs()
    actual,metadata,pfx=bind()
    doc=dict(r_metadata=metadata,commands=build_calls(metadata,pfx),prefixes=pfx,
             unit_count_per_arm=576,threads_per_process=1,concurrent_processes_up_to=4)
    path=OUT/'DRIVER_PLAN.json'
    writej(path,doc)
    actual[path]=sha(path)
    prior=HIST/'build/qblt_fallback_global_gaussian_exact.cpp'
    out=dict(status='FROZEN_BEFORE_G0_AND_G2_REPLAY',frozen_at_kst=now(),
             paths_and_sha256={str(p):h for p,h in sorted(actual.items())},
             zip_member_hashes=base,addenda_sha256=docs,intervals=list(DEPTHS),
             exact_driver_calls_path=str(path),design_families=list(FAMILIES),
             bypass_allowed=False,first_g2_score_seen=False,
             native_components={str(p):h for p,h in BINARY_HASHES.items()},
             trace_source_binding='source and binary match original TRACE_BUILD_RECORD',
             cluster_source_to_binary_bit_rebuild='NOT_VERIFIED',
             ceiling_source_to_binary_bit_rebuild='NOT_VERIFIED',
             ceiling_weight_inputs='positive local from original samples profile; folder weights from native profile, independently recomputed by frozen ceiling executable',
             primary_metric='immutable g2_design_gate.py; M7 delta <= -75 and encoding/ceiling losses=0',
             stage2_retention='native accepted-row trace and original summary/per-trial/abundance; Stage2 raw read/consensus excluded by approved contract',
             future_score_result_gate_requires='G0 full real replay, G2 matching row thresholds, both r02 repeat hashes',
             runtime_dll_hash_status='installed runtime paths hashed; historical loaded-DLL byte identity not independently asserted',
             os=platform.platform(),python=sys.version,seeds_and_outputs_scope='only 576 design units')
    f=OUT/'G2_FIRST_SCORE_FREEZE_RECORD.json'
    writej(f,out)
    put(OUT/'G2_FIRST_SCORE_FREEZE_RECORD.sha256',(sha(f)+'  '+f.name+'\n').encode('ascii'))
    print('P0 FREEZE',sha(f),flush=True)

def run_one(arm,r,repeat,prefixes,calls,on_stage1):
    home=raw(arm,r,repeat)
    home.mkdir(parents=True)
    conf=f'{arm}/{family(r)}'+('/repeat' if repeat else '')
    original=plan()['r_metadata'][str(r)]
    logs=home/'logs';logs.mkdir()
    for call in calls:
        name=call['stage']
        temp=Path(call['controlled_environment']['TEMP'])
        temp.mkdir(parents=True)
        if name=='ceiling':
            prepare_ceil(home,prefixes)
        e={k:v for k,v in os.environ.items() if
           not k.upper().startswith(('OMEGA_','PREREQ_','GLOBAL_STAGE_'))}
        e.update({k:str(v) for k,v in call['controlled_environment'].items()})
        e['PATH']=str(C)+os.pathsep+e.get('PATH','')
        with LOG_LOCK:
            log(OUT/'EXECUTED_COMMANDS.jsonl',dict(event='START',at_kst=now(),cell=conf,
                trace_sha256=TRACE_HASH if name=='trace' else None,**call))
        with (logs/(name+'.stdout')).open('xb') as so,(logs/(name+'.stderr')).open('xb') as se:
            result=subprocess.run(call['command'],cwd=path_guard(call['cwd']),env=e,stdout=so,stderr=se,timeout=call['timeout'])
        with LOG_LOCK:
            log(OUT/'EXECUTED_COMMANDS.jsonl',dict(event='END',at_kst=now(),cell=conf,stage=name,exit_code=result.returncode))
        need(result.returncode==0,f'{conf}/{name}: tool exit {result.returncode}; see {logs}', 
             'STOP_G0_REGRESSION_MISMATCH' if arm=='G0' else 'STOP_INCOMPLETE_SCORE_INPUT')
        if name=='local': on_stage1(arm,r,repeat,original)
    print('NATIVE COMPLETE',conf,flush=True)

def prepare_ceil(home,prefixes):
    prof=rows(home/'samples/oligo_abundance_profile.csv')
    values={p+b:[] for p in prefixes for b in 'ATC'}
    for x in prof:
        if x['is_local']=='1' and float(x['raw_abundance_weight'])>0.0:
            values[x['barcode']].append(x['sequence'])
    positive=home/'ceiling/local_positive'
    positive.mkdir(parents=True)
    for barcode,v in values.items():
        put(positive/(barcode+'.txt'),''.join(x+'\n' for x in v).encode('ascii'))

def run_group(jobs,on_stage1):
    all=plan()
    for start in range(0,len(jobs),4):
        group=jobs[start:start+4]
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures=[pool.submit(run_one,arm,r,repeat,all['prefixes'],
                      all['commands'][f'{arm}/{family(r)}'+('/repeat' if repeat else '')],on_stage1)
                     for arm,r,repeat in group]
            for f in futures: f.result()

def cli(logdir,program,argv):
    where=OUT/logdir
    where.mkdir(exist_ok=True)
    temp=where/'tmp';temp.mkdir(exist_ok=True)
    e={**os.environ,'TEMP':str(temp),'TMP':str(temp),'TMPDIR':str(temp),'PYTHONDONTWRITEBYTECODE':'1'}
    command=[sys.executable,'-B','-X','utf8',str(PK/program),*map(str,argv)]
    log(OUT/'EXECUTED_COMMANDS.jsonl',dict(event='START',at_kst=now(),stage=logdir,command=command,cwd=str(where)))
    with (where/'stdout.log').open('xb') as so,(where/'stderr.log').open('xb') as se:
        rc=subprocess.run(command,cwd=where,env=e,stdout=so,stderr=se).returncode
    log(OUT/'EXECUTED_COMMANDS.jsonl',dict(event='END',at_kst=now(),stage=logdir,exit_code=rc))
    need(rc==0,logdir+' '+str(where/'stderr.log'),'STOP_G0_REGRESSION_MISMATCH' if 'G0' in logdir else 'STOP_INCOMPLETE_SCORE_INPUT')
