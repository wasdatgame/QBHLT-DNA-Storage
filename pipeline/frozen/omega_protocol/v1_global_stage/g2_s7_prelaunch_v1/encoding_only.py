"""G2a encoder-only batch. There is no sampler or decoder in this entry point."""
from prelaunch_common import *
from collections import defaultdict
from pathlib import Path
from shutil import disk_usage
from functools import reduce
from operator import xor
import re, sys, importlib.util, traceback

sys.path.insert(0,str(R))
from replay_readiness import tree_module, host_env
from readiness_controller import Controller, run_child, manifest

CYG=Path('$USER_PROFILE/.cache/qblt-reproduction-tools/cygwin/bin')
EXE=G/'global_build/RB1_B_global.exe'
G0PMF=G/'global_build/NATIVE_G0_CANONICAL.pmf'
DEG=G/'g1_tuning/degree_replay_probe.exe'
LOCAL=G.parent/'v1_candidate_prereq/rb1_freeze/RB1_LOADER_INPUT.pmf'
PART_REF=R/'SECTION7_INPUT_BINDINGS_AND_FAILURE_EVIDENCE.json'
ENC_ROOT=OUT/'encode_only'

def module(path,name):
    s=importlib.util.spec_from_file_location(name,path)
    obj=importlib.util.module_from_spec(s)
    s.loader.exec_module(obj)
    return obj

PREF=A/'preflight_a.py'
PREF_HASH='bd480522c65fcaeed1517925f186382179017d16f2dc33ab7f9ad11965115481'
BASELINE_HASH='7322cddd56f4b4385dcbcf595f531eeca54c3b279ef829bb908428ee4e55772c'
ALPHA=bytes.maketrans(b'ACGT',b'0123')
HP=re.compile(rb'([ACGT])\1{3}')
FATAL=re.compile(r'^\[global\]\[FATAL\] constraint/duplicate stuck: accepted=(\d+),',re.M)
ALLOWED=('RB1_B_global.exe','degree_replay_probe.exe')

class EncodingController(Controller):
    def __init__(self):
        self.root=ENC_ROOT.resolve()
        check(self.root==ENC_ROOT and OUT.name=='g2_s7_prelaunch_v1','STOP_ENCODER_SCOPE')
        self.root.mkdir(exist_ok=True)
        self.workers=4

def invoke(tree, exe, args, cwd, env, stage, stop):
    check(Path(exe).name in ALLOWED,'STOP_EXECUTABLE_NOT_ENCODING')
    check(disk_usage(OUT).free>=10_000_000_000+16_000_000,'STOP_ENCODING_DISK_RESERVE')
    argv=[str(exe),*args]
    put(cwd/(stage+'_COMMAND.json'),dict(argv=argv,cwd=str(cwd),environment=env))
    native=host_env(env,CYG/'bash.exe')
    with (cwd/(stage+'.stdout')).open('xb') as so,(cwd/(stage+'.stderr')).open('xb') as se:
        result=run_child(tree,argv,cwd,native,so,se,600,stop)
    put(cwd/(stage+'_EXIT.json'),result)
    if result['reason']=='CONTROLLED_STOP':raise RuntimeError('CONTROLLED_STOP_TREE_EMPTY')
    check(result['reason'] is None and result['tree']['active_processes']==0,'STOP_ENCODING_CHILD_UNVERIFIED '+stage)
    return result['returncode']

def opt(argv, key):
    check(argv.count(key)==1,'STOP_ENCODING_ARG '+key)
    return argv[argv.index(key)+1]

def reference(sheet):
    r,p=int(sheet['r']),sheet['prefix']
    h,o=Path(sheet['G0_H']),Path(sheet['G0_oligo'])
    rec=Path(sheet['G0_receipt'])
    identity=read(rec)
    basis=(identity['r'],identity['prefix'],identity['role'],identity['status'])
    check(basis==(r,p,'RB1','COMPLETE'),'STOP_BAD_G0_ENCODING_RECEIPT')
    hashes=identity['hashes']
    inv=rec.with_name('encoder.json')
    for path in (h,o,inv):info(path,hashes[path.name])
    call=read(inv)
    cfg=call['config']; argv=call['argv']
    check(call['effective_config']==cfg and call['exe_sha256']==BASELINE_HASH and call['exit_code']==0,
        'STOP_BASELINE_NATIVE_CONTRACT')
    check((cfg['r'],cfg['prefix'],cfg['t'],cfg['area'],cfg['profile'],cfg['selector'],cfg['global_policy'])==
          (r,p,1,'TUNING','FROZEN_PRIMARY','FIRST_BP_SUCCESS','BASELINE_GLOBAL_FIXED'),'STOP_FROZEN_G0_CONFIG')
    check((opt(argv,'--seed'),opt(argv,'--gseed'))==(sheet['local_seed'],sheet['global_seed'])
          and (cfg['local_seed'],cfg['global_seed'])==tuple(map(int,(sheet['local_seed'],sheet['global_seed']))),
          'STOP_ENCODER_SEED_MISMATCH')
    expected={'-K':'288','-N':'432','--N-global':'204','--local-c':'0.025','--local-delta':'0.1',
       '--global-c':'0.01','--global-delta':'0.001','--global-low-mode':'random','--global-high-mode':'random',
       '--graphs-per-enc-seed':'1000','--max-enc-seed-attempts':'5','--global-barcode':p+'G'}
    check(len(argv)==1+2*(len(expected)+8),'STOP_ENCODER_OPTION_COUNT')
    for tag,value in expected.items():
        flag=opt(argv,tag)
        check((float(flag)==float(value) if tag=='--global-delta' else flag==value),'STOP_BAD_ENCODER_FLAG '+tag)
    sources=[]
    for i,suffix in enumerate('ATC',1):
        tag=p+suffix
        src=nt(opt(argv,'--input'+str(i)))
        check(opt(argv,'--barcode'+str(i))==tag and src.name==f'source_{tag}.txt','STOP_SOURCE_BARCODE')
        info(src,hashes[src.name])
        info(rec.with_name(src.name),hashes[src.name])
        info(Path(sheet['source_'+suffix]),hashes[src.name])
        sources.append(src)
    return h,o,sources,argv,cfg

def payload_and_dna(raw, graph, sources, key):
    symbols=[]
    for source in sources:
        src=source.read_bytes().splitlines()
        check(len(src)==288 and all(len(v)==360 and not v.strip(b'01') for v in src),'STOP_SOURCE_BITS '+key)
        symbols.extend(int(v,2) for v in src)
    seq=raw.splitlines()
    check(len(seq)==1500 and len(set(seq))==1500,'STOP_DUPLICATE_OLIGO '+key)
    for i,v in enumerate(seq,1):
        suffix=v[4:]
        gc=suffix.count(b'G')+suffix.count(b'C')
        check(len(suffix)==204 and 45*204<=gc*100<=55*204 and HP.search(suffix) is None
              and not set(suffix)-{65,67,71,84},f'STOP_DNA_CONSTRAINT {key} {i}')
        observed=int(v[20:200].translate(ALPHA),4)
        wanted=reduce(xor,(symbols[j-1] for j in graph[i]),0)
        check(observed==wanted,f'STOP_PAYLOAD_XOR_MISMATCH {key} {i}')
    return len(seq)

def archive_index():
    hits=defaultdict(dict)
    for root in (A,E):
        for row in rows(root/'G2_ENCODING_FILE_MANIFEST.csv'):
            if row.get('candidate',row.get('arm'))!='G2a' or row.get('attempt','primary')!='primary':
                continue
            k=int(row['r']),row['prefix']
            kind=row['kind']
            check(kind not in hits[k],'STOP_REUSE_DUPLICATE')
            hits[k][kind]=info(root/row['path'],row['sha256'])
    check(len(hits)==288 and all(set(v)=={'H','oligo'} for v in hits.values()),'STOP_REUSE_COVERAGE')
    return hits

def validate_block(job,cwd,stop,a,tree):
    sheet=job['sheet']; r,p=int(sheet['r']),sheet['prefix']; key=job['key']
    h0,o0,sources,argv,cfg=reference(sheet)
    _,lh0,g0=a.read_h(h0); _,lo0=a.oligos(o0,p)
    if job['reused']:
        refs=job['reused']
        for binding in refs.values():info(binding['path'],binding['sha256'])
        h,o=Path(refs['H']['path']),Path(refs['oligo']['path'])
        action='REUSED'
    else:
        c=dict(cfg,global_policy='G2a',GLOBAL_POLICY='G2a',global_tuple_id='G2a',
               global_pmf_path=str(PMF),global_pmf_sha256=digest(PMF),execution_id='SECTION7_G2A_ENCODING_ONLY')
        env={k:str(v) for k,v in c.items() if k.isupper()}
        env.update({'OMEGA_'+k:str(v) for k,v in c.items()})
        env.update(BIAS_SEED=str(c['bias_seed']),SAMPLING_SEED=str(c['sampling_seed']),
                   PREREQ_LOCAL_PMF=pos(LOCAL),PREREQ_DIAGNOSTIC=pos(cwd/'diagnostic.csv'),
                   GLOBAL_STAGE_PMF=pos(PMF),GLOBAL_POLICY='G2a',WORKERS='1',OMP_NUM_THREADS='1',
                   OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',LC_ALL='C.UTF-8',LANG='C.UTF-8',
                   TEMP=str(cwd),TMP=str(cwd),TMPDIR=pos(cwd))
        rc=invoke(tree,EXE,argv[1:],cwd,env,'encode',stop)
        stderr=(cwd/'encode.stderr').read_text(encoding='utf8',errors='replace')
        if rc!=0:
            fatal=FATAL.search(stderr)
            put(cwd/'ENCODER_FAILURE_EVIDENCE.json',dict(key=key,returncode=rc,global_failure=fatal.group(0) if fatal else None))
            check(not (rc==1 and fatal),'STOP_SECTION7_NEW_ENCODING_LOSS '+key)
            raise ValueError('STOP_UNCLASSIFIED_ENCODING_FAILURE '+key)
        hs=[h for h in cwd.glob('H_*.txt') if h.name!='H_pending.txt']
        check(len(hs)==1 and stderr.count('[local][SELECTED]')==3 and '[sanity] row_global=1500' in stderr,
              'STOP_ENCODING_OUTPUT_COVERAGE '+key)
        h,o=hs[0],cwd/'encoded_oligos.txt'
        action='ENCODED'
    _,lh,g2=a.read_h(h); raw,lo=a.oligos(o,p)
    check(lh==lh0 and lo==lo0,'STOP_LOCAL_IDENTITY '+key)
    dna=payload_and_dna(raw,g2,sources,key)
    data=[]
    for mode,pmf in (('G0',G0PMF),('G2a',PMF)):
        check(invoke(tree,DEG,[pos(pmf),sheet['global_seed']],cwd,
              dict(OMP_NUM_THREADS='1',TEMP=str(cwd),TMP=str(cwd),TMPDIR=pos(cwd)),'degrees_'+mode,stop)==0,
              'STOP_DEGREE_PROBE '+key)
        points=[int(v) for v in (cwd/('degrees_'+mode+'.stdout')).read_bytes().splitlines()]
        check(len(points)==204,'STOP_DEGREE_COUNT '+key)
        data.append(points)
    changed=same=0
    for row in range(1297,1501):
        i=row-1297
        x,y=len(g0[row]),len(g2[row])
        check(x==data[0][i] and y==data[1][i] and y in a.TRANSITIONS['G2a'].get(x,{x})
              and y!=1 and not 72<=y<=85,'STOP_DEGREE_TRANSITION '+key+' '+str(row))
        if x==y:
            check(g0[row]==g2[row],'STOP_SAME_DEGREE_NEIGHBORS '+key+' '+str(row))
            same+=1
        else:changed+=1
    return dict(key=key, status='COMPLETE',action=action,H=info(h),oligo=info(o),G0_H=info(h0),G0_oligo=info(o0),
                local_oligos=1296,local_H_identical=True,degree_rows=204,same_degree_neighbors=same,
                changed_degree=changed,payload_xor_rows=dna,DNA_rows=dna,original_encoding_argv=argv,
                inputs=[info(src) for src in sources],local_seed=int(sheet['local_seed']),global_seed=int(sheet['global_seed']))

def main():
    check(read(OUT/'PROTOCOL_DEVIATION_DECISION_FINAL.json')['whole_read_crc_peeling_approved'] is False,'STOP_SCOPE')
    freeze=read(P/'G2_SECTION7_PREPARATION_FREEZE.json')
    layout=P/'TUNING_QUAD_BLOCK_PLAN_2048.csv'
    evidence=info(layout,freeze['records_sha256'][layout.name])
    prior_info=info(PART_REF,'7ad4ec7797e6bb74db7e96d2becb4482fbe3fa5d39f1ad061d559370ee5a60b6')
    prior=read(PART_REF)['historical_G0_failures']
    check({(x['r'],x['prefix']) for x in prior}==PARTIAL and all(x['local_G0_G2a_bytes_match'] for x in prior),'STOP_PREVIOUS_FAILURE_KEYS')
    for x in prior:
        for record in x['evidence'].values():info(record['path'],record['sha256'])
    baseline=read(E/'G2_CHECK_CANDIDATE_FREEZE.json')
    pins=[info(PREF,PREF_HASH),info(PMF,freeze['PMF']['pmf_sha256']),info(CDF,freeze['PMF']['cdf_sha256']),
          info(G0PMF,freeze['G0']['pmf_sha256']),info(EXE,baseline['encoding_implementation'][EXE.name]['sha256']),
          info(DEG,baseline['encoding_implementation'][DEG.name]['sha256']),
          info(LOCAL,baseline['comparison']['local_pmf_sha256']),info(Path(__file__)),info(R/'readiness_controller.py')]
    for name in ('bash.exe','cygwin1.dll','cygstdc++-6.dll','cyggcc_s-seh-1.dll','cyggomp-1.dll'):
        expected=baseline['preserved_stage_code_and_runtime'][name]
        pins.append(info(expected['path'],expected['sha256']))
    archived=archive_index()
    sheets=rows(layout)
    check(len(sheets)==2048 and len({(x['r'],x['prefix']) for x in sheets})==2048,'STOP_ENCODE_PLAN')
    prior_reservation=16_000_000_000
    free=disk_usage(OUT).free
    check(free>=prior_reservation,'STOP_ENCODING_DISK_RESERVE')
    jobs=[]
    for x in sheets:
        r,p=int(x['r']),x['prefix']
        if (r,p) in PARTIAL:continue
        must_reuse=x['G2a_state']=='REUSE_VERIFIED_G2a_ENCODING'
        check(must_reuse==((r,p) in archived),'STOP_G2A_REUSE_CONTRACT '+str((r,p))+' '+x['G2a_state'])
        jobs.append(dict(key=f'r{r:02d}_{p}',sheet=x,reused=archived.get((r,p))))
    check(len(jobs)==2046 and sum(j['reused'] is not None for j in jobs)==288,'STOP_EXPECTED_1758_NEW_288_REUSE')
    put(OUT/'ENCODING_ONLY_FREEZE.json',dict(frozen_at_kst=now(),authorized_scope='G2a ENCODING_ONLY',
        new_encodes=1758,already_recorded_failures=2,reused=288,workers=4,threads_per_worker=1,
        encoding_space_admission_bytes=prior_reservation,free_bytes=free,
        source=evidence,existing_failure_receipt=prior_info,toolchain=pins))
    ctrl=EncodingController()
    a=module(PREF,'frozen_encoder_checks')
    tree=tree_module()
    workloads=sorted(jobs,key=lambda j:(j['reused'] is not None,j['key']))
    receipts=[]
    for start in range(0,len(workloads),128):
        # Controller maintains the exclusive OS lock within each bounded dispatch.
        # The enclosing session holds a second independent exclusive lock for the entire batch.
        receipts.extend(ctrl.run(workloads[start:start+128],lambda j,c,s:validate_block(j,c,s,a,tree)))
        print('verified encode receipts',len(receipts),'/',len(jobs),flush=True)
    put(OUT/'G2A_ENCODING_INDEX.json',dict(status='PASS',receipts=[info(ENC_ROOT/x['key']/'COMPLETE.json',x['receipt_sha256']) for x in receipts],
        confirmed_failures=prior,success=2046,reused=288,new_success=1758,new_read_decode_scoring_executed=False))

if __name__=='__main__':
    import msvcrt
    try:
        with (OUT/'ENCODING_PROCESS.lock').open('a+b') as lock:
            lock.seek(0)
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            main()
    except Exception as exc:
        put(OUT/'ENCODING_STOP.json',dict(status='STOP_SECTION7_ENCODING',at_kst=now(),detail=str(exc),
            traceback=traceback.format_exc(),successful_receipts=len(list(ENC_ROOT.glob('*/COMPLETE.json')))))
        print(str(exc),file=sys.stderr,flush=True)
        raise
