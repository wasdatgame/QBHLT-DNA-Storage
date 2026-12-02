"""Readiness-only actual encodes for two historical G0 failures; Stage 1 sampler check, no decoder."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Event
import json,sys,shlex,re,time
from readiness_controller import Controller, run_child, sha, rd, record, must
from replay_readiness import tree_module, host_env, rows,pos,put

OUT=Path(__file__).resolve().parent
G=OUT.parent
P=G/'g2_tuning_section7_prep_v1'
D=G/'g2_design_score_2026_11_24_v2'
E=G/'g2_check_preflight_v2'
KEYS={(21,'TCG'),(49,'GAG')}
PMF='4dbe275d2946e80cbfdc63dda622c5e207519213c93c2e105522c111dd4a95ef'
ENC='c45e9c80eb74eed36e681d77e7e921f2eaf68faf48e7a1cfda04da33e94ef755'

def primary(argv,label):
    must(argv.count(label)==1,label)
    return argv[argv.index(label)+1]

def call(tree,args,folder,extra,stage,stop,timeout=600):
    record(folder/(stage+'_COMMAND.json'),dict(argv=args,cwd=str(folder),environment=extra))
    with (folder/(stage+'.stdout')).open('xb') as so,(folder/(stage+'.stderr')).open('xb') as se:
        rec=run_child(tree,args,folder,host_env(extra,args[0]) if stage=='sample' else {**host_env({},Path(C)/'bash.exe'),**extra},
                      so,se,timeout,stop)
    record(folder/(stage+'_EXIT.json'),rec)
    if rec['reason']=='CONTROLLED_STOP':raise RuntimeError('CONTROLLED_STOP_TREE_EMPTY')
    must(rec['reason'] is None,stage+' timeout')
    return rec['returncode']

def attempt(job,cwd,stop,tree,f,orig,sheets,preflight):
    r,p=job['r'],job['prefix']
    entry=orig[r,p]
    for x in ('original_complete','original_invocation'):
        ev=entry[x]
        must(sha(ev['path'])==ev['sha256'],'frozen P0 receipt')
    for x in entry['source_bindings']:
        ev=x['original']
        must(sha(ev['path'])==ev['sha256'],'frozen P0 source')
    old=entry['argv']
    config_path=Path(entry['original_invocation']['path']).with_name('CONFIG.json')
    must(sha(config_path)==rd(entry['original_complete']['path'])['output_hashes'][r'native\CONFIG.json'],'P0 config hash')
    cfg=rd(config_path)['config']
    must(cfg['r']==r and cfg['prefix']==p and str(cfg['local_seed'])==primary(old,'--seed') and
         str(cfg['global_seed'])==primary(old,'--gseed') and cfg['selector']=='FIRST_BP_SUCCESS','P0 encoder settings')
    fexe=f['encoding_implementation']['RB1_B_global.exe']
    pmf=Path(f['candidate']['pmf_path'])
    local=Path(preflight.LOCAL_PMF)
    must(sha(fexe['path'])==fexe['sha256']==ENC and sha(pmf)==f['candidate']['pmf_sha256']==PMF
        and sha(local)==f['comparison']['local_pmf_sha256'],'candidate/encoder bindings')
    cdf=G/'g2_definition_lock_windows_preflight_2026_11_24_attempt02/loader_probe/G2a.cdf.f64le'
    must(sha(cdf)==f['candidate']['cdf_sha256'],'frozen candidate CDF')
    enc=cwd/'encode';enc.mkdir()
    extra={k:str(v) for k,v in cfg.items() if k.isupper()}
    extra.update({'OMEGA_'+k:str(v) for k,v in cfg.items()})
    extra.update(BIAS_SEED=str(cfg['bias_seed']),SAMPLING_SEED=str(cfg['sampling_seed']))
    extra.update(TEMP=str(enc),TMP=str(enc),TMPDIR=pos(enc),PREREQ_DIAGNOSTIC=pos(enc/'diagnostic.csv'),
                 GLOBAL_POLICY='G2a',GLOBAL_STAGE_PMF=pos(pmf),PREREQ_LOCAL_PMF=pos(local),
                 WORKERS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',
                 LC_ALL='C.UTF-8',LANG='C.UTF-8',PYTHONDONTWRITEBYTECODE='1')
    rc=call(tree,[fexe['path'],*old[1:]],enc,extra,'encode',stop)
    out_seq=None
    if rc==0:
        h=[x for x in enc.glob('H_*.txt') if x.name!='H_pending.txt']
        must(len(h)==1 and (enc/'encoded_oligos.txt').is_file(),'candidate encode output')
        out_seq=(enc/'encoded_oligos.txt').read_bytes()
        hh=h[0]
        preflight.oligos(enc/'encoded_oligos.txt',p)
        must((enc/'encode.stderr').read_text(encoding='utf8').count('[local][SELECTED]')==3,'local completion evidence')
    else:
        err=(enc/'encode.stderr').read_text(encoding='utf8',errors='replace')
        must(rc==1 and re.search(r'^\[global\]\[FATAL\] constraint/duplicate stuck:',err,re.M),'unclassified encoder failure')
        hh=enc/'H_pending.txt'
    partial=entry['partial_G0_only_for_local_identity_comparison']
    must(all(sha(x['path'])==x['sha256'] for x in partial),'retained P0 local proof')
    def local_h(file):
        return [line for line in Path(file).read_bytes().splitlines(keepends=True) if int(line.split()[0])<=1296]
    old_h,old_o=(x['path'] for x in partial)
    raw_o=out_seq if rc==0 else (enc/'encoded_oligos.pending.txt').read_bytes()
    must(local_h(hh)==local_h(old_h) and raw_o.splitlines(keepends=True)[:1296]==Path(old_o).read_bytes().splitlines(keepends=True)[:1296],
         'STOP_FAILED_PAIR_LOCAL_IDENTITY')
    common=[x for x in sheets if x['r']==str(r) and x['prefix']!=p]
    must(len(common)==31 and all(x['G0_state']=='REUSE_G0_ENCODING' for x in common),'31 available prefixes')
    plan=rd(E/'RESERVED_READ_INVOCATION_PLAN_NOT_AUTHORIZED.json')
    sampler=next(x for x in plan['command_plan'] if x['arm']=='G0' and x['r']==9 and x['stage']=='sample')
    core=f['preserved_stage_code_and_runtime']['sampling_total_gaussian_file.py']
    must(sha(core['path'])==core['sha256'],'frozen sampler')
    tau_plan=[x for x in rows(P/'TUNING_MEASUREMENT_JOBS_1664.csv') if x['arm']=='G0' and int(x['r'])==r and x['trial']=='1']
    must(len(tau_plan)==1,'trial-1 planned seed')
    sd=tau_plan[0]['sampling_seed']
    trace=G/'posthoc_stage2_trace_288/build/qblt_fallback_global_gaussian_exact.cpp'
    contract=rd(P/'STAGE_CONTRACT_REFERENCE.json')
    trace_cmd=next(x for x in plan['command_plan'] if x['arm']=='G0' and x['r']==9 and x['stage']=='trace')
    must(sha(trace_cmd['argv'][0].replace('/cygdrive/c/','C:/',1))==f['preserved_stage_code_and_runtime']['qblt_fallback_stage2_trace.exe']['sha256'],'trace binary binding')
    source=trace.read_text(encoding='utf8')
    must('stable_seed(a.seed, attempt)' in source and 'x.barcode + ":" + std::to_string(x.trial) + ":folder"' in source and
         '"SOURCE_SAMPLING"' in source and '"IDS_ERRORS"' in source and primary(trace_cmd['argv'],'--bias-seed')=='20260819', 'frozen stage2 key behavior')
    common_stage2={}
    plans={}
    for side in ('P31','P32' if out_seq is not None else 'P31_ISOLATED_DUP'):
        root=cwd/side;root.mkdir()
        seq_by={}
        for x in common:
            file=Path(x['G0_oligo'])
            ref=x['G0_receipt']
            must(sha(file)==rd(ref)['hashes'][file.name],'original common oligo')
            seq_by[x['prefix']]=file.read_bytes()
        if side=='P32':seq_by[p]=out_seq
        def seed_key(b):
            h=1469598103934665603 ^ int(sd)
            for c in (b+':1:folder').encode():h=((h^c)*1099511628211) & ((1<<64)-1)
            return h
        common_stage2[side]={k+b:seed_key(k+b) for k in seq_by if k!=p for b in 'ATC'}
        n=len(seq_by)
        pool=root/'pool.txt'
        raw=b''.join(seq_by[k] for k in sorted(seq_by))
        must(len(raw.splitlines())==n*1500,'real pool size')
        put(pool,raw)
        argv=sampler['argv'].copy()
        replaces={'--input-file':pos(pool),'--output-root':pos(root/'samples'),'--expected-total':str(n*1500),
                  '--expected-local-barcodes':str(n*3),'--seed':sd}
        for name,value in replaces.items():
            must(argv.count(name)==1,'frozen sampler flag '+name)
            argv[argv.index(name)+1]=value
        must(argv[2:][0]=='--input-file' and argv[1]==pos(core['path']) and
             primary(argv,'--bias-seed')=='20260819' and primary(argv,'--trials')=='1','sample settings')
        control={**sampler['controlled_environment'],'TEMP':str(root),'TMP':str(root),'TMPDIR':pos(root),
                 'OMEGA_r':str(r),'SAMPLING_SEED':sd,'OMEGA_sampling_seed':sd}
        cmd=sampler['command'][:4]+['exec '+shlex.join(argv)]
        must(call(tree,cmd,root,control,'sample',stop)==0,'STOP_PARTIAL_POOL_SAMPLER_FAIL')
        plans[side]=dict(geometry=[n*1500,n*3],pool_sha256=sha(pool),expected_flags=replaces)
    first,second=plans.keys()
    barcodes=[x['prefix']+b for x in common for b in 'ATC']
    must(common_stage2[first]==common_stage2[second] and set(common_stage2[first])==set(barcodes),'STOP_PARTIAL_POOL_STAGE2_COMMON_KEYS')
    for b in barcodes:
        addr=f'samples/{b}/sampling_5000/sample_001.txt'
        must(sha(cwd/first/addr)==sha(cwd/second/addr),'STOP_PARTIAL_POOL_COMMON_READ_MISMATCH '+b)
    return dict(r=r,prefix=p,candidate_encoding=('COMPLETE' if rc==0 else 'EXPECTED_GLOBAL_FAILURE'),
           local_bytes_same_as_G0=True,geometry_comparison=plans,stage1_paired_file_count=93,
           experiment_controls='31 common prefixes use proven G0 sequences as fixture; optional extra prefix is actual G2a.',
           stage2_common_key_and_seed_match_static=True,stage2_common_key_count=len(common_stage2[first]),
           stage2_trace_source_sha256=sha(trace),stage2_seed_keys=common_stage2[first],stage2_native_execution=False,new_outcome_or_score=False)

def main():
    ctrl=Controller(OUT/'partial_fixture',2)
    f=rd(E/'G2_CHECK_CANDIDATE_FREEZE.json')
    handoff=rd(P/'G2_SECTION7_PREPARATION_HANDOFF.json')
    supplement=handoff['p0_source_disposition_update']
    must(sha(supplement['path'])==supplement['sha256'],'historical P0 supplement')
    orig={(x['r'],x['prefix']):x for x in rd(supplement['path'])['pairs']}
    must(set(orig)==KEYS,'exact authorized failed pairs')
    jobs=[dict(key=f'r{r:02d}_{p}',mode='EXACT_FAILED_PAIR_ENCODING_AND_STAGE1_FIXTURE',r=r,prefix=p) for r,p in sorted(KEYS)]
    tree=tree_module()
    load=__import__('replay_readiness').load
    pa=G/'g2_definition_lock_windows_preflight_2026_11_24_attempt02/preflight_a.py'
    must(sha(pa)=='bd480522c65fcaeed1517925f186382179017d16f2dc33ab7f9ad11965115481','frozen preflight code reference')
    preflight=load(pa,'preflight_a_reference')
    sheets=rows(P/'TUNING_QUAD_BLOCK_PLAN_2048.csv')
    ctrl.run(jobs,lambda j,c,s:attempt(j,c,s,tree,f,orig,sheets,preflight))
    results=[rd(ctrl.root/j['key']/'COMPLETE.json')['observations'] for j in jobs]
    record(OUT/'FAILED_PAIR_WINDOWS_CRN_AUDIT.json',dict(status='PASS_ENCODING_AND_STAGE1_FIXTURE',
           full_stage2_partial_pool_native_CRN='NOT_VERIFIED',records=results,scientific_production_started=False))
    print('R3 two exact historical failed pair encodes plus 31-prefix sampler PASS',flush=True)
C='$USER_PROFILE/.cache/qblt-reproduction-tools/cygwin/bin'
if __name__=='__main__':
    try:main()
    except Exception as e:
        import traceback
        record(OUT/'FAILED_PAIR_STOP.json',dict(status='SECTION7_LAUNCH_BLOCKED',error=str(e),traceback=traceback.format_exc()))
        print('STOP',str(e),flush=True)
        sys.exit(2)
