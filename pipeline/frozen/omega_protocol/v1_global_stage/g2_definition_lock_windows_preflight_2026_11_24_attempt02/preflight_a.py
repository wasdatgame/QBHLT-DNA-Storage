import csv
import hashlib
import json
import os
import platform
import re
import struct
import subprocess
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

OUT = Path(__file__).resolve().parent
G = OUT.parent
O = G.parent
PROJECT = O.parent
DL = Path('$USER_PROFILE/Downloads')
ZIP = DL/'QBHLT_G2_CANDIDATE_DEFINITION_LOCK_REVIEW_2026-11-24 (1).zip'
ADDENDUM = DL/'CODEX_G2_PREFLIGHT_ADDENDUM_01 (1).md'
CLAUDE = DL/('Stage2_Trace_%EC%84%A4%EA%B3%84%EC%9A%A9%ED%99%95%EB%8C%80_%EB%8F%85%EB%A6%BD%EA%B2%80%EC%82%B0_%ED%8C%90%EC%A0%95%EB%AC%B8_2026-11-24.md')
PACKET = OUT/'lock_packet'
W = G/'global_build'
RB = O/'v1_rb1_tuning'
PR = O/'v1_candidate_prereq'
LOCAL_PMF = PR/'rb1_freeze/RB1_LOADER_INPUT.pmf'
NATIVE = PR/'candidate_encoder_B.exe'
EXE = W/'RB1_B_global.exe'
LOADER_PROBE = W/'global_loader_probe.exe'
DP = G/'g1_tuning/degree_replay_probe.exe'
C = Path('$USER_PROFILE/.cache/qblt-reproduction-tools/cygwin/bin')
FAMILIES = (2,13,23,31,44,57)
PMFS = {'G0_LOADER': 'G0_NATIVE_CANONICAL.pmf', 'G2a': 'G2a_LOADER_INPUT.pmf', 'G2b': 'G2b_LOADER_INPUT.pmf'}
MODES = ('G0_NATIVE',*PMFS)
FORBIDDEN = {9,26,56}
HEX64 = re.compile(r'[0-9a-f]{64}')
TRANSITIONS = {
    'G2a': {2:{2},3:{2,3},4:{3},5:{3,4},6:{4},7:{4},8:{4,5},9:{5,6,7},10:{7,8,9,10}},
    'G2b': {2:{2},3:{2,3},4:{3},5:{3},6:{3,4},7:{4},8:{4},9:{4},10:set(range(4,11))}
}
PRIOR = {
    'posthoc_stage2_trace_288': ('fbb2be4cd1530dac2985929015f2fd1f9088aebc119a53410fff8eac6a6b44b2',(2,23,44)),
    'posthoc_stage2_trace_g2_design_v1_2': ('38e7ca71d4b2ed4e85f14fa2e30251569441b7f293b2f41578e6493405d4842a',(13,31,57))
}
INPUTS = {}
FAILURES = []
RNG_ROWS = []
CONTEXT = {'phase':'A','step':'INITIAL_INPUTS'}


class Stop(Exception):
    pass


def ensure(ok, detail):
    if not ok:
        raise Stop(str(detail))


def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def track(p, expected=None, kind=None):
    p=Path(p).resolve()
    ensure(not any(part.casefold().startswith('heldout') for part in p.parts)
           and not any(re.fullmatch(r'r0?(9|26|56)(?:_t\d+)?',part,re.I) for part in p.parts),
           f'nonapproved input {p}')
    if p not in INPUTS:
        ensure(p.is_file(),f'missing input {p}')
        INPUTS[p]={'path':str(p),'bytes':p.stat().st_size,'sha256':sha(p),'kind':kind or 'binding'}
    if expected is not None:
        ensure(INPUTS[p]['sha256']==expected,f'hash mismatch {p} expected {expected} observed {INPUTS[p]["sha256"]}')
    return INPUTS[p]['sha256']


def putj(p,obj):
    with p.open('x',encoding='utf-8',newline='\n') as f:
        json.dump(obj,f,ensure_ascii=False,indent=2)
        f.write('\n')


def putcsv(p,fields,records):
    with p.open('x',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fields)
        w.writeheader()
        w.writerows(records)


def readj(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def rows(p):
    with p.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


def digest(b):
    return hashlib.sha256(b).hexdigest()


def pos(p):
    p=Path(p).resolve()
    return '/cygdrive/'+p.drive[0].lower()+'/'+p.as_posix()[3:]


def nt(s):
    return Path(s[10]+':/'+s[12:]).resolve() if s.startswith('/cygdrive/') else Path(s).resolve()


def one(seq,detail):
    seq=list(seq)
    ensure(len(seq)==1,detail)
    return seq[0]


def flag(argv,name):
    ensure(argv.count(name)==1,name+' cardinality')
    return argv[argv.index(name)+1]


def copy_verified(src,dst,expected=None):
    h=track(src,expected)
    with dst.open('xb') as f:
        f.write(src.read_bytes())
    ensure(sha(dst)==h,'copy mismatch '+str(dst))


def verify_packet():
    track(ZIP,'4c03a795ebf71a14b4f2c730b77e31991568464ff4cec83a83be5245797891ad')
    track(ADDENDUM,'88931bf28c67c8bfdb5812671bef15de6b8ee4d8c22e5753550dd60bc1db7258')
    track(CLAUDE,'7ab68cbf16a72422f86577b3db3e6b7374561b015ee5221f99f1467e38234fff')
    ensure(CLAUDE.stat().st_size==7586,'independent verdict byte length')
    track(DL/'QBHLT_G2_REVISED_PRE_FREEZE_REVIEW_2026-11-24.zip',
          '9bd4dde15144b40566c4447c249f2e08b5f8a717603a2d07fdcdb6492233e80e')
    with zipfile.ZipFile(ZIP) as z:
        names=z.namelist()
        ensure(len(names)==21 and len(set(names))==len(names) and z.testzip() is None,'package CRC/membership')
        ensure(all(Path(n).name==n and n not in ('.','..') and ':' not in n for n in names),'non-flat archive')
        files={n:z.read(n) for n in names}
    expected={}
    for line in files['SHA256SUMS.txt'].decode('utf-8-sig').splitlines():
        h,n=line.split(maxsplit=1)
        ensure(HEX64.fullmatch(h) and n not in expected,'package SHA manifest schema')
        expected[n]=h
    ensure(set(names)==set(expected)|{'SHA256SUMS.txt'},'hash manifest coverage')
    ensure(all(digest(files[n])==h for n,h in expected.items()),'member hash mismatch')
    ensure(expected['CODEX_G2_EXECUTION_PREFLIGHT_ONLY.md']=='e8e3e4fa68532de5d6e654a162962561a2afd4ee0ef41ca5087f966aba0f7b41','prompt binding')
    lock=json.loads(files['G2_CANDIDATE_DEFINITION_LOCK.json'])
    ensure('EXECUTION_FREEZE_PENDING' in lock['state'] and not lock['decision']['candidate_score_seen'],'lock status')
    ensure(tuple(sorted(lock['decision']['design_family']))==FAMILIES
           and set(lock['decision']['reserved_family'])==FORBIDDEN,'scope definitions')
    ensure(lock['rules_v1_0_sha256']==expected['G2_RULES_v1_0_IMMUTABLE.md']
           and lock['claude_independent_math_audit_sha256']==expected['G2_개정후보_사전동결_검산_판정문_2026-11-24.md']
           and lock['corrected_math_check_sha256']==expected['G2_PRE_FREEZE_MATH_CHECK.json']
           and lock['g0_canonical_pmf_sha256']==expected[PMFS['G0_LOADER']],'lock document binding')
    for name in ('G2a','G2b'):
        ensure(lock['candidates'][name]['pmf_sha256']==expected[PMFS[name]]
               and lock['candidates'][name]['cdf_sha256']==expected[name+'_CDF_WITH_ZERO.f64le'],
               name+' locked PMF/CDF')
    PACKET.mkdir()
    for n,b in files.items():
        with (PACKET/n).open('xb') as f:
            f.write(b)
    copy_verified(ADDENDUM,OUT/'CODEX_G2_PREFLIGHT_ADDENDUM_01.md')
    audit=OUT/'claude'
    audit.mkdir()
    copy_verified(CLAUDE,audit/'Stage2_Trace_설계용확대_독립검산_판정문_2026-11-24.md')
    putj(OUT/'LOCK_VERIFICATION.json',dict(passed=len(expected),archive_sha256=sha(ZIP),
         extracted_files={n:sha(PACKET/n) for n in sorted(files)},approved_scope='encoding-only A; metadata-only B',
         corrected_math_provenance=['generate_g2_revised_candidates.py produces the PMFs and CDFs',
           'rebuild_freeze_math_check.py reads the prior original JSON and rebuilds corrected binary64 sums',
           'neither producer was executed']))
    return lock,expected


def env_for(out, additions=None):
    base={k:v for k,v in os.environ.items() if not k.upper().startswith(('OMEGA_','GLOBAL_STAGE_','PREREQ_'))}
    base.update(PATH=str(C)+os.pathsep+base.get('PATH',''), LC_ALL='C.UTF-8',LANG='C.UTF-8',
                TEMP=str(out),TMP=str(out),TMPDIR=pos(out),WORKERS='1',OMP_NUM_THREADS='1',
                MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
    base.update(additions or {})
    return base


def call(argv, path, label, additions=None):
    with (path/(label+'.stdout')).open('xb') as so,(path/(label+'.stderr')).open('xb') as se:
        done=subprocess.run([str(x) for x in argv],cwd=path,env=env_for(path,additions),
                            stdout=so,stderr=se,timeout=600)
    return done.returncode


def verify_software(lock):
    rec=G/'GLOBAL_ENCODER_IMPLEMENTATION.json'
    track(rec)
    built=readj(rec)
    spec=built['encoders']['RB1_B']
    gsrc=Path(spec['source'])
    nsrc=PR/'candidate_encoder_B.c'
    track(gsrc,spec['source_sha256'])
    track(nsrc,spec['parent_sha256'])
    track(W/'RB1_B_native.c',spec['parent_sha256'])
    track(EXE,spec['exe_sha256'])
    ensure(Path(spec['exe'])==EXE,'RB1 global executable path')
    primp=PR/'IMPLEMENTATION_MANIFEST.json'
    track(primp)
    track(NATIVE,readj(primp)['binaries']['candidate_encoder_B.exe'])
    track(LOCAL_PMF,'a42489ebadb597cd15c06338372c1c3b1a407ef4262ddbbd0a456fb1284a3a14')
    track(W/'global_loader.h',sha(PACKET/'global_loader.h'))
    track(W/'global_loader.h',built['global_loader_sha256'])
    track(W/'RB1_B.diff',spec['diff_sha256'])
    track(W/'build_RB1_B.invocation.json')
    track(C/'gcc.exe',built['compiler_sha256'])
    track(C/'cygwin1.dll')
    track(G/'g1_tuning/build_degree_probe.py','10669a4c91b0c509546d265cd3f5aaa4064aae2512931eedb44c64525ccd83fe')
    dp_record=G/'g1_tuning/G1_DEGREE_REPLAY_PROBE.json'
    track(dp_record)
    dp=readj(dp_record)
    track(DP,dp['exe_sha256'])
    track(Path(dp['source']),dp['source_sha256'])
    track(W/'RSD_B_global.c',dp['included_original_source_sha256'])
    gg=G/'GG1_ARRAY_IDENTITY.json'
    track(gg)
    gg1=readj(gg)
    track(W/'NATIVE_G0_CANONICAL.pmf',lock['g0_canonical_pmf_sha256'])
    track(W/'NATIVE_G0_ARRAY.csv',gg1['source_array_csv_sha256'])
    track(W/'native_source_cdf.bin',gg1['frozen_executable_CDF_sha256'])
    for p in (W/'native_global_probe.c',W/'native_global_probe.exe',W/'native_global_probe.invocation.json',
              W/'global_loader_probe.c',W/'build_loader_probe.invocation.json',G/'phase_b_build.py',
              G/'build_global_encoders.py',G/'GLOBAL_DIAGNOSTIC_RECORD.json',G/'GLOBAL_IMPLEMENTATION_MANIFEST.json',
              G/'global_boundary.py',O/'v1_freeze/protocol_v1.json'):
        track(p)
    source_record=RB/'RB1_TUNING_RESULT_RECORD.json'
    track(source_record)
    track(RB/'boundary.py','f9ca180d203f19f8f0623684bb978fb3e8fb7d9ffa8225d131b352180691de37')
    track(LOADER_PROBE)
    sub=OUT/'loader_probe'
    sub.mkdir()
    ensure(call([C/'gcc.exe','--version'],sub,'compiler')==0,'compiler version unavailable')
    compiler=(sub/'compiler.stdout').read_text(encoding='utf8').splitlines()[0]
    ensure(compiler.endswith('14.4.0'),'compiler identity '+compiler)
    current=G/'g1_tuning/r2/main/encoding/RB1_G1_B/r13/ACA/logs/encoder.invocation.json'
    track(current)
    g1_call=readj(current)['invocation']
    ensure(nt(g1_call['argv'][0])==EXE and 'GLOBAL_STAGE_PMF' in g1_call['controlled_environment'],
           'same loader is not bound to G1')
    cdfs={}
    for mode,fn in PMFS.items():
        pmf=PACKET/fn
        track(pmf)
        ensure(call([LOADER_PROBE,pos(pmf)],sub,mode)==0,mode+' loader failure')
        values=[x.split() for x in (sub/(mode+'.stdout')).read_text(encoding='ascii').splitlines()]
        ensure(len(values)==865 and [int(x[0]) for x in values]==list(range(865)),mode+' CDF count')
        blob=b''.join(struct.pack('<Q',int(x[2],16)) for x in values)
        expected=(W/'native_source_cdf.bin') if mode=='G0_LOADER' else PACKET/(mode+'_CDF_WITH_ZERO.f64le')
        track(expected)
        ensure(blob==expected.read_bytes(),mode+' loader CDF byte mismatch')
        (sub/(mode+'.cdf.f64le')).write_bytes(blob)
        cdfs[mode]=digest(blob)
    cdfs['G0_NATIVE']=gg1['frozen_executable_CDF_sha256']
    setup=dict(compiler={'version':compiler,'path':str(C/'gcc.exe'),'sha256':sha(C/'gcc.exe')},
        loader_header_sha256=sha(W/'global_loader.h'),loader_probe_sha256=sha(LOADER_PROBE),cdf_sha256=cdfs,
        existing_native={'source':str(nsrc),'source_sha256':sha(nsrc),'exe':str(NATIVE),'sha256':sha(NATIVE),
                         'build_manifest_sha256':sha(primp),'reference_policy':'BASELINE_GLOBAL_FIXED'},
        existing_loader={**spec,'build_record':str(W/'build_RB1_B.invocation.json'),
                        'build_record_sha256':sha(W/'build_RB1_B.invocation.json')},
        g0_provenance={'source':'RB1 native global sampler and Phase B binary64 native-source probe',
           'generator_path':str(G/'phase_b_build.py'),'generator_sha256':sha(G/'phase_b_build.py'),
           'probe_invocation_sha256':sha(W/'native_global_probe.invocation.json'),
           'native_pmfcdf_construction_record_sha256':sha(G/'GLOBAL_DIAGNOSTIC_RECORD.json'),
           'serialization':'binary64 PMF bits in hexadecimal, loader table normalized only from CRLF to LF; no numerical rounding/renormalization',
           'gg1_identity_sha256':sha(gg),'canonical_pmf_sha256':sha(W/'NATIVE_G0_CANONICAL.pmf')},
        scope='RB1/B only',other_scientific_executables_called=False,os=platform.platform(),
        constraints={'global_gc_interval':[.45,.55],'global_max_run':4,'global_max_attempts_per_row':200000,
           'global_max_pattern_retries':4096,'local_graphs_per_seed':1000,'local_enc_seed_attempts':5,
           'source_authority':str(gsrc),'local_PMF_sha256':sha(LOCAL_PMF)},
        future_use='Use preflight H and oligo bytes by manifest. This is no performance approval.')
    putj(OUT/'WINDOWS_ENVIRONMENT_BINDING.json',setup)
    return cdfs


def expected_keys():
    plan=O/'v1_baseline/MAIN_BATCH_PLAN.json'
    track(plan)
    frozen=readj(plan)
    g2split=G/'QBHLT_G2_SPLIT_REVIEWED_CODEX_PACKET_2026-11-24/DESIGN_ALL_576.csv'
    track(g2split,'25780ad7843eea0df56167072e4d906f9a51d4cf0eebabe4987ac030eb94eda1')
    local_assignment=O/'v1_baseline/TUNING_PREFIX_ASSIGNMENTS.csv'
    track(local_assignment)
    assignment={(int(x['r']),x['prefix']):x for x in rows(local_assignment) if int(x['r']) in FAMILIES}
    prefixes=frozen['prefixes']
    expected={(r,p,p+s,1) for r in FAMILIES for p in prefixes for s in 'ATC'}
    selected={(int(x['r']),x['prefix'],x['barcode'],int(x['trial'])):x for x in rows(g2split)}
    ensure(len(selected)==len(expected)==576 and set(selected)==expected,'design manifest scope')
    ensure(len(prefixes)==32 and set(FAMILIES).isdisjoint(FORBIDDEN)
           and (frozen['concurrent_processes'],frozen['threads_per_worker'])==(4,1),'scheduler/design scope')
    return frozen,selected,assignment


def metadata_only_baseline(selected):
    proof=[]
    trace_keys=set()
    perfrefs=[]
    bind=G/'g1_tuning/INPUT_BINDING.json'
    track(bind)
    gb=readj(bind)
    # Registered code, no imports or decoder calls and no posthoc score calculation.
    files=(G/'posthoc_stage2_trace_288/stage2_analysis.py',G/'posthoc_stage2_trace_288/stage2_inputs.py',
           G/'posthoc_stage2_trace_288/build/qblt_fallback_stage2_trace.exe',
           G/'posthoc_stage2_trace_g2_design_v1_2/stage2_analysis.py',
           G/'posthoc_stage2_trace_g2_design_v1_2/recovery_v1_2b/stage2_analysis_repaired.py',
           G/'g1_tuning/r2/binding_adapter.py',G/'g1_tuning/r2/native_adapter.py',
           PROJECT/'outputs/result_note02_reproduction/decoder/source/qblt_fallback_global_gaussian_exact.exe',
           PROJECT/'outputs/result_note02_reproduction/decoder/source/qblt_fallback_global_gaussian_exact.cpp',
           PROJECT/'outputs/result_note02_reproduction/decoder/source/decoding_file.py',
           PROJECT/'outputs/result_note02_reproduction/decoder/source/qblt_exact_cluster_consensus_crc.exe')
    for f in files:
        perfrefs.append({'path':str(f),'sha256':track(f,kind='reference_code_metadata')})
    for root,(review_hash,families) in PRIOR.items():
        d=G/root
        completion=d/'COMPLETE.json'
        track(completion)
        comp=readj(completion)
        ensure(comp['status']=='READY_FOR_INDEPENDENT_REVIEW','baseline evidence status '+root)
        ensure(comp['hashes']['REVIEW_PACKAGE.zip']==review_hash,'historical package binding')
        track(d/'REVIEW_PACKAGE.zip',review_hash,kind='baseline_reference_hash_only')
        relative='REPLAY_CHECK.csv'
        track(d/relative,kind='baseline_reference_hash_only')
        replay={x['cell']:x for x in rows(d/relative)}
        for r in families:
            cell=f'RB1_G0_B/r{r:02d}_t01'
            receipt=replay[cell]
            ensure(receipt['status']=='PASS' and int(receipt['tau_matched'])==96,'trace key validation '+cell)
            p=d/'STAGE2_TRACE'/(cell+'.csv')
            proof.append({'r':r,'trace_path':str(p),'trace_sha256':track(p,receipt['trace_sha256'],'baseline_reference_hash_only'),
                          'review_package_sha256':review_hash})
        unit=d/'UNIT_RESULTS.csv'
        track(unit,comp['hashes']['UNIT_RESULTS.csv'],'baseline_reference_hash_only')
        # Extract only key fields of design data. This file is a prior design-only output.
        extracted={(int(x['r']),x['prefix'],x['barcode'],int(x['t']))
                   for x in rows(unit) if x['arm']=='RB1_G0_B'}
        ensure(len(extracted)==288 and not trace_keys&extracted and {k[0] for k in extracted}==set(families),
               'baseline trace table coverage '+root)
        trace_keys |= extracted
    ensure(trace_keys==set(selected),'576 baseline unit keys')
    putcsv(OUT/'DESIGN_UNIT_KEYS.csv',['arm','r','prefix','barcode','trial','sampling_seed'],
            [{'arm':'RB1_G0_B','r':r,'prefix':p,'barcode':b,'trial':t,
              'sampling_seed':selected[r,p,b,t]['sampling_seed_uint32']} for r,p,b,t in sorted(selected)])
    putj(OUT/'BASELINE_AND_FUTURE_EXECUTION_BINDING.json',
         dict(status='PASS',existing_RB1_G0_B_baseline_unit_keys=576,trace_evidence=proof,
              historical_command_and_code_references=perfrefs,settings=gb['fixed'],anchor_binding_sha256=sha(bind),
              contract={'index': 'H row number equals 1-based FASTA-free oligo line/slot; 1–1296 local; 1297–1500 global',
               'abundance':'reuse frozen G1/TUNING per-index abundance under matching RB1 G0',
               'stage_rng':'local and global dedicated encoding seeds; read sampler and channel RNG streams remain outside encoder',
               'logging':'before first performance call bind exact candidate, PMF and CDF; preserve failed keys',
               'scientific_failure':'retain in evaluation population under frozen rules; no substitute key',
               'performance_gate':'future performance driver/actual replay command must be approved separately; no scoring in this preflight'}))


def cells_plan(plan,selected,assignment):
    cells=[]
    for r in FAMILIES:
        for p in plan['prefixes']:
            base=RB/'units/encode/RB1'/f'r{r:02d}'/p
            receipt_path=base/'COMPLETE.json'
            track(receipt_path)
            receipt=readj(receipt_path)
            ensure((receipt['role'],receipt['r'],receipt['prefix'],receipt['status'])==('RB1',r,p,'COMPLETE'),
                   f'bad baseline receipt {r}/{p}')
            ref_h=one(base.glob('H_*.txt'),f'baseline H inventory {r}/{p}')
            ref_oligo=base/f'encoded_oligos_{p}.txt'
            inv=base/'encoder.json'
            reference_log=base/'encoder.stderr'
            for f in (ref_h,ref_oligo,inv,reference_log):
                track(f,receipt['hashes'][f.name],'baseline_encoding')
            registered=readj(inv)
            argv=registered['argv']
            cfg=registered['config']
            tied=assignment[r,p]
            ensure(registered['exe_sha256']==INPUTS[NATIVE]['sha256'] and nt(argv[0])==NATIVE
                and registered['exit_code']==0 and cfg==registered['effective_config'],f'native binding {r}/{p}')
            ensure(cfg['area']=='TUNING' and cfg['execution_id']=='RB1' and cfg['arm']=='B'
                   and cfg['selector']=='FIRST_BP_SUCCESS' and cfg['global_policy']=='BASELINE_GLOBAL_FIXED'
                   and cfg['r']==r and cfg['prefix']==p and cfg['t']==1 and cfg['pmf_sha']==sha(LOCAL_PMF)
                   and nt(cfg['pmf_path'])==LOCAL_PMF and cfg['sampling_seed']==int(selected[r,p,p+'A',1]['sampling_seed_uint32'])
                   and (flag(argv,'--seed'),flag(argv,'--gseed'))==(tied['local_seed'],tied['gseed'])
                   and cfg['local_seed']==int(tied['local_seed']) and cfg['global_seed']==int(tied['gseed']),
                   f'design key/seed mismatch {r}/{p}')
            for f,arg in (('-K','288'),('-N','432'),('--N-global','204'),('--local-c','0.025'),('--local-delta','0.1'),
                          ('--global-c','0.01'),('--global-delta','.001'),('--global-low-mode','random'),
                          ('--global-high-mode','random'),('--graphs-per-enc-seed','1000'),
                          ('--max-enc-seed-attempts','5'),('--global-barcode',p+'G')):
                value=flag(argv,f)
                ensure((float(value)==float(arg) if f in ('--global-delta',) else value==arg),
                       f'original option mismatch {r}/{p} {f} {value}')
            for i,suffix in enumerate('ATC',1):
                path=nt(flag(argv,'--input'+str(i)))
                name=f'source_{p}{suffix}.txt'
                ensure(flag(argv,'--barcode'+str(i))==p+suffix and path.name==name,
                       'source/barcode mismatch '+str(path))
                track(path,receipt['hashes'][name],'frozen_source')
                track(base/name,receipt['hashes'][name],'archived_source')
            cells.append(dict(r=r,prefix=p,argv=argv,config=cfg,gseed=int(tied['gseed']),
                              ref_h=str(ref_h),ref_oligo=str(ref_oligo),reference_log=str(reference_log),
                              receipt_path=str(receipt_path),record_path=str(inv)))
    ensure(len(cells)==192 and len({(x['r'],x['prefix']) for x in cells})==192,'encoding keys')
    putj(OUT/'ENCODING_INVOCATION_PLAN.json',dict(cells=cells,modes=list(MODES),native_replay=True,
         same_CLI_except_executable=True,workers=4,per_process_threads=1))
    return cells


def read_h(path):
    graph=[set() for _ in range(1501)]
    tags=set()
    raw=path.read_bytes()
    local=[]
    for line in raw.splitlines(keepends=True):
        r,c=map(int,line.split())
        ensure(1<=r<=1500 and 1<=c<=2364,'H index out of range '+str(path))
        if r<=1296:
            local.append(line)
        if c<=864:
            ensure(c not in graph[r],'duplicate H input edge '+str(path))
            graph[r].add(c)
        else:
            ensure(c==864+r and r not in tags,'invalid H identity column '+str(path))
            tags.add(r)
    ensure(len(tags)==1500 and all(graph[1:]),'H slot/equation coverage '+str(path))
    return raw,b''.join(local),graph


def oligos(path,prefix):
    raw=path.read_bytes()
    seq=raw.splitlines(keepends=True)
    ensure(len(seq)==1500,'oligo slot count '+str(path))
    for i,line in enumerate(seq):
        expected=(prefix+('ATCG'[i//432] if i<1296 else 'G')).encode()
        ensure(line.startswith(expected) and len(line.strip())==208,'oligo slot/barcode '+str(path)+' row '+str(i+1))
    return raw,b''.join(seq[:1296])


def retry_signature(stderr):
    return [s for s in stderr.splitlines() if s.startswith(('[local]','[global]','[seed-retry]','[seeds]'))]


def encode(cell,mode,cdfs,repeat=False):
    path=OUT/('repeat' if repeat else 'encode')/mode/f'r{cell["r"]:02d}'/cell['prefix']
    path.mkdir(parents=True)
    program=NATIVE if mode=='G0_NATIVE' else EXE
    args=[str(program),*cell['argv'][1:]]
    base=cell['config']
    cfg={k:str(v) for k,v in base.items() if k.isupper()}
    cfg.update({'OMEGA_'+k:str(v) for k,v in base.items()})
    cfg.update(BIAS_SEED=str(base['bias_seed']),SAMPLING_SEED=str(base['sampling_seed']),
               PREREQ_LOCAL_PMF=pos(LOCAL_PMF),PREREQ_DIAGNOSTIC=pos(path/'diagnostic.csv'),
               GLOBAL_POLICY='BASELINE_GLOBAL_FIXED' if mode=='G0_NATIVE' else
                             'G0_CUSTOM_PMF' if mode=='G0_LOADER' else mode)
    pmf=PACKET/PMFS[mode] if mode in PMFS else None
    if pmf:
        cfg['GLOBAL_STAGE_PMF']=pos(pmf)
    capsule={'candidate':mode,'r':cell['r'],'prefix':cell['prefix'],'repeat':repeat,
             'original_argv':cell['argv'],'argv':args,'cwd':str(path),'executable_sha256':sha(program),
             'global_policy':cfg['GLOBAL_POLICY'],'local_policy':'FIRST_BP_SUCCESS',
             'pmf_path':str(pmf) if pmf else None,'pmf_sha256':sha(pmf) if pmf else None,
             'cdf_sha256':cdfs[mode],'cdf_basis':'verified same Windows loader header via native C probe' if pmf else 'Phase B native sampler bits',
             'local_pmf_path':str(LOCAL_PMF),'local_pmf_sha256':sha(LOCAL_PMF),
             'global_seed':cell['gseed'],'local_seed':base['local_seed'],'controlled_env':cfg}
    putj(path/'INVOCATION.json',capsule)
    rc=call(args,path,'encoder',cfg)
    stderr=(path/'encoder.stderr').read_text(encoding='utf-8',errors='replace')
    status={'returncode':rc,'retry_signature':retry_signature(stderr),'log_sha256':sha(path/'encoder.stderr')}
    putj(path/'EXIT.json',status)
    if rc:
        fatal=[line for line in stderr.splitlines() if '[FATAL]' in line or 'global loader' in line]
        failure=dict(r=cell['r'],prefix=cell['prefix'],candidate=mode,repeat=repeat,returncode=rc,
                     stderr=str(path/'encoder.stderr'),reason=' | '.join(fatal) or 'see stderr',
                     g0_reference_was_success=True)
        FAILURES.append(failure)
        raise Stop(f'encoder {rc}: {mode} r{cell["r"]:02d}/{cell["prefix"]} '+failure['reason'])
    h=one((p for p in path.glob('H_*.txt') if p.name!='H_pending.txt'),'native H output inventory '+str(path))
    seq=path/'encoded_oligos.txt'
    ensure(seq.is_file() and stderr.count('[local][SELECTED]')==3 and '[sanity] row_global=1500' in stderr,
           'native completion evidence '+str(path))
    return path,h,seq,status


def run_one(cell,cdfs):
    r,p=cell['r'],cell['prefix']
    orig_h,ref_local,ref_graph=read_h(Path(cell['ref_h']))
    orig_o,oligo_local=oligos(Path(cell['ref_oligo']),p)
    ref_sig=retry_signature(Path(cell['reference_log']).read_text(encoding='utf-8',errors='replace'))
    orig_deg=[len(x) for x in ref_graph[1297:]]
    records=[]
    changes=[]
    for mode in MODES:
        folder,h,seq,status=encode(cell,mode,cdfs)
        hh,loc,graph=read_h(h)
        oo,oloc=oligos(seq,p)
        ensure(loc==ref_local and oloc==oligo_local,f'Local byte mismatch {mode} r{r:02d}/{p}')
        if mode.startswith('G0'):
            ensure(hh==orig_h and oo==orig_o and status['retry_signature']==ref_sig,
                   f'G0 compared with historical RB1/G0/B mismatch {mode} r{r:02d}/{p}')
        if mode in PMFS:
            pmf=PACKET/PMFS[mode]
            ensure(call([DP,pos(pmf),str(cell['gseed'])],folder,'degree_probe')==0,mode+' degree probe failed')
            drawn=[int(x) for x in (folder/'degree_probe.stdout').read_text(encoding='ascii').splitlines()]
            ensure(len(drawn)==204,'degree probe row count')
            for i,(current,observed) in enumerate(zip(drawn,graph[1297:],strict=True)):
                old=ref_graph[1297+i]
                old_degree=len(old)
                observed_degree=len(observed)
                reason=[]
                if current!=observed_degree: reason.append('CDF_DEGREE_DRAW_MISMATCH')
                if mode in TRANSITIONS and (observed_degree not in TRANSITIONS[mode].get(old_degree,{old_degree})
                    or observed_degree==1 or 72<=observed_degree<=85): reason.append('DISALLOWED_DEGREE_TRANSITION')
                if mode in TRANSITIONS and old_degree==observed_degree and old!=observed:
                    reason.append('SAME_DEGREE_NEIGHBORS_DIFFER')
                if reason:
                    issue=dict(candidate=mode,r=r,prefix=p,row=1297+i,g0_degree=old_degree,g2_degree=observed_degree,
                               replayed_degree=current,g0_neighbors=sorted(old),g2_neighbors=sorted(observed),
                               reason=reason,original_h=cell['ref_h'],observed_h=str(h))
                    RNG_ROWS.append(issue)
                    raise Stop(str(issue))
            if mode in TRANSITIONS:
                other,rh,ro,rstatus=encode(cell,mode,cdfs,repeat=True)
                ensure(sha(rh)==sha(h) and sha(ro)==sha(seq) and rstatus['retry_signature']==status['retry_signature'],
                       f'isolated deterministic repeat mismatch {mode} r{r:02d}/{p}')
                changes.append(dict(candidate=mode,r=r,prefix=p,global_rows=204,
                     unchanged_degree=sum(len(a)==len(b) for a,b in zip(ref_graph[1297:],graph[1297:],strict=True)),
                     changed_degree=sum(len(a)!=len(b) for a,b in zip(ref_graph[1297:],graph[1297:],strict=True)),
                     repeated_retry_signature='PASS',cdf_rng_degree_rows='204/204'))
        for kind,f in (('H',h),('oligo',seq)):
            records.append(dict(candidate=mode,r=r,prefix=p,kind=kind,path=f.relative_to(OUT).as_posix(),
                                bytes=f.stat().st_size,sha256=sha(f)))
    return records,changes


def pack_review(status):
    allowed=['PREFLIGHT_A_STATUS.json','G2_EXECUTION_FREEZE_RECORD.json','G0_NATIVE_LOADER_EQUIVALENCE.json',
        'G2_ENCODING_ONLY_APPLICATION_CHECK.json','RNG_PAIRING_PREFLIGHT.json','G2_ENCODING_FILE_MANIFEST.csv',
        'ENCODING_FAILURES.csv','ENCODING_INVOCATION_PLAN.json','DESIGN_UNIT_KEYS.csv',
        'BASELINE_AND_FUTURE_EXECUTION_BINDING.json','LOCK_VERIFICATION.json','WINDOWS_ENVIRONMENT_BINDING.json',
        'INPUT_INVENTORY_A.csv','CODEX_G2_PREFLIGHT_ADDENDUM_01.md','preflight_a.py','REVIEW_SCOPE.json','OPS_RECOVERY.json','PREFLIGHT_PATH_FIX.diff']
    outfiles=[OUT/x for x in allowed if (OUT/x).is_file()]
    outfiles.extend((OUT/'claude').glob('*.md') if (OUT/'claude').exists() else [])
    outfiles.extend(sorted(PACKET.glob('*')) if PACKET.exists() else [])
    # Only requested native encoding inputs/outputs and call records are exported.
    for base in ('encode','repeat','loader_probe'):
        root=OUT/base
        if not root.exists(): continue
        for p in root.rglob('*'):
            if p.is_file() and (p.name.startswith('H_') or p.name.startswith('encoded_oligos')
                  or p.name in ('INVOCATION.json','EXIT.json','encoder.stderr','encoder.stdout',
                                'degree_probe.stdout','degree_probe.stderr','compiler.stdout')
                  or base=='loader_probe'):
                outfiles.append(p)
    names=[p.relative_to(OUT).as_posix() for p in outfiles]
    ensure(len(set(names))==len(names),'review paths collision')
    deny=re.compile(r'(?:^|/)(?:heldout_main|r09|r26|r56|fallback|clustered|measurement|samples)(?:/|$)|(?:tau|ceiling|read_results|peeling_results)\.csv$',re.I)
    ensure(not any(deny.search(x) for x in names),'forbidden review member')
    scope=dict(encoding_evidence_only=True,heldout_accessed=False,reserved_families_accessed=False,
               read_crc_peeling_outputs_included=False,g2_performance_evaluated=False,
               membership_allowlist_checked=True,status=status)
    putj(OUT/'REVIEW_SCOPE.json',scope)
    if 'REVIEW_SCOPE.json' not in names:
        outfiles.append(OUT/'REVIEW_SCOPE.json')
    record=[dict(member=p.relative_to(OUT).as_posix(),bytes=p.stat().st_size,sha256=sha(p)) for p in outfiles]
    m=OUT/'REVIEW_PACKAGE_FILE_MANIFEST.csv'
    putcsv(m,['member','bytes','sha256'],record)
    package=OUT/('REVIEW_PACKAGE.zip' if status=='PASS' else 'REVIEW_PACKAGE_A_STOP.zip')
    with zipfile.ZipFile(package,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=3) as z:
        for p in outfiles+[m]:
            z.write(p,p.relative_to(OUT).as_posix())
    with zipfile.ZipFile(package) as z:
        ensure(len(z.infolist())==len(record)+1,'ZIP member count')
        for row in record:
            with z.open(row['member']) as f:
                ensure(hashlib.file_digest(f,'sha256').hexdigest()==row['sha256'],'ZIP '+row['member'])
        ensure(z.read(m.name)==m.read_bytes(),'ZIP manifest')
    result=dict(status=status,path=str(package),files=len(record)+1,bytes=package.stat().st_size,sha256=sha(package))
    putj(OUT/'REVIEW_PACKAGE_RECEIPT.json',result)
    print(json.dumps(result,ensure_ascii=False),flush=True)


def main():
    lock,_=verify_packet()
    CONTEXT['step']='WINDOWS_RUNTIME_AND_CDF'
    cdfs=verify_software(lock)
    CONTEXT['step']='DESIGN_KEY_BINDINGS'
    plan,selected,assignment=expected_keys()
    metadata_only_baseline(selected)
    cells=cells_plan(plan,selected,assignment)
    CONTEXT['step']='WINDOWS_RB1_ENCODING'
    print('A input, loader CDF and 192 design keys verified; starting RB1/B encoders only',flush=True)
    manifest,changes=[],[]
    # First key completes by itself before launching groups of four independent keys.
    for index,(records,replay) in enumerate([run_one(cells[0],cdfs)],1):
        manifest.extend(records)
        changes.extend(replay)
    for start in range(1,len(cells),4):
        with ThreadPoolExecutor(max_workers=4) as ex:
            futures=[ex.submit(run_one,cell,cdfs) for cell in cells[start:start+4]]
            for f in futures:
                records,replay=f.result()
                manifest.extend(records)
                changes.extend(replay)
        if (start+3)//4 % 8 == 0 or start+4>=len(cells):
            print('A completed quad-blocks',min(start+4,len(cells)),'/192',flush=True)
    ensure(len(manifest)==192*4*2 and len(changes)==384,'attempt coverage')
    putj(OUT/'G0_NATIVE_LOADER_EQUIVALENCE.json',dict(status='PASS',native_vs_original=192,
         loader_vs_original=192,full_H_and_oligo_byte_identity=True,slot_map_pass=True))
    putj(OUT/'G2_ENCODING_ONLY_APPLICATION_CHECK.json',dict(status='PASS',G2a=192,G2b=192,
         local_H_oligo_identity_checks=384,deterministic_repeats=384,successful_pair_input_keys=192,
         newly_failed_pairs=0,candidate_CDFs={k:cdfs[k] for k in ('G2a','G2b')}))
    putj(OUT/'RNG_PAIRING_PREFLIGHT.json',dict(status='PASS',global_rows_per_mode=39168,issues=[],
         expected_changed_means_are_reporting_only=True,per_pair=changes,
         degree_probe='original G1 C executable; actual input gseed and CDF bound to each invocation',
         retry_signature_replayed=True))
    putcsv(OUT/'G2_ENCODING_FILE_MANIFEST.csv',['candidate','r','prefix','kind','path','bytes','sha256'],manifest)
    CONTEXT['step']='ORIGINAL_FINAL_HASH_CHECK'
    changed=[str(p) for p,row in INPUTS.items() if sha(p)!=row['sha256']]
    ensure(not changed,'input changed '+str(changed))
    putj(OUT/'G2_EXECUTION_FREEZE_RECORD.json',dict(status='PREFLIGHT_A_PASS_B_SEPARATE',
         encoded_manifest_sha256=sha(OUT/'G2_ENCODING_FILE_MANIFEST.csv'),scope='RB1/B design encoding only',
         use_existing_G2_encoded_bytes=True,copied_outputs_must_match_manifest=True,
         score_execution_authorized=False,reserved_score_access=False,heldout_access=False,
         actual_performance_execution_driver_requires_separate_authorization=True))
    return dict(status='PASS',quad_blocks=192,full_g0_native=192,full_g0_loader=192,G2a=192,G2b=192,
                local_identity_checks=384,global_rows_checked_per_candidate=39168,inputs_unchanged=len(INPUTS),
                heldout_accessed=False,reserved_families_accessed=False,g2_performance_evaluated=False)


def run():
    try:
        status=main()
    except Exception as exc:
        status=dict(status='STOP_PREEXECUTION_FREEZE_INCOMPLETE',**CONTEXT,detail=str(exc),
                    category=type(exc).__name__,heldout_accessed=False,reserved_families_accessed=False,
                    g2_performance_evaluated=False)
        if not (OUT/'RNG_PAIRING_PREFLIGHT.json').exists():
            putj(OUT/'RNG_PAIRING_PREFLIGHT.json',dict(status='STOP' if RNG_ROWS else 'INCOMPLETE',issues=RNG_ROWS))
    putcsv(OUT/'ENCODING_FAILURES.csv',['r','prefix','candidate','repeat','returncode','stderr','reason',
           'g0_reference_was_success'],FAILURES)
    putcsv(OUT/'INPUT_INVENTORY_A.csv',['path','bytes','sha256','kind'],[x for _,x in sorted(INPUTS.items())])
    putj(OUT/'PREFLIGHT_A_STATUS.json',status)
    print(json.dumps(status,ensure_ascii=False),flush=True)
    pack_review(status['status'])
    if status['status']!='PASS':
        sys.exit(1)


if __name__=='__main__':
    run()
