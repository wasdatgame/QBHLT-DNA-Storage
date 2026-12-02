import csv
import hashlib
import importlib.util
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

A = Path(__file__).resolve().parent
G = A.parent
O = G.parent
P = O.parent
SEED_MANIFEST = O/'v1_freeze/seed_manifest.csv'
FROZEN = O/'v1_freeze/tools/regenerate_manifest.py'
SEED_SHA = '234bc802519f488882731f6cc32976e2858331987106940ae4be5f1321371aea'
LABELS = ('OMEGA-G2TUNING-BOOT-001','OMEGA-G2CONFIRM1-BOOT-001')
M32 = (1 << 32)-1
M64 = (1 << 64)-1
FIELDNAMES = ('area','namespace','r','t','base_label','final_label','uint32')


class Stop(RuntimeError):
    pass


def need(ok, why):
    if not ok:
        raise Stop(str(why))


def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def text(p):
    return p.read_text(encoding='utf-8-sig')


def jread(p):
    return json.loads(text(p))


def rows(p):
    with p.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


def csv_out(p, fields, values):
    with p.open('x',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fields,lineterminator='\n')
        w.writeheader()
        w.writerows(values)


def jout(p,value):
    with p.open('x',encoding='utf-8',newline='\n') as f:
        json.dump(value,f,ensure_ascii=False,indent=2)
        f.write('\n')


def seed32(label):
    return int.from_bytes(hashlib.sha256(label.encode('ascii')).digest()[:4],'big') or 1


def seed64(s):
    return int.from_bytes(hashlib.sha256(s.encode('ascii')).digest()[:8],'big')


def cpp_seed(base, suffix):
    h=1469598103934665603 ^ base
    for c in suffix.encode('ascii'):
        h=((h ^ c)*1099511628211)&M64
    return h


def stream_values(base, barcode, inner_trial=1):
    file_trial=seed64(f'{base}:{barcode}:{inner_trial}')
    folder_trial=cpp_seed(base,f'{barcode}:{inner_trial}:folder')
    return (file_trial,seed64(f'{file_trial}:SOURCE_SAMPLING'),seed64(f'{file_trial}:IDS_ERRORS'),
            folder_trial,cpp_seed(folder_trial,'SOURCE_SAMPLING'),cpp_seed(folder_trial,'IDS_ERRORS'))


STREAM_NAMES=('file_trial','file_sampling','file_channel','folder_trial','folder_sampling','folder_channel')


def bootstrap(prefixes, label, seed, name):
    target=A/(name+'_BOOTSTRAP_INDICES.jsonl')
    rng=random.Random(seed)
    with target.open('xb') as f:
        for _ in range(10000):
            indices=[rng.randrange(32) for _ in range(32)]
            f.write(json.dumps(indices,separators=(',',':')).encode('ascii')+b'\n')
    rng=random.Random(seed)
    count=0
    with target.open('rb') as f:
        for line in f:
            v=json.loads(line)
            need(len(v)==32 and all(type(x) is int and 0<=x<32 for x in v),'bootstrap index domain')
            need(v==[rng.randrange(32) for _ in range(32)],'bootstrap regeneration mismatch')
            count+=1
    need(count==10000,'bootstrap draw coverage')
    result=dict(path=str(target),sha256=sha(target),seed_label=label,seed_uint32=seed,rows=count,
                 indices_per_row=32,zero_based=True,prefix_order=prefixes,
                 rng='Python random.Random(seed).randrange(32) with replacement (MT19937)',
                 python=sys.version.split()[0],same_indices_across_arms=True,recompute_H090_each_arm_each_replicate=True,
                 interval='nearest rank 2.5% and 97.5%; ranks 250 and 9750 at 10,000 draws',
                 indefinite_bounds='indeterminate enters as -INF for lower and +INF for upper')
    jout(A/(name+'_BOOTSTRAP_INDICES.json'),result)
    return result


def measure_assignments(ns, b, legacy):
    if ns=='LOCAL':
        master,retries=legacy.local_values(b)
        return {'LOCAL_BASE':[b],'LOCAL_PREFIX_MASTER':master,'LOCAL_BLOCK_RETRY':retries}
    if ns=='GLOBAL':
        return {'GLOBAL_BASE':[b],'GLOBAL_GSEED':[(b+1009*i)&M32 for i in range(1,33)]}
    if ns in ('SAMPLING','BOOT'):
        return {'SAMPLING_AND_BOOT':[b]}
    raise Stop('unexpected seed namespace '+ns)


def main():
    astatus=jread(A/'PREFLIGHT_A_STATUS.json')
    ar=jread(A/'REVIEW_PACKAGE_A_RECEIPT.json')
    need(astatus['status']=='PASS' and ar['status']=='PASS' and
         sha(Path(ar['path']))==ar['sha256'],'A evidence not complete')
    need(sha(SEED_MANIFEST)==SEED_SHA,'source seed manifest SHA mismatch')
    proto=O/'v1_freeze/protocol_v1.json'
    frozen_source_hash=sha(FROZEN)
    spec=importlib.util.spec_from_file_location('frozen_seed_rule',FROZEN)
    legacy=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(legacy)
    # Only in-memory generation from the verified frozen verifier, never its file-writing main.
    frozen_reference,_,_,_=legacy.generate()
    source=rows(SEED_MANIFEST)
    need(len(source)==len(frozen_reference)==12551 and
         [tuple(x[k] for k in FIELDNAMES) for x in source]==
         [tuple(str(y) for y in row) for row in frozen_reference],'cannot independently reproduce frozen manifest')
    phases=Counter((x['area'],x['namespace']) for x in source)
    template=[x for x in source if x['area']=='TUNING']
    need(Counter(x['namespace'] for x in template)=={'LOCAL':64,'GLOBAL':64,'SAMPLING':4096},
         'unexpected TUNING label template')
    ref_boot=next(x for x in source if x['area']=='ANALYSIS' and x['namespace']=='BOOT')
    prefixes=jread(O/'v1_baseline/MAIN_BATCH_PLAN.json')['prefixes']
    need(len(prefixes)==len(set(prefixes))==32 and all(re.fullmatch(r'[ACGT]{3}',p) for p in prefixes),
         '32 prefix order')
    bcs=[p+b for p in prefixes for b in 'ATC']
    sampler=P/'outputs/result_note02_reproduction/decoder/source/sampling_total_gaussian_file.py'
    decoder=P/'outputs/result_note02_reproduction/decoder/source/qblt_fallback_global_gaussian_exact.cpp'
    frozen_boot=G/'heldout_prep/heldout_analysis.py'
    bindings={k:sha(k) for k in (proto,FROZEN,sampler,decoder,frozen_boot,SEED_MANIFEST)}
    bootstrap_doc=jread(G/'heldout_prep/HELDOUT_ANALYSIS_CODE_FREEZE_MANIFEST.json')
    need(bindings[frozen_boot]==next(x['sha256'] for x in bootstrap_doc['code']
         if Path(x['path'])==frozen_boot),'bootstrap implementation hash')
    need('indices=[rng.randrange(n) for j in range(n)]' in text(frozen_boot)
         and 'random.Random(seed)' in text(frozen_boot),'bootstrap algorithm reference')
    stext=text(sampler)
    dtext=text(decoder)
    need('f"{base_seed}:{barcode}:{trial}".encode("ascii")' in stext and
         '"SOURCE_SAMPLING"' in stext and '"IDS_ERRORS"' in stext and
         "1469598103934665603ULL ^ base" in dtext and '1099511628211ULL' in dtext
         and 'x.barcode + ":" + std::to_string(x.trial) + ":folder"' in dtext,
         'frozen sampling/channel derivation anchor')
    used={n:set() for n in ('LOCAL_BASE','LOCAL_PREFIX_MASTER','LOCAL_BLOCK_RETRY','GLOBAL_BASE',
                             'GLOBAL_GSEED','SAMPLING_AND_BOOT')}
    past_i=used['LOCAL_BLOCK_RETRY']
    for b in legacy.OLD_BASES:
        past_i.update(legacy.local_values(b)[1])
    used['GLOBAL_GSEED'].update(444+1009*i for i in range(1,33))
    for record in source:
        x=int(record['uint32'])
        need(seed32(record['final_label'])==x,'invalid existing label value')
        for role,values in measure_assignments(record['namespace'],x,legacy).items():
            used[role].update(values)
    original_counts={k:len(v) for k,v in used.items()}

    # Derived file/folder streams are scoped by actual internal trial 1. Inspect
    # every sampling seed label in each old area, including inactive outer trials.
    # No old scientific artifacts, measured data or output directories are accessed.
    old_streams=[set() for _ in STREAM_NAMES]
    for record in source:
        if record['namespace']!='SAMPLING':
            continue
        base=int(record['uint32'])
        for barcode in bcs:
            for registry,v in zip(old_streams,stream_values(base,barcode),strict=True):
                registry.add(v)
    old_stream_counts=dict(zip(STREAM_NAMES,map(len,old_streams),strict=True))
    print('B original manifest reproduced; uint32 and derived registries ready',flush=True)
    new=[]
    regenerations=[]
    streamn=[0]*len(STREAM_NAMES)

    def allocate(area,ns,r,t,base_label,expected_seed=None):
        suffix=0
        while True:
            label=base_label if suffix==0 else f'{base_label}-R{suffix}'
            base=seed32(label)
            if suffix==0 and expected_seed is not None:
                need(base==expected_seed,'unexpected explicit bootstrap candidate seed')
            sets=measure_assignments(ns,base,legacy)
            reasons=[]
            for role,values in sets.items():
                if 0 in values or len(set(values))!=len(values) or not used[role].isdisjoint(values):
                    reasons.append(role)
            candidates=[]
            if ns=='SAMPLING':
                candidates=list(zip(*(stream_values(base,barcode) for barcode in bcs),strict=True))
                for role,registry,v in zip(STREAM_NAMES,old_streams,candidates,strict=True):
                    if len(set(v))!=len(v) or not registry.isdisjoint(v):
                        reasons.append(role)
            if not reasons:
                for role,values in sets.items():
                    used[role].update(values)
                for ix,(registry,v) in enumerate(zip(old_streams,candidates)):
                    registry.update(v)
                    streamn[ix]+=len(v)
                return dict(area=area,namespace=ns,r=r,t=t,base_label=base_label,
                            final_label=label,uint32=base)
            regenerations.append(dict(base_label=base_label,candidate_label=label,reasons=reasons))
            suffix+=1
            need(suffix<10000,'collision resolution limit')

    for row in template:
        original_label=row['base_label']
        need(original_label.startswith('OMEGA-TUNING-'),'template area prefix')
        new.append(allocate('G2CONFIRM1',row['namespace'],int(row['r']),row['t'],
                       original_label.replace('OMEGA-TUNING-','OMEGA-G2CONFIRM1-',1)))
    tun=allocate('ANALYSIS','BOOT',int(ref_boot['r']),ref_boot['t'],LABELS[0],164067584)
    con=allocate('ANALYSIS','BOOT',int(ref_boot['r']),ref_boot['t'],LABELS[1])
    need(len(new)==4224 and len({x['final_label'] for x in new})==4224,'new manifest coverage')
    csv_out(A/'G2CONFIRM1_SEED_MANIFEST.csv',FIELDNAMES,new+[con])
    csv_out(A/'G2TUNING_BOOTSTRAP_SEED.csv',FIELDNAMES,[tun])
    by_key={(x['namespace'],x['r'],int(x['t']) if x['t'] else 0):x for x in new}

    def derived():
        for r in range(1,65):
            l=by_key['LOCAL',r,0]['uint32']
            g=by_key['GLOBAL',r,0]['uint32']
            master,retry=legacy.local_values(l)
            for i,prefix in enumerate(prefixes):
                for b,base in enumerate('ATC'):
                    for k in range(5):
                        yield dict(r=r,prefix=prefix,file=prefix+base,local_retry_offset=k,
                                   local_master=master[i],local_block_seed=retry[15*i+5*b+k],
                                   global_gseed=(g+1009*(i+1))&M32)
    csv_out(A/'G2CONFIRM1_DERIVED_ENCODING_SEEDS.csv',
            ('r','prefix','file','local_retry_offset','local_master','local_block_seed','global_gseed'),derived())

    unit_fields=('area','r','prefix','file','outer_trial','internal_trial','shared_by_arms','sampling_label',
                 'sampling_uint32','local_master_uint32','global_gseed_uint32',*STREAM_NAMES)
    def units():
        for r in range(1,65):
            for i,prefix in enumerate(prefixes,1):
                for tag in 'ATC':
                    barcode=prefix+tag
                    for t in range(1,14):
                        row=by_key['SAMPLING',r,t]
                        base=row['uint32']
                        yield dict(area='G2CONFIRM1',r=r,prefix=prefix,file=barcode,outer_trial=t,internal_trial=1,
                                   shared_by_arms='RB1/G2/B & RB1/G0/B',sampling_label=row['final_label'],
                                   sampling_uint32=base,local_master_uint32=(by_key['LOCAL',r,0]['uint32']+1009*i)&M32,
                                   global_gseed_uint32=(by_key['GLOBAL',r,0]['uint32']+1009*i)&M32,
                                   **dict(zip(STREAM_NAMES,stream_values(base,barcode),strict=True)))
    units_path=A/'G2CONFIRM1_UNIT_MANIFEST.csv'
    csv_out(units_path,unit_fields,units())
    observed=rows(units_path)
    need(len(observed)==79872 and all(x['internal_trial']=='1' for x in observed)
         and len({(x['r'],x['prefix'],x['file'],x['outer_trial']) for x in observed})==len(observed),
         'new confirmation population keys')
    need(sum(1 for _ in rows(A/'G2CONFIRM1_DERIVED_ENCODING_SEEDS.csv'))==30720,'local/search seed keys')
    need(sha(SEED_MANIFEST)==SEED_SHA and sha(FROZEN)==frozen_source_hash,'input seed sources changed')
    t_proof=bootstrap(prefixes,tun['final_label'],tun['uint32'],'TUNING')
    c_proof=bootstrap(prefixes,con['final_label'],con['uint32'],'CONFIRM')
    report=dict(status='PASS',source_seed_manifest_sha256=SEED_SHA,frozen_reproduction_rows=len(source),
                original_namespaces={f'{a}/{n}':v for (a,n),v in phases.items()},
                confirm_candidate_template='replace OMEGA-TUNING- with OMEGA-G2CONFIRM1- in base labels',
                confirm_candidate_namespaces=dict(Counter(x['namespace'] for x in new)),
                stage1_stage2_input_trial_rule='outer trial determines manifest sampling seed, frozen subprocess internal trial = 1',
                collision_namespace_sizes_original=original_counts,
                collision_values_added_per_namespace={role:len(v)-original_counts[role] for role,v in used.items()},
                historical_derived_read_substream_registry_sizes=old_stream_counts,
                new_read_substreams_per_namespace=dict(zip(STREAM_NAMES,streamn,strict=True)),
                generation_order='LOCAL, GLOBAL, SAMPLING, TUNING BOOT, CONFIRM BOOT',
                frozen_local_retry_rule='three block XOR derivations x5 attempts; same frozen prefix master',
                native_global_slot_retry_scope='internal transient states keyed by gseed + row + attempt; independently allocated global seed is the prefix gseed',
                scope=['prior PILOT/TUNING/HELDOUT seed registry metadata only and original BOOT',
                       'all 4096 new sampling labels and six file/folder substreams per barcode',
                       'within-mode and cross-area collisions by RNG purpose; fixed abundance not regenerated'],
                rejected_candidates=regenerations,accepted_overlap_n=0,confirmation_units_per_arm=79872,
                source_and_algorithm_hashes={str(p):h for p,h in bindings.items()},
                tuning_bootstrap=t_proof,confirmation_bootstrap=c_proof,performed_performance_or_decoder_calls=False)
    jout(A/'SEED_COLLISION_PROOF.json',report)
    names=('PREFLIGHT_A_STATUS.json','REVIEW_PACKAGE_A_RECEIPT.json','G2_EXECUTION_FREEZE_RECORD.json',
           'G2CONFIRM1_SEED_MANIFEST.csv','G2CONFIRM1_DERIVED_ENCODING_SEEDS.csv','G2CONFIRM1_UNIT_MANIFEST.csv',
           'G2TUNING_BOOTSTRAP_SEED.csv','TUNING_BOOTSTRAP_INDICES.jsonl','CONFIRM_BOOTSTRAP_INDICES.jsonl',
           'TUNING_BOOTSTRAP_INDICES.json','CONFIRM_BOOTSTRAP_INDICES.json','SEED_COLLISION_PROOF.json')
    new_hashes={n:sha(A/n) for n in names}
    final=dict(status='PASS',TUNING_bootstrap=t_proof,confirmation_bootstrap=c_proof,
               actual_units_per_arm=79872,manifest_seed_rows=4225,collision_retries=len(regenerations),
               no_performance_computed=True,no_old_heldout_output_access=True,hashes=new_hashes)
    jout(A/'PREFLIGHT_B_STATUS.json',final)
    jout(A/'PREFLIGHT_STATUS.json',dict(status='READY_FOR_CLAUDE_PREEXECUTION_AUDIT',
           A_status='PASS',B_status='PASS',A_status_sha256=sha(A/'PREFLIGHT_A_STATUS.json'),
           B_status_sha256=sha(A/'PREFLIGHT_B_STATUS.json'),execution_freeze_A_sha256=sha(A/'G2_EXECUTION_FREEZE_RECORD.json'),
           locked_A_package_sha256=ar['sha256'],new_A_and_B_bindings=new_hashes,
           g2_performance_evaluated=False,g2_performance_authorized=False,reserved_families_accessed=False))
    with (A/'SHA256SUMS.txt').open('x',encoding='utf-8',newline='\n') as f:
        for n,h in sorted({**new_hashes,'PREFLIGHT_B_STATUS.json':sha(A/'PREFLIGHT_B_STATUS.json'),
                           'PREFLIGHT_STATUS.json':sha(A/'PREFLIGHT_STATUS.json')}.items()):
            f.write(h+'  '+n+'\n')
    print(json.dumps(dict(status=final['status'],actual_units_per_arm=79872,
          tuning_bootstrap=t_proof['sha256'],confirm_bootstrap=c_proof['sha256'],
          seed_manifest_sha256=new_hashes['G2CONFIRM1_SEED_MANIFEST.csv'],
          collision_retries=len(regenerations),status_sha256=sha(A/'PREFLIGHT_STATUS.json')),
          ensure_ascii=False),flush=True)


if __name__=='__main__':
    try:
        main()
    except Exception as exc:
        jout(A/'PREFLIGHT_B_STATUS.json',dict(status='STOP_PREEXECUTION_FREEZE_INCOMPLETE',phase='B',
             category=type(exc).__name__,detail=str(exc),performance_executed=False))
        raise
