"""Seal only the Controller delta and its audit evidence."""
from pathlib import Path
from datetime import datetime, timedelta, timezone
from difflib import unified_diff
import argparse
import hashlib
import zipfile
import production as p

HERE=p.HERE
V1=p.G/'g2_s7_production_v1'
SOURCES=('production.py','frozen_inputs.py','dispatch.py','capacity.py','paired_audit.py')
AUDITOR_SHA='6f074579ec2eb7043e18f9cc28bdbe80f267f8aae7473fcfd4b609fabc9cf6da'
V1_FREEZE='23871bd5cb9c3dce35cf43bb1bfab07d08549a1dfd39747dcc2efee40fe5d82a'
MATRIX_SHA='c19c0320f5bba03b928d77849f44a2488c3a05ad529e9e4cf5b6dc669c3bbb5d'

def ref(path,expected=None):
    path=Path(path)
    if expected:p.bind(path,expected)
    return {'path':str(path),'sha256':p.digest(path),'bytes':path.stat().st_size}

def write(path,text):
    with path.open('x',encoding='utf8',newline='\n') as output:output.write(text)

def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('auditor',type=Path)
    cli.add_argument('--related-process-count',type=int,required=True)
    args=cli.parse_args()
    p.need(args.related_process_count==0,'STOP_RELATED_PROCESS_STILL_ACTIVE')
    delta=HERE/'PAIRING_DELTA_REGRESSION.json'
    smoke=HERE/'LAUNCH_BOUNDARY_AND_TREE_SMOKE.json'
    tests=p.read(delta)
    p.need(tests['status']=='PASS' and p.read(smoke)['status']=='PASS' and len(tests['cases'])==10
           and all(v['status']=='PASS' for v in tests['cases'].values()),'STOP_DELTA_TEST_INCOMPLETE')
    p.need(not (HERE/'live_state').exists() and not (p.PRE/'m').exists(),'STOP_UNAPPROVED_OUTPUT_EXISTS')
    original=ref(V1/'PRODUCTION_CONTROLLER_FREEZE.json',V1_FREEZE)
    review=ref(args.auditor,AUDITOR_SHA)
    legacy=ref(V1/'HELDOUT_REGRESSION_BINDING.json','20d72c6963c2ecb119160b50f1e616f94a7c296bf3dd8efbda8f32beb59430f0')
    matrix=ref(p.OLD/'REGRESSION_MATRIX.json',MATRIX_SHA)
    scheduler=ref(V1/'PRODUCTION_SCHEDULER_REGRESSION.json','35fb87c5a4864269a634a2fb382f185f05664eaa670915253053b3f2cefc5e28')
    records=p.read(matrix['path'])
    incident_cases={x['HELDOUT_incident']:x for x in records['cases'] if x.get('HELDOUT_incident')}
    prev=p.read(legacy['path'])
    disks={d['HELDOUT_incident'] for d in prev['disk_failures']}
    p.need(len(disks)==7 and set(incident_cases)-disks=={'v8.2 RAM'} and
           records['historical_incidents']==len(incident_cases)==8,'STOP_HISTORICAL_INCIDENT_LINK')
    ram=p.read(scheduler['path'])['tests']['ram']
    p.need(ram['recovered_after_two_idle_checks'] is True and
           ram['sustained_low_ram_result'].startswith('STOP_PARALLEL_RAM_HEADROOM'),
           'STOP_MISSING_PREVIOUS_RAM_EVIDENCE')
    incidents=HERE/'HISTORICAL_INCIDENT_BINDING_DELTA.json'
    p.immutable(incidents,{'scope':'Previously collected operations-only evidence; no HELDOUT access in this delta',
            'prior_matrix':matrix,'original_seven_disk_binding':legacy,'production_scheduler_evidence':scheduler,
            'historical_incident_count':8,'disk_count':7,'ram_count':1,
            'disk_ids':sorted(disks),
            'eighth_incident':incident_cases['v8.2 RAM'],
            'previous_production_ram_test':ram,'new_incident_trial_in_delta':False,
            'interpretation':'All eight incidents linked by type. Existing evidence states tested behavior; no new historical replay or new historical PASS.'})
    before_actual={'production.py':'c47f02c8913cf5c541d0368c5eebab7153feaa9b666feb4a775adb3054d29c88',
                   'frozen_inputs.py':'0825d2c05b2afed2359b1523fbcd1abd20a939141f5d5de699352f185bc0bfa5',
                   'dispatch.py':'6be85d3878c595baa2763c2d2b09d4a37c74c4c678c63857ce90e7e52bde9734',
                   'capacity.py':'4b8ca57b9326f9c33a82e5144027b66646f59f6eabc847413a11fdb2ee3e559e'}
    modifications={}
    lines=[]
    for name in SOURCES:
        before=V1/name
        after=HERE/name
        modifications[name]={'before':ref(before,before_actual[name]) if name in before_actual else None,'after':ref(after)}
        if before.is_file() and p.digest(before)==p.digest(after):
            continue
        lhs=before.read_text(encoding='utf-8-sig').splitlines(keepends=True) if before.is_file() else []
        rhs=after.read_text(encoding='utf-8-sig').splitlines(keepends=True)
        lines.extend(unified_diff(lhs,rhs,fromfile='v1/'+name if lhs else '/dev/null',tofile='v2/'+name))
    patch=HERE/'CONTROLLER_DELTA.diff'
    write(patch,''.join(lines))
    pinned={
        'command_ledger':ref(p.PRE/'CELL_COMMANDS_1664.jsonl','7d743c769c5e54d669cdcb2f87a780fd335fd1d413cceb5293652f2db0de1666'),
        'rules':ref(p.RULES,'2c4ce220f6b8a8ab13ec567ff297707b92e52f162248571fa3e8b1c3ade4ff4f'),
        'bootstrap_metadata':ref(p.P/'TUNING_BOOTSTRAP_INDICES.json',p.BOOT_META_SHA),
        'bootstrap_indices':ref(p.read(p.P/'TUNING_BOOTSTRAP_INDICES.json')['path'],p.BOOT_ROWS_SHA),
        'analysis':ref(p.P/'section7_analysis.py',p.ANALYSIS_SHA),
        'normalization_v3':ref(p.FINAL/'section7_normalize_v3.py','874a331ff8d8bd20db5e7bf278f48916f4ca92201aa0b88822802944f16f35be'),
        'h20_check':ref(p.FINAL/'h20_common.py','d5690d6d83060596524347ffa5bbc7c46c6055a7ad0277945050d312cb9828df'),
        'deviation':ref(p.PRE/'PROTOCOL_DEVIATION_DECISION_FINAL.json','c7efca10ef183cc00982e74fe7daedca8046292f02cce43e066a3fd6d0568152'),
        'command_and_input_freeze':ref(p.PRE/'COMMAND_AND_INPUT_FREEZE.json','e67323491d3a28c66205610e3327703c57c4fec30c174c23315b866353aa6ef8'),
    }
    freeze=HERE/'PRODUCTION_CONTROLLER_FREEZE.json'
    p.immutable(freeze,{'status':'READY_FOR_DELTA_INDEPENDENT_AUDIT','launch_gate':'LAUNCH_BLOCKED','parent_freeze':original,
                'baseline_independent_audit':review,'source_diff':ref(patch),'files':modifications,'unchanged_frozen':pinned,
                'actual_loaded_dependencies':tests['checks']['imports']['modules'],'windows_job_tree_smoke':ref(smoke),
                'changes_tested':ref(delta),'incident_links':ref(incidents),'manual_recovery':ref(HERE/'MANUAL_PREVIOUS_CHILD_RECOVERY.md'),
                'production_approval_created':False})
    status=HERE/'FINAL_CONTROLLER_DELTA_STATUS.json'
    p.immutable(status,{'status':'READY_FOR_DELTA_INDEPENDENT_AUDIT','launch_gate':'LAUNCH_BLOCKED',
        'at_kst':datetime.now(timezone(timedelta(hours=9))).isoformat(timespec='seconds'),
        'freeze':ref(freeze),'additional_regression_pass':12,'related_process_count':args.related_process_count,
        'no_full_tuning_or_heldout_access':True,
        'not_verified':['Actual paired results for full TUNING and native H20 at full scale are pending authorized production.',
                        'Abrupt power-loss manual reconciliation is documented; no automated override was added or tested.',
                        'Prior upper bounds for production wall-clock duration and disk allocation remain unverified.']})
    names=['production.py','frozen_inputs.py','dispatch.py','paired_audit.py','delta_fixture.py','boundary_smoke.py',
           'build_delta_package.py','CONTROLLER_DELTA.diff','PRODUCTION_CONTROLLER_FREEZE.json','FINAL_CONTROLLER_DELTA_STATUS.json',
           'PAIRING_DELTA_REGRESSION.json','LAUNCH_BOUNDARY_AND_TREE_SMOKE.json','FIRST_FIXTURE_FINDING.txt',
           'HISTORICAL_INCIDENT_BINDING_DELTA.json','MANUAL_PREVIOUS_CHILD_RECOVERY.md','DELTA_AUDIT_README.md']
    members={name:HERE/name for name in names}
    members['prior/CLAUDE_INDEPENDENT_AUDIT.md']=args.auditor
    members['prior/HISTORICAL_REGRESSION_MATRIX.json']=Path(matrix['path'])
    members['prior/ORIGINAL_DISK_BINDING.json']=Path(legacy['path'])
    members['prior/PRODUCTION_SCHEDULER_REGRESSION.json']=Path(scheduler['path'])
    data='\n'.join(f'{p.digest(path)}  {name}' for name,path in sorted(members.items()))+'\n'
    zip_path=HERE/'SECTION7_PRODUCTION_CONTROLLER_DELTA_REVIEW.zip'
    with zipfile.ZipFile(zip_path,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=8) as z:
        for name,path in members.items():z.write(path,name)
        z.writestr('SHA256SUMS.txt',data)
    with zipfile.ZipFile(zip_path) as z:
        p.need(z.testzip() is None and set(z.namelist())==set(members)|{'SHA256SUMS.txt'},'STOP_ZIP_MEMBERS')
        for name,path in members.items():
            p.need(hashlib.sha256(z.read(name)).hexdigest()==p.digest(path),'STOP_ZIP_MEMBER_SHA',name)
    write(HERE/'SHA256SUMS.txt',data+f'{p.digest(zip_path)}  {zip_path.name}\n')
    print(ref(zip_path))
    print(ref(freeze))

if __name__=='__main__':
    main()

