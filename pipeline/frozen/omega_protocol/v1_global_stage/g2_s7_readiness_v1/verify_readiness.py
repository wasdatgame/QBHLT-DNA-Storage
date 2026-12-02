from pathlib import Path
from collections import Counter
from datetime import datetime, timezone, timedelta
from zipfile import ZipFile,ZIP_DEFLATED
import hashlib, json, csv, sys, importlib.util, math, traceback
from fractions import Fraction

OUT=Path(__file__).resolve().parent
G=OUT.parent
P=G/'g2_tuning_section7_prep_v1'
A=G/'g2_definition_lock_windows_preflight_2026_11_24_attempt02'
RB=G.parent/'v1_rb1_tuning'
G1=G/'g1_tuning/r2'
DL=Path('$USER_PROFILE/Downloads')
EXPECT='dc3e5a7206ccc77553e08a2b76350418362084b47bef4f0025eb01732d483dce'

def require(ok,text):
    if not ok: raise ValueError(text)
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def bind(p,d=None):
    h=sha(p)
    require(d is None or h==d,'hash '+str(p))
    return dict(path=str(p),sha256=h,bytes=Path(p).stat().st_size)
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def now():return datetime.now(timezone(timedelta(hours=9))).isoformat(timespec='seconds')
def put(p,b):
    with p.open('xb') as f:f.write(b)
def write(p,d):put(p,(json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode())
def rows(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def table(p,data):
    with p.open('x',encoding='utf8',newline='') as f:
        wr=csv.DictWriter(f,list(data[0]),lineterminator='\n');wr.writeheader();wr.writerows(data)
def rawhash(b):return hashlib.sha256(b).hexdigest()

def opening():
    evidence=OUT/'bindings';evidence.mkdir()
    packet=DL/'G2_SECTION7_PRELAUNCH_RECOVERY_2026-11-25.zip'
    packet_id=bind(packet,'74c10a0b02c6a8a098512953aa925ff5147496eeaf0af969e6c51d56f6c45986')
    with ZipFile(packet) as z:
        m={n:h for h,n in (x.split() for x in z.read('SHA256SUMS.txt').decode().splitlines())}
        require(set(z.namelist())==set(m)|{'SHA256SUMS.txt'},'archive manifest')
        for n,expected in m.items():
            body=z.read(n)
            require(rawhash(body)==expected,'packet member '+n)
            if n!='README.md':bind(DL/n,expected)
            put(evidence/n,body)
    d=G/'g2_design_score_2026_11_24_v2'
    freeze=P/'G2_SECTION7_PREPARATION_FREEZE.json'
    bind(freeze,'07988c4c0408d202d86d419c2dc62e614a213b5ddb91d045e458107ba52f3a62')
    mapping=read(freeze)['records_sha256']
    files=('section7_analysis.py','plan_section7.py','TUNING_QUAD_BLOCK_PLAN_2048.csv','TUNING_MEASUREMENT_JOBS_1664.csv',
           'TRIAL1_REUSE_BINDINGS_18.csv','STAGE_CONTRACT_REFERENCE.json','ANALYSIS_ARITHMETIC_CHECK.json','OPEN_ITEMS.json','RESERVED_PRECHECK_STOP_RECORD.json')
    captured=OUT/'nine_originals';captured.mkdir()
    listing=[]
    for n in files:
        p=P/n if n!=files[-1] else P/'evidence'/n
        expected=mapping.get(n) or '76b4e1dde950ffa6d858838ba5c28ca24f6f9fd33a4c7c2fdc4c9be77356aa61'
        if not p.is_file():
            listing.append(dict(filename=n,original_path=str(p),bytes='',sha256='',status='MISSING',reason='Original path absent; no reconstructed copy'))
            continue
        info=bind(p,expected)
        path=captured/n
        put(path,p.read_bytes())
        bind(path,expected)
        listing.append(dict(filename=n,original_path=info['path'],bytes=info['bytes'],sha256=info['sha256'],
                            status='COPIED_BYTE_IDENTICAL',reason=''))
    table(OUT/'NINE_ORIGINALS_MANIFEST.csv',listing)
    zpath=OUT/'SECTION7_NINE_ORIGINALS_REVIEW.zip'
    with ZipFile(zpath,'x',compression=ZIP_DEFLATED,compresslevel=6) as z:
        for row in listing:
            if row['status']=='COPIED_BYTE_IDENTICAL':z.write(captured/row['filename'],row['filename'])
        z.write(OUT/'NINE_ORIGINALS_MANIFEST.csv','NINE_ORIGINALS_MANIFEST.csv')
    with ZipFile(zpath) as z:
        for row in listing:
            if row['status']=='COPIED_BYTE_IDENTICAL':require(rawhash(z.read(row['filename']))==row['sha256'],'review member')
    require(zpath.stat().st_size<=25_000_000,'compact original review')
    reserved=G/'g2_reserved_read_v1'
    original_stop=bind(G/'g2_reserved_read_precheck_01/STOP_RECORD.json',listing[-1]['sha256'])
    review=bind(P/'G2_RESERVED_INDEPENDENT_REVIEW_BINDING.json','73539f108a8379529ee3802fdd18643e939e957b07301f0e16bb83a798584b60')
    prior=bind(reserved/'RESULT_RECORD.json','ab813aca626430fda87a218510234274b220e5e4e4e86d1dd8f50702dae2752f')
    gate=bind(reserved/'G2_RESERVED_SCORE_GATE.json','a7af379ad0455918ad7ace2a53c4319ab182c4adc00d02b8b4afa53aa096e9c1')
    rule=bind(d/'input_packet/G2_RULES_v1_0_IMMUTABLE.md','2c4ce220f6b8a8ab13ec567ff297707b92e52f162248571fa3e8b1c3ade4ff4f')
    analyst=bind(P/'section7_analysis.py',EXPECT)
    opening_date=read(d/'G2_SCORE_GATE.json')['selected_candidate']
    require(opening_date=='G2a','candidate unchanged')
    claude=bind(DL/'G2_전체TUNING_사전동결_검토의견_2026-11-24.md','90d68f90ba5915bde8d1461781fe793460ce458bf93fee3f5afc79f1eec1325d')
    write(OUT/'SECTION7_ANALYSIS_CHRONOLOGY_DEVIATION.json',dict(
       status='TEAM_DECISION_PENDING',recorded_at_kst=now(),section7_launch_authority=False,
       fact='The full §7 analysis implementation was created after the first G2 design and reserved results had been read.',
       original_rule=rule,original_analysis=analyst,prior_preparation_freeze=bind(freeze),prior_external_review=claude,
       basis=[bind(d/'PROGRESS.jsonl'),prior,review,gate,original_stop],
       rule_rewritten_or_backdated=False,pre_first_score_requirement_met=False,
       effect='Preparatory checks neither decide option (a)/(b) nor satisfy the original chronology retroactively.',
       packet=packet_id,nine_originals_review=bind(zpath)))
    print('R0/R1 complete; preserve TEAM_DECISION_PENDING',sha(zpath),flush=True)

def execute_regression():
    g0tau=RB/'RB1_TAU.csv'
    g1tau=G1/'t4r2/d/analysis/RB1_G1_B/TAU.csv'
    g1ceil=G1/'main/analysis/RB1_G1_B/CEILING.csv'
    rb_result=RB/'RB1_TUNING_RESULT_RECORD.json'
    g_result=G1/'t4r2/G1_TUNING_RESULT_RECORD.json'
    gintegrity=G1/'main/G1_ENCODING_INTEGRITY.json'
    t3=G1/'main/T3_ALL_CHECKS.json'
    bootstrap=P/'TUNING_BOOTSTRAP_INDICES.jsonl'
    source=P/'section7_analysis.py'
    cfg=[
        bind(rb_result,(RB/'RB1_TUNING_RESULT_RECORD.sha256').read_text(encoding='utf-8-sig').split()[0]),
        bind(g0tau,'e428a24f77771b770b0263e5dfb4a93a4ecb84fe82b9a7784ab05dd5b6537772'),
        bind(g_result),bind(g1tau,'326ac41d74126d4f0b0b6fb6124517589de4f2d143c49fcd1d3f8e702b7405c1'),
        bind(g1ceil,'2455e4b427227b57ad3d8a00247a7e08463df82cb1ebaac17c04afe8f5d8b409'),
        bind(t3,read(g_result)['T3_sha256']),bind(gintegrity,read(t3)['encoding_integrity_sha256']),
        bind(bootstrap,'976d94387a6a8add05ca98398f398ad60745193a20a7f07973fc9fba1c170c75'),bind(source,EXPECT),
        bind(Path(sys.executable)),bind(Path(__file__))]
    require(read(rb_result)['artifact_hashes'][g0tau.name]==cfg[1]['sha256'] and
            read(g_result)['artifact_hashes']['d\\analysis\\RB1_G1_B\\TAU.csv']==cfg[3]['sha256'],'historical provenance')
    spec=importlib.util.spec_from_file_location('frozen_s7',source)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    prefixes=read(P/'TUNING_BOOTSTRAP_INDICES.json')['prefix_order']
    keys=[(r,p,p+b,t) for r in range(1,65) for p in prefixes for b in 'ATC' for t in range(1,14)]
    known=set(keys); pairset={k[:2] for k in known}; files={k[:3] for k in known}
    unavailable={(21,'TCG'),(49,'GAG')}
    old_missing={k for k in known if k[:2] in unavailable}
    require(len(old_missing)==78,'documented G0 missing encoding keys')
    historical=['G0','G1']
    observations={}
    for a,pipe in zip(historical,(g0tau,g1tau),strict=True):
        tab={}
        for row in rows(pipe):
            k=(int(row['r']),row['prefix'],row['file'],int(row['t']))
            require(k not in tab and k in known and int(row['H_final'])==15000,'frozen 15k key '+a)
            require((a=='G0' and row['candidate']=='RB1' and row['arm']=='B') or
                    (a=='G1' and row['role']=='RB1_G1_B'),'arm binding')
            tab[k]=None if row['tau']=='INF' else int(row['tau'])
        require(set(tab)==(known-old_missing if a=='G0' else known),'actual historical coverage '+a)
        if a=='G0':tab.update(dict.fromkeys(old_missing,None))
        observations[a]=tab
    fail0=unavailable
    require(read(gintegrity)['failed_sets']['RB1_G1_B']==[],'reported RB1/G1 encode steps')
    enc={a:{k:int(not (a=='G0' and k in fail0)) for k in pairset} for a in historical}
    ceil={'G0':{},'G1':{}}
    for r in range(1,65):
        p=RB/'ceiling'/f'r{r:02d}'/'ceiling.csv'
        rec=p.with_name('COMPLETE.json')
        cfg.append(bind(p,read(rec)['hashes']['ceiling.csv']))
        for row in rows(p):
            k=r,row['prefix'],row['file']
            require(k not in ceil['G0'],'ceiling duplicate')
            ceil['G0'][k]=int(row['BP_possible'])
    need_zero={k for k in files if k[:2] in unavailable}
    require(set(ceil['G0'])==files-need_zero,'ceiling key coverage G0')
    ceil['G0'].update(dict.fromkeys(need_zero,0))
    for row in rows(g1ceil):
        k=int(row['r']),row['file'][:3],row['file']
        require(k not in ceil['G1'] and row['role']=='RB1_G1_B','ceiling duplicate or arm')
        ceil['G1'][k]=int(row['BP_possible'])
    require(set(ceil['G1'])==files,'ceiling key coverage G1')
    draws=[json.loads(line) for line in bootstrap.read_text(encoding='utf8').splitlines()]
    # "G2a" is the frozen analysis API's candidate argument name, supplied with historical G1 only.
    rep=lambda source:{'G0':source['G0'],'G2a':source['G1']}
    ans=m.analyze(rep(observations),rep(enc),rep(ceil),keys,prefixes,draws,15,True)
    check=ans['bootstrap']
    require(check is not None,'baseline regression gate did not produce bootstrap')
    hist={a:{p:Counter(observations[a][k] for k in keys if k[1]==p) for p in prefixes} for a in historical}
    hpair=Counter()
    h_table=[]
    for i,draw in enumerate(draws,1):
        weights=Counter(draw)
        pair=[]
        for arm in historical:
            s=Counter()
            for ix,w in weights.items():
                for h,x in hist[arm][prefixes[ix]].items():s[h]+=w*x
            pair.append(next((h for h in range(16) if 10*sum(s.get(k,0) for k in range(h+1))>=9*len(keys)),None))
        hpair[tuple(pair)]+=1
        h_table.append(dict(replicate=i,H_G0=pair[0],H_G1=pair[1],delta_exact=str(check['replicates'][i-1]['delta'])))
    table(OUT/'LEGACY_G0_G1_BOOTSTRAP_REPLICATES.csv',h_table)
    expected=[8603.878705929486,8704.40204326923,100.5233373397441,93.6873998397441,201.68519631410345]
    actual=[ans['arms']['G0']['E_read']['read'],ans['arms']['G2a']['E_read']['read'],ans['delta_TUNING']['read'],
            check['nearest_rank_95_lower']['read'],check['nearest_rank_95_upper']['read']]
    exact={(7,7):7790,(6,7):2189,(7,8):14,(6,6):7}
    ok=all(math.isclose(a,b,rel_tol=0,abs_tol=1.e-9) for a,b in zip(actual,expected,strict=True)) and hpair==exact and (
        ans['arms']['G0']['H090'],ans['arms']['G2a']['H090'],check['negative_infinite'],check['positive_infinite'],check['indeterminate'])==(7000,7000,0,0,0)
    write(OUT/'REGRESSION_G0_G1_BASELINE.json',dict(status='PASS' if ok else 'STOP_REGRESSION_G0_G1_MISMATCH',mode='Frozen analysis on earlier public G0 and G1 only',
          tolerance_absolute_read=1.e-9,numerical_order=['G0_E','G1_E','G1_minus_G0','nearest_rank_L','nearest_rank_U'],
          actual=actual,expected=expected,H090=[ans['arms']['G0']['H090'],ans['arms']['G2a']['H090']],
          h_pairs=[dict(h0=k[0],h1=k[1],n=v) for k,v in sorted(hpair.items())],
          replicate_counts=dict(finite=10000-check['negative_infinite']-check['positive_infinite']-check['indeterminate'],
                                negative_inf=check['negative_infinite'],positive_inf=check['positive_infinite'],indeterminate=check['indeterminate']),
          synthetic_scoring_flag_argument='Regression only; paired historical keys, not a new G2 paired audit.',
          excluded_or_imputed='78 documented historically absent G0 units are INF under §7, all other keys direct.',
          bootstrap_replication=bind(OUT/'LEGACY_G0_G1_BOOTSTRAP_REPLICATES.csv'),
          input_hashes=cfg,launch_command=sys.argv,analysis_source_diff='none',python=sys.version,
          new_G2_performance_read=False,heldout_access=False))
    require(ok,'independent benchmark mismatch')
    print('R2 published G0/G1 regression PASS',actual,flush=True)

if __name__=='__main__':
    try:
        opening()
        execute_regression()
    except Exception as e:
        write(OUT/'REGRESSION_STOP.json',dict(status='SECTION7_LAUNCH_BLOCKED',message=str(e),traceback=traceback.format_exc()))
        print(type(e).__name__,str(e),flush=True)
        sys.exit(2)

