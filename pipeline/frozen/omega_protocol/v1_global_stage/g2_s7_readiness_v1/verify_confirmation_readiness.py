import csv, hashlib, inspect, json, random, shutil, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import section8_confirmation as analysis

OUT = Path(__file__).resolve().parent
G = OUT.parent
A = G / 'g2_definition_lock_windows_preflight_2026_11_24_attempt02'
P = G / 'g2_tuning_section7_prep_v1'
PY = Path(sys.executable)
KST = timezone(timedelta(hours=9))
def now():
    return datetime.now(KST).isoformat(timespec='seconds')
def sha(p):
    with p.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()
def info(p):
    return {'path': str(p), 'sha256': sha(p), 'bytes': p.stat().st_size}
def write(name, result):
    with (OUT/name).open('x', encoding='utf8', newline='\n') as stream:
        json.dump(result, stream, indent=2, ensure_ascii=False)
        stream.write('\n')
def confirmation():
    book = A/'PREFLIGHT_B_STATUS.json'
    assert sha(book) == 'f57e7634064136ab672469a83d7f7a75612d24733b9a0907f98c80fb4eabacd5'
    approved = json.loads(book.read_bytes())
    metadata = approved['confirmation_bootstrap']
    pinned = {name: approved['hashes'][name] for name in ('CONFIRM_BOOTSTRAP_INDICES.jsonl',
        'G2CONFIRM1_SEED_MANIFEST.csv', 'G2CONFIRM1_DERIVED_ENCODING_SEEDS.csv',
        'G2CONFIRM1_UNIT_MANIFEST.csv', 'SEED_COLLISION_PROOF.json')}
    files = {}
    for name, expected in pinned.items():
        files[name] = info(A/name)
        assert files[name]['sha256'] == expected, name
    index = (A/'CONFIRM_BOOTSTRAP_INDICES.jsonl').read_bytes()
    assert metadata['seed_label'] == 'OMEGA-G2CONFIRM1-BOOT-001' and metadata['seed_uint32'] == 953841112
    assert int.from_bytes(hashlib.sha256(metadata['seed_label'].encode()).digest()[:4], 'big') == metadata['seed_uint32']
    assert tuple(metadata['prefix_order']) == analysis.PREFIXES
    draws = [json.loads(row) for row in index.splitlines()]
    rng = random.Random(metadata['seed_uint32'])
    assert len(draws) == 10000
    for draw in draws:
        assert draw == [rng.randrange(32) for _ in range(32)]
    with (A/'G2CONFIRM1_UNIT_MANIFEST.csv').open(encoding='utf-8-sig', newline='') as stream:
        keys = [(int(r['r']), r['prefix'], r['file'], int(r['outer_trial'])) for r in csv.DictReader(stream)
                if r['area']=='G2CONFIRM1' and r['internal_trial']=='1']
    assert len(keys) == len(set(keys)) == 79872 and set(keys) == set(analysis.KEYS)
    quad = {key[:2]: 1 for key in keys}
    graphs = {key[:3]: 1 for key in keys}
    require = analysis.analyze_confirmation
    args = dict(paired_audit_pass=True, local_identity_pass=True)
    clean = {a:dict(quad) for a in ('G0','G2a')}
    good = {a:dict(graphs) for a in clean}
    normal = {'G0':dict.fromkeys(keys,7),'G2a':dict.fromkeys(keys,6)}
    finite = require(normal, clean, good, index, 15, **args)
    assert finite['gate']=='CONFIRMATION_SUPERIORITY_CRITERIA_MET'
    assert finite['delta_confirmation']['read']==-1000
    assert finite['bootstrap']['nearest_rank_95_upper']['read']==-1000
    missed = {a:dict.fromkeys(keys,None) for a in clean}
    expanded = require(missed, clean, good, index, 15, **args)
    assert expanded['gate']=='EXPANSION_REQUIRED_FOR_BOTH_ARMS'
    for case, expectation in (({'G0':missed['G0'],'G2a':normal['G2a']},'-INF'),
                             ({'G0':normal['G0'],'G2a':missed['G2a']},'+INF'),
                             (missed,'INDETERMINATE')):
        r = require(case, clean, good, index, 20, extension_trigger_and_common_prefix_pass=True, **args)
        assert r['delta_confirmation']==expectation
        assert len(r['bootstrap']['replicates'])==10000
        assert r['bootstrap']['indeterminate']==(10000 if expectation=='INDETERMINATE' else 0)
        assert r['gate']==('CONFIRMATION_SUPERIORITY_CRITERIA_MET' if expectation=='-INF' else 'CONFIRMATION_IMPROVEMENT_NOT_ESTABLISHED')
    rejected = []
    for name, records, horizon, idx, opts in (
        ('missing_key', {'G0':{},'G2a':normal['G2a']},15,index,args),
        ('H20_without_replay_evidence',normal,20,index,args),
        ('wrong_index_bytes',normal,15,index[:-1],args),
        ('missing_local_identity',normal,15,index,dict(paired_audit_pass=True,local_identity_pass=False))):
        try:
            require(records,clean,good,idx,horizon,**opts)
        except ValueError:
            rejected.append(name)
        else:
            raise AssertionError(name)
    negative = dict(good)
    negative['G2a'] = dict(graphs)
    negative['G2a'][keys[0][:3]] = 0
    absent = dict(normal)
    absent['G2a'] = dict(normal['G2a'])
    for k in keys:
        if k[:3]==keys[0][:3]:
            absent['G2a'][k]=None
    assert require(absent,clean,negative,index,15,**args)['gate']=='STOP_CONFIRMATION_NEW_ENCODING_OR_CEILING_LOSS'
    write('CONFIRM_ANALYSIS_PREPARATION_FREEZE.json', dict(status='PROSPECTIVE_ARITHMETIC_FROZEN_PENDING_INDEPENDENT_REVIEW',
        recorded_at_kst=now(), no_new_tuning_G2_data_used=True, production_normalization_status='NOT_VERIFIED',
        code=[info(Path(inspect.getfile(analysis))), info(analysis._CORE), info(Path(__file__))],
        basis=info(book), python=dict(**info(PY), version=sys.version), frozen_inputs=files,
        seed_label=metadata['seed_label'], seed_uint32=metadata['seed_uint32'], synthetic_expected_tests_passed=10,
        bootstrap_draws_verified=10000, manifest_keys_verified=79872, rejected_cases=rejected,
        confirmation_execution_authorized=False, independent_review='PENDING'))
if __name__=='__main__':
    confirmation()

