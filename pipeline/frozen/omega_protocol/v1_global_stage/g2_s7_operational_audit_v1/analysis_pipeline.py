"""Audit-only downstream composition. Published G0 and synthetic receipts are the only allowed inputs."""
from controller import *
from section7_normalize_v3 import normalize,roster,guard_g0_tau
from scope import info,csvr
import importlib.util,csv,io,hashlib,lzma,shutil
from operating_guard import ntfs_alloc
from collections import Counter

P=G/'g2_tuning_section7_prep_v1'
META=FINAL/'NORMALIZER_FINAL_FREEZE.json'
def analysis_module():
    q=read(META)
    x=Path(info(q['analysis']['path'],q['analysis']['sha256'])['path'])
    spec=importlib.util.spec_from_file_location('section7_frozen_analysis',x)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

def analysis_result(h,current,legacy_g0,order,indices,analysis,gate_receipt,window_ok=False):
    observations,encoding,ceilings,keys=current
    verify(len(keys)==79872 and len(set(keys))==79872,'STOP_FULL_ANALYSIS_KEYS')
    verify(set(observations)=={'G0','G2a'} and set(encoding)==set(ceilings)==set(observations),
            'STOP_ANALYSIS_ARM_SET')
    binding=dict(matches=len(keys),role='G0',horizon=15,proof='exact normalized tau equality')
    if h==15:
        guard_g0_tau(legacy_g0,observations['G0'],keys)
        receipt(gate_receipt,binding)
    else:
        verify(gate_receipt.is_file() and read(gate_receipt)==binding,'STOP_G0_GATE_FOR_EXTENSION')
    result=analysis.analyze(observations,encoding,ceilings,keys,order,indices,h,True,window_ok)
    verify(all(key in result for key in ('gate','arms','recovery_curves','family_diagnostics','paired_recoverability_losses')),
            'STOP_ANALYSIS_REQUIRED_OUTPUTS')
    verify({f['family'] for f in result['family_diagnostics']}==set(range(1,65)),
           'STOP_FAMILY_DIAGNOSTIC_COVERAGE')
    # Recover the report boundary from the already produced curve. No scientific rule or threshold changes.
    boundary={}
    for a,curve in result['recovery_curves'].items():
        h90=result['arms'][a]['H090']
        boundary[a]={'H090':h90,'previous_grid':next((v for v in curve if h90 and v['H']==h90-1000),None)}
        verify(h90 in (None,0) or boundary[a]['previous_grid'] is not None,'STOP_PREVIOUS_GRID_REPORT_OUTPUT')
    return dict(result=result,boundary=boundary)

def run_pipeline(root,order,indices,intake,legacy_g0,allow_model='SYNTHETIC_ONLY'):
    """Link normalization output, gate state, H20 branch, family outputs and lossless archive."""
    verify(root.parent==OUT/'fixtures' and allow_model=='SYNTHETIC_ONLY','STOP_PRODUCTION_AUTHORIZATION_REQUIRED')
    m=analysis_module()
    gate=root/'G0_EXACT_GATE.json'
    a=analysis_result(15,intake(15),legacy_g0,order,indices,m,gate)
    seq=['NORMALIZE_H15','G0_TAU_GATE_79872','ANALYZE_H15']
    x=a
    if a['result']['gate']=='EXPANSION_REQUIRED_FOR_BOTH_ARMS':
        prior=read(FINAL/'DISK_AND_WORKER_FINAL_REVIEW.json')['storage_estimate']
        verify(shutil.disk_usage(root).free>=prior['H15_plus_H20_minimum_recommended_start_free_bytes'],
                'STOP_H20_FREE_SPACE_REASSESS')
        receipt(root/'H20_EXTENSION_LAUNCH_SCOPE.json',dict(authorized_fixture=True,h=20,arms=['G0','G2a'],checked_h15=True))
        seq+=['H20_REASSESS_DISK','VALIDATE_H20_V3_AND_WINDOW']
        x=analysis_result(20,intake(20),legacy_g0,order,indices,m,gate,True)
        seq.append('ANALYZE_H20')
    out=root/'FINAL_SYNTHETIC_ANALYSIS.json'
    receipt(out,x)
    packed=root/'FINAL_SYNTHETIC_ANALYSIS.xz'
    with packed.open('xb') as f:f.write(lzma.compress(out.read_bytes(),preset=1))
    restored=hashlib.sha256(lzma.decompress(packed.read_bytes())).hexdigest()
    verify(restored==sha(out),'STOP_ANALYSIS_ARCHIVE_ROUNDTRIP')
    seq+=['FAMILY_REPORT','LOSSLESS_ARCHIVE']
    return dict(sequence=seq,h15_gate=a['result']['gate'],terminal_gate=x['result']['gate'],
                family_count=len(x['result']['family_diagnostics']),source_retained=info(out),
                verified_xz=info(packed),restored_sha256=restored)

def fixture():
    root=OUT/'fixtures'/'intake'
    root.mkdir(parents=True)
    meta=read(P/'TUNING_BOOTSTRAP_INDICES.json')
    order=meta['prefix_order']
    p=Path(info(meta['path'],meta['sha256'])['path'])
    indices=[json.loads(line) for line in p.read_bytes().splitlines()]
    keys=roster(order)
    plan='model-audit'
    missing={(21,'TCG'),(49,'GAG')}
    encoding={a:{k[:2]:int(k[:2] not in missing) for k in keys} for a in ('G0','G2a')}
    def write(name,headed,records):
        target=root/name
        with target.open('x',encoding='utf8',newline='') as stream:
            t=csv.writer(stream,lineterminator='\n')
            t.writerow(headed);t.writerows(records)
        return info(target)
    def fabricate():
        shared={}
        for arm in ('G0','G2a'):
            for absent in (None,'TCG','GAG'):
                bars=[p+b for p in order if p!=absent for b in 'ATC']
                failed=set(bars[:12]) if arm=='G2a' else set()
                site=str((arm,absent)).replace(' ','')
                s1=write(site+'_stage1.csv',('barcode','prefix','trial','sampling_number','success'),
                        [(b,b[:3],1,5000,int(b not in failed)) for b in bars])
                raw=write(site+'_trace.csv',('barcode','trial','folder_rsn','fallback_success'),
                         [(b,1,1000*h,0) for b in sorted(failed) for h in range(1,16)])
                ceiling=write(site+'_ceiling.csv',('file','prefix','BP_possible','recovered_count','target_count','inconsistent','value_mismatch'),
                            [(b,b[:3],1,288,288,0,0) for b in bars])
                shared[arm,absent]=(s1,raw,ceiling)
        for a in ('G0','G2a'):
            for r in range(1,65):
                prefix=next((p for num,p in missing if r==num),None)
                s1,raw,ceil=shared[a,prefix]
                for t in range(1,14):
                    rc=dict(arm=a,family=r,trial=t,status='COMPLETE',plan_sha256=plan,stage1=s1,trace=raw)
                    if t==1:rc['ceiling']=ceil
                    yield rc
    data=list(fabricate())
    check_names=[]
    def blocked(name,call,want):
        try:call()
        except ValueError as e:verify(want in str(e),'STOP_WRONG_ANALYSIS_CHECK',str(e))
        else:raise RuntimeError('STOP_ANALYSIS_CHECK_DID_NOT_BLOCK '+name)
        check_names.append(name)
    blocked('missing receipt',lambda:normalize(data[1:],encoding,order,15,plan),'STOP_CELL_RECEIPT_COVERAGE')
    blocked('duplicate receipt',lambda:normalize(data+[data[0]],encoding,order,15,plan),'STOP_CELL_RECEIPT_IDENTITY')
    current=normalize(data,encoding,order,15,plan)
    obs,enc,ceil,roster_items=current
    verify(len(obs['G0'])==len(obs['G2a'])==79872 and sum(ceil['G0'].values())==6138,
           'STOP_SYNTHETIC_NORMALIZED_COVERAGE')
    verify(all(obs[a][k] is None and ceil[a][k[:3]]==0 for a in obs for k in keys if k[:2] in missing),
            'STOP_SYNTHETIC_31_PREFIX_FAILURE_STATUS')
    wrong=dict(obs['G0']);wrong[keys[0]]=7
    blocked('wrong whole G0 tau',lambda:analysis_result(15,current,wrong,order,indices,analysis_module(),
            root/'NOT_ACCEPTED_GATE.json'),'STOP_SECTION7_G0_TAU_79872_MISMATCH')
    # Real guard wrapper in public_pipeline validates H20 with v3 on Windows. For the full
    # population fixture, this binding represents normalized (synthetic) H20 data, not a full native replay.
    # Retain the matching H15 result for every key and attach first-success at 16 only to synthetic late recoveries.
    def intake(h):
        if h==15:return current
        wide={a:{k:(16 if a=='G2a' and k[:2] not in missing and v is None else v)
                 for k,v in ob.items()} for a,ob in obs.items()}
        from h20_common import common_tau
        for a in obs:common_tau(obs[a],wide[a])
        return wide,enc,ceil,roster_items
    model=run_pipeline(root,order,indices,intake,obs['G0'])
    verify(model['h15_gate']=='EXPANSION_REQUIRED_FOR_BOTH_ARMS','STOP_SYNTHETIC_H20_BRANCH')
    receipt(OUT/'ANALYSIS_CONNECTION_AUDIT.json',dict(status='PASS',scope='synthetic population, real frozen core; native v3 H20 verified separately',
      per_arm_units=79872,normalized_31_prefix_missing_retained_per_arm=78,negative_tests=check_names,**model,
      h20_row_normalization_for_1664_synthetic_cells='Not exercised as a full raw Windows workload; public G0 v3 guards exercised in separate audit',
      production_executed=False))
if __name__=='__main__':fixture()
