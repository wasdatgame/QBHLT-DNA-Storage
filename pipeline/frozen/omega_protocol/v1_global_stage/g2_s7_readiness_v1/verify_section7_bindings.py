import csv,json,hashlib,random,sys
from pathlib import Path
from collections import Counter
from readiness_controller import rd, sha, record

O=Path(__file__).resolve().parent
G=O.parent
P=G/'g2_tuning_section7_prep_v1'
A=G/'g2_definition_lock_windows_preflight_2026_11_24_attempt02'
R=G/'g2_design_score_2026_11_24_v2'/'input_packet'/'G2_RULES_v1_0_IMMUTABLE.md'

def info(p):
    return dict(path=str(p),bytes=p.stat().st_size,sha256=sha(p))
def rows(p):
    with p.open(encoding='utf8',newline='') as f:
        return list(csv.DictReader(f))

def verify():
    frozen=P/'G2_SECTION7_PREPARATION_FREEZE.json'
    assert sha(frozen)=='07988c4c0408d202d86d419c2dc62e614a213b5ddb91d045e458107ba52f3a62'
    f=rd(frozen)
    assert sha(R)==f['rules_sha256']=='2c4ce220f6b8a8ab13ec567ff297707b92e52f162248571fa3e8b1c3ade4ff4f'
    names=['TUNING_QUAD_BLOCK_PLAN_2048.csv','TUNING_MEASUREMENT_JOBS_1664.csv','TUNING_UNIT_KEYS_79872.csv','TRIAL1_REUSE_BINDINGS_18.csv']
    binding={name:info(P/name) for name in names}
    for name, detail in binding.items():
        assert detail['sha256']==f['records_sha256'][name],name
    prefix_meta=rd(P/'TUNING_BOOTSTRAP_INDICES.json')
    label=prefix_meta['seed_label']
    seed=prefix_meta['seed_uint32']
    assert label=='OMEGA-G2TUNING-BOOT-001' and seed==164067584
    assert seed==int.from_bytes(hashlib.sha256(label.encode()).digest()[:4],'big')
    prefixes=prefix_meta['prefix_order']
    assert len(prefixes)==len(set(prefixes))==32
    idx=Path(prefix_meta['path'])
    assert idx==A/'TUNING_BOOTSTRAP_INDICES.jsonl' and sha(idx)==prefix_meta['sha256']
    b=[json.loads(line) for line in idx.read_bytes().splitlines()]
    rng=random.Random(seed)
    assert len(b)==10000 and all(draw==[rng.randrange(32) for _ in range(32)] for draw in b)
    pairs=rows(P/names[0])
    by_pair={(int(x['r']),x['prefix']): x for x in pairs}
    assert len(pairs)==len(by_pair)==2048
    assert set(by_pair)=={(r,p) for r in range(1,65) for p in prefixes}
    assert {(r,p) for (r,p),x in by_pair.items() if x['G0_state']!='REUSE_G0_ENCODING'}=={(21,'TCG'),(49,'GAG')}
    planned=rows(P/names[1])
    job={(x['arm'],int(x['r']),int(x['trial'])):x for x in planned}
    assert len(planned)==len(job)==1664
    assert set(job)=={(a,r,t) for a in ('G0','G2a') for r in range(1,65) for t in range(1,14)}
    units=rows(P/names[2])
    keyset={(int(x['r']),x['prefix'],x['barcode'],int(x['trial'])) for x in units}
    assert len(units)==len(keyset)==79872
    assert keyset=={(r,p,p+s,t) for r,p in by_pair for s in 'ATC' for t in range(1,14)}
    failures=Counter()
    for row in units:
        r,p,trial=int(row['r']),row['prefix'],int(row['trial'])
        if row['G0_encoding']!='REUSE_G0_ENCODING':
            failures[r,p]+=1
        assert row['G0_encoding']==by_pair[r,p]['G0_state']
        assert row['G2a_encoding']==by_pair[r,p]['G2a_state']
        assert row['sampling_seed_uint32']==job['G0',r,trial]['sampling_seed']==job['G2a',r,trial]['sampling_seed']
        assert row['local_seed']==by_pair[r,p]['local_seed']
        assert row['global_seed']==by_pair[r,p]['global_seed']
    assert failures=={(21,'TCG'):39,(49,'GAG'):39}
    plan=rd(O/'CONTROLLER_FULL_SCOPE_PLAN_1664.json')
    assert plan['launch_authorized'] is False and plan['staged_production_bindings_verified'] is False
    assert {j['key'] for j in plan['jobs']}=={f'{a}/r{r:02d}_t{t:02d}' for a,r,t in job}
    for j in plan['jobs']:
        p=j['plan']
        assert p==job[p['arm'],int(p['r']),int(p['trial'])]
        expected_stages=['sample','cluster','local','trace']+(['ceiling'] if p['trial']=='1' else [])
        assert [s['stage'] for s in j['stages']]==expected_stages
        assert j['initial_H']==15000 and j['extension_H']==20000
    pmf=Path(f['PMF']['pmf_path'])
    g2cdf=A/'loader_probe/G2a.cdf.f64le'
    g0pmf=G/'global_build/NATIVE_G0_CANONICAL.pmf'
    assert sha(pmf)==f['PMF']['pmf_sha256'] and sha(g2cdf)==f['PMF']['cdf_sha256']
    assert sha(g0pmf)==f['G0']['pmf_sha256']
    statement=rd(O/'SECTION7_ANALYSIS_CHRONOLOGY_DEVIATION.json')
    _,_,verdict,_,_=statement['basis']
    confirm=rd(P/'G2_RESERVED_INDEPENDENT_REVIEW_BINDING.json')
    assert sha(Path(verdict['path']))==verdict['sha256']
    partial=rd(O/'FAILED_PAIR_WINDOWS_CRN_AUDIT.json')
    trial=rd(O/'CONTROLLER_REPLAY_AUDIT.json')
    assert trial['trial1_replay_cells']==18 and all(x['byte_matches']==295 for x in trial['checks'])
    exact=[]
    for item in partial['records']:
        r,p=item['r'],item['prefix']
        key=O/'partial_fixture'/f'r{r:02d}_{p}'
        evidence={}
        for path in sorted(key.rglob('*')):
            if path.is_file() and (path.name.endswith(('EXIT.json','COMMAND.json','.stderr','.stdout'))
                                    or path.name=='COMPLETE.json'):
                evidence[path.relative_to(O).as_posix()]=info(path)
        stderr=next(key.rglob('encode.stderr'))
        lines=[line for line in stderr.read_text(encoding='utf8',errors='replace').splitlines() if '[FATAL]' in line]
        assert len(lines)==1
        exact.append(dict(r=r,prefix=p,local_G0_G2a_bytes_match=item['local_bytes_same_as_G0'],
                          original_G0_failed_units_retained=failures[r,p],original_G0_ceiling_zero=3,
                          G2a_global_encoder_fatal=lines[0], evidence=evidence,
                          status='DOCUMENTED_G2a_ENCODER_FAILURE_NOT_FULL_TUNING_PERFORMANCE'))
    rd_meta=rd(O/'CONFIRM_ANALYSIS_PREPARATION_FREEZE.json')
    assert rd_meta['confirmation_execution_authorized'] is False
    ar=rd(O/'REGRESSION_G0_G1_BASELINE.json')
    assert ar['status']=='PASS'
    audit=rd(O/'DISK_RETENTION_SAFETY.json')
    record(O/'SECTION7_INPUT_BINDINGS_AND_FAILURE_EVIDENCE.json',dict(
        status='PASS_STATIC_CONTRACT_AND_PRIOR_FAILED_PAIR_EVIDENCE',
        original_preparation=info(frozen), frozen_original_rules=info(R),
        analysis=info(P/'section7_analysis.py'), plan_inputs=binding,
        G2a_PMF=info(pmf), G2a_loader_CDF=info(g2cdf), G0_PMF=info(g0pmf),
        runtime_bindings=rd(O/'nine_originals/STAGE_CONTRACT_REFERENCE.json')['decoder_and_sampler_sources'],
        bootstrap=dict(label=label,seed=seed,valid_rows=len(b),prefix_count=len(prefixes),indices=info(idx)),
        required_32_prefix_order=prefixes, two_arm_measurement_cells=1664, quad_slots_per_arm=2048,
        trial_unit_keys_per_arm=79872, ceiling_keys_per_arm=6144,
        historical_G0_failures=exact, G0_G2a_sampling_seed_pairing_keys_checked=79872,
        frozen_independent_reserved_review_binding=info(P/'G2_RESERVED_INDEPENDENT_REVIEW_BINDING.json'),
        original_output_binding_only=True, full_production_started=False,
        physical_recipe_binding='NOT_VERIFIED'))
if __name__=='__main__':
    verify()

