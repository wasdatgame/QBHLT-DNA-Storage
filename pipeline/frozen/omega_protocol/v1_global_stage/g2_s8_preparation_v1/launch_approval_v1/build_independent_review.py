
"""Package completed G2CONFIRM1 results. This script never invokes scientific code."""
import argparse
import csv
import hashlib
import json
from fractions import Fraction
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

BASE = Path(__file__).resolve().parents[1]
STATE = BASE / 'live_state'
FIXED = 'a0637b219e920c456df518cacbf9cf346972d784e0396259aca40785db74dc61'
PLAN = '8b04e2e08492426a8f97468c9b7a13aecd176764506bb7ccd7f5d589db7c4d00'
ARMS = ('G0', 'G2a')
CELLS = [f'{a}/r{r:02d}_t{t:02d}' for a in ARMS for r in range(1,65) for t in range(1,14)]
MAX = 25_000_000

def need(ok, message):
    if not ok:
        raise RuntimeError(message)

def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def read(path):
    return json.loads(path.read_bytes())

def objsha(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',',':')).encode()).hexdigest()

def write(path, obj):
    with path.open('x', encoding='utf8') as stream:
        json.dump(obj, stream, ensure_ascii=False, indent=2)
        stream.write('\n')

def ref(path, expected=None):
    need(path.resolve(strict=True) == path and path.is_file() and not path.stat().st_file_attributes & 0x1400, f'Invalid input {path}')
    actual = sha(path)
    need(expected is None or actual == expected, f'Source digest mismatch {path}')
    return dict(source=str(path), bytes=path.stat().st_size, sha256=actual)

def zip_verified(path, members, metadata):
    records = {name: info for name, info in members}
    need(len(records) == len(members), 'Repeated ZIP member')
    with ZipFile(path, 'x', ZIP_DEFLATED, compresslevel=6) as out:
        for name, info in records.items():
            out.write(info['source'], name)
        out.writestr('FILE_MANIFEST.json', json.dumps(metadata | {'members': records}, ensure_ascii=False, indent=2))
    with ZipFile(path) as zipped:
        files = zipped.infolist()
        need(len(files) == len(records)+1 and set(zipped.namelist()) == set(records) | {'FILE_MANIFEST.json'}, 'ZIP roster mismatch')
        for name, info in records.items():
            with zipped.open(name) as stream:
                need(hashlib.file_digest(stream, 'sha256').hexdigest() == info['sha256'], f'ZIP source mismatch {name}')
        need(json.loads(zipped.read('FILE_MANIFEST.json')) == metadata | {'members': records}, 'ZIP manifest mismatch')
    return ref(path)

def cell_outputs(horizon, key, item):
    label = f'H{horizon}/{key}'
    arm, cell = key.split('/')
    output = BASE / 'm' / label
    need(Path(item['archive']) == output/'review/raw.tar.xz' and (output/'review/raw.tar.xz').is_file(), f'Archive binding {label}')
    files = list((STATE/'tasks'/label).glob('a*/COMMITTED.json'))
    need(len(files) == 1, f'Receipt uniqueness {label}')
    finished = files[0]
    anchor = STATE/'anchors'/f'H{horizon}'/f'{arm}_{cell}.json'
    intact = ref(finished, read(anchor)['sha256'])
    c = read(finished)
    need(c['key'] == key and c['h'] == horizon and c['empty'] is True and objsha(c) == item['receipt_sha256'] and c['files']['review/raw.tar.xz'] == item['sha256'], f'Wrong receipt {label}')
    names = ['fallback/fallback_per_trial.csv']
    if horizon == 15:
        names += ['local/decode_results_all.csv', 'clustered/summary_all.csv']
        if cell.endswith('_t01'):
            names += ['ceiling/ceiling.csv']
    return (label, [(f'{label}/{n}', ref(output/n,c['files'][n])) for n in names] +
                  [(f'{label}/COMMITTED.json', intact), (f'{label}/ANCHOR.json', ref(anchor))])

def csvout(p, fields, rows):
    with p.open('x', encoding='utf8', newline='') as stream:
        out = csv.DictWriter(stream, fieldnames=fields)
        out.writeheader()
        out.writerows(rows)

def point(v):
    return Fraction(v['numerator'], v['denominator']) if isinstance(v, dict) else None

def results(out, result):
    arms = result['arms']
    curves = result['recovery_curves']
    n = 79_872
    h_max = result['H_final']
    same = []
    costs = {}
    for a in ARMS:
        c = curves[a]
        need([p['H'] for p in c] == list(range(0, h_max+1, 1000)) and all(p['units'] == n for p in c), 'Frozen curve grid mismatch')
        k = 5000*n
        costs[a] = {0: Fraction(5000)}
        for p in c[:-1]:
            k += 1000*(n-p['recovered'])
            costs[a][p['H']+1000] = Fraction(k,n)
        h = arms[a]['H090']
        if h is not None:
            need(costs[a][h] == point(arms[a]['E_read']), 'Published expected reads mismatch')
    for h in costs['G0']:
        x,y = (costs[a][h] for a in ARMS)
        d = y-x
        same.append(dict(H=h,E_G0=float(x),E_G2a=float(y),delta=float(d),delta_numerator=d.numerator,delta_denominator=d.denominator))
    csvout(out/'SAME_H_EXPECTED_READS.csv',list(same[0]),same)
    flat = [dict(arm=a, **p) for a in ARMS for p in curves[a]]
    csvout(out/'RECOVERY_CURVES.csv', ['arm','H','recovered','units','P'],flat)
    family = [dict(family=r['family'],arm=a,**v) for r in result['family_diagnostics'] for a in ARMS for v in r['curves'][a]]
    csvout(out/'FAMILY_CURVES.csv',['family','arm','H','recovered','units','P'],family)
    loss = result['paired_recoverability_losses']
    csvout(out/'G0_ONLY_RECOVERIES.csv',['family','prefix','barcode','trial','G0_tau','G2a_tau'],loss)
    boot=result['bootstrap']
    if boot is not None:
        reps=boot['replicates']
        need([r['replicate'] for r in reps] == list(range(1,10001)), 'Bootstrap transcript length')
        def display(v):
            return v['read'] if isinstance(v,dict) else v
        csvout(out/'BOOTSTRAP_REPLICATES.csv',['replicate','E_G0','E_G2a','delta'],
               (dict(replicate=r['replicate'],**{key:display(r[key]) for key in ('E_G0','E_G2a','delta')}) for r in reps))
    hg,h2=(arms[a]['H090'] for a in ARMS)
    boundary=None
    if hg is not None and h2 is not None:
        common=costs['G2a'][hg]-costs['G0'][hg]
        shift=costs['G2a'][h2]-costs['G2a'][hg]
        total=costs['G2a'][h2]-costs['G0'][hg]
        published=result.get('delta_confirmation')
        need(common+shift==total and (published is None or total==point(published)), 'Point decomposition mismatch')
        boundary=dict(reference_H=hg,candidate_H=h2,total_read_difference=float(total),
                      equal_H_read_difference=float(common),H090_shift_effect_read=float(shift))
    write(out/'FINAL_REPORT.json', dict(area='G2CONFIRM1', gate=result['gate'], H_final=h_max, arms=arms,
          delta_confirmation=result.get('delta_confirmation'), bootstrap_summary=None if boot is None else
          {k:v for k,v in boot.items() if k != 'replicates'}, bootstrap_repeats=None if boot is None else len(boot['replicates']),
          new_encoding_loss=result['new_encoding_loss'],new_ceiling_loss=result['new_ceiling_loss'],
          g0_only_recovered_units=len(loss),boundary=boundary))

def main():
    freeze_path=BASE/'CONFIRM_PRODUCTION_FREEZE.json'
    ref(freeze_path,FIXED)
    freeze=read(freeze_path)
    done_path=STATE/'ANALYSIS_COMPLETE.json'
    result_path=STATE/'ANALYSIS.json'
    index_path=STATE/'INDEPENDENT_REVIEW_INDEX.json'
    done, result, index=map(read,(done_path,result_path,index_path))
    ref(result_path,done['sha256'])
    need(index['retained_originals'] is True and index['analysis_sha256']==done['sha256'] and index['plan']==done['plan']==PLAN and
         index['paired_audit']==done['paired_audit'], 'Final index not linked')
    horizon=result['H_final']//1000
    phases=sorted({15,horizon})
    need(horizon in (15,20) and set(done['paired_audit'])=={str(h) for h in phases}, 'Final horizon mismatch')
    for h in phases:
        p=STATE/'phase'/f'PAIRING_H{h}.json'
        ref(p,done['paired_audit'][str(h)])
        need(read(p)['status']=='PASS','Pairing gate missing')
    selected={(r['phase'],r['key']):r for r in index['items']}
    need(len(selected)==len(index['items']) and set(selected)=={(h,k) for h in phases for k in CELLS}, 'Incomplete or duplicate cells')
    path=BASE/'independent_review_01'
    path.mkdir(exist_ok=False)
    raw=path/'minimal_raw'
    raw.mkdir()
    parts=[]
    labels=[]
    members=[]
    predicted=0
    def finish():
        if not labels:
            return
        dest=raw/f'G2CONFIRM1_MINIMAL_RAW_{len(parts)+1:02d}.zip'
        p=zip_verified(dest,members,dict(cells=labels))
        need(p['bytes'] <= MAX,'Part larger than 25 MB')
        parts.append(p | dict(cells=len(labels),first=labels[0],last=labels[-1]))
    for h in phases:
        for key in CELLS:
            label, cell=cell_outputs(h,key,selected[h,key])
            upper=sum(v['bytes'] + 2048 for _,v in cell)
            if predicted+upper>24_000_000 and labels:
                finish()
                labels,members,predicted=[],[],0
            labels.append(label)
            members.extend(cell)
            predicted+=upper
    finish()
    need(sum(v['cells'] for v in parts)==len(selected), 'Package cell count')
    write(path/'MINIMAL_RAW_INDEX.json',dict(phase_counts={f'H{h}':len(CELLS) for h in phases},
          unique_cells=len(CELLS),ceilings_in_H15=128,parts=parts))
    results(path,result)
    core=[]
    def add(label,p,expected=None):
        core.append((label,ref(p,expected)))
    for p in (done_path,result_path,index_path,STATE/'ANALYSIS_INTENT.json'):
        add(f'production/{p.name}',p)
    for p in sorted((STATE/'phase').glob('*.json')):
        add(f'production/phase/{p.name}',p)
    for name in ('TEAM_EXECUTION_APPROVAL_RECEIPT.json','TEAM_AUTHORIZATION_MESSAGE_EXCERPT.json','LAUNCH_PROCESS.json',
                 'G2_확인실험_S8_사전검수_판정문_2026-11-27.md','controller.stdout.log','controller.stderr.log'):
        p=BASE/'launch_approval_v1'/name
        add(f'approval/{name}',p,'dad028f623cd09482900434a2f6d48f1cca9b4d1af038713d670950d062c7de8' if name.endswith('.md') else None)
    approval_root=BASE/'launch_approval_v1'
    for folder,names in {
        'launch_stop_01':('STOP_LAUNCH_RECORD.json','STOP_LAUNCH_RECORD.sha256','WINDOWS_REPARSE_FIXTURE.json','reproduce_path_resolution_race.py'),
        'manual_recovery_01':('MANUAL_RECOVERY_AUTHORIZATION.json','MANUAL_RECOVERY_ACTIONS.json','PRESERVE_EMPTY_ATTEMPTS_INTENT.json',
                              'LAUNCH_PROCESS.json','controller.stderr.log','controller.stdout.log','run_with_path_observer.py'),
    }.items():
        for name in names:
            path_source=approval_root/folder/name
            if path_source.is_file():
                add(f'approval/{folder}/{name}',path_source)
    runtime_log=ref(STATE/'events.jsonl')
    write(path/'EXECUTION_LOG_REFERENCE.json',dict(events=runtime_log,production_attempts_included=len(selected),
          science_archives_stay_local=True))
    add('frozen/CONFIRM_PRODUCTION_FREEZE.json',freeze_path,FIXED)
    for group in ('implementation','files'):
        for x in freeze[group]:
            p=Path(x['path']); add(f'frozen/{group}/{p.name}',p,x['sha256'])
    for x in [*freeze['frozen_analysis']['code'],*freeze['frozen_analysis']['frozen_inputs'].values()]:
        p=Path(x['path'])
        label='nine_originals/'+p.name if p.parent.name=='nine_originals' else p.name
        add(f'frozen/analysis/{label}',p,x['sha256'])
    bootstrap_info=BASE.parent/'g2_definition_lock_windows_preflight_2026_11_24_attempt02/CONFIRM_BOOTSTRAP_INDICES.json'
    add('frozen/analysis/CONFIRM_BOOTSTRAP_INDICES.json',bootstrap_info,'bb3cef26733926a95ef169d112ff7de18c31e337e0d4b59a5451af7fcbedac04')
    parent=freeze['section7_parent']
    add('frozen/SECTION7_PARENT_FREEZE.json',Path(parent['path']),parent['sha256'])
    for nm in ('section7_normalize_v3.py','h20_common.py'):
        p=BASE.parent/'g2_s7_final_review_v1'/nm
        info=read(Path(parent['path']))['unchanged_frozen']
        declared=[x['sha256'] for x in info.values() if Path(x['path']) == p]
        need(len(declared)==1,'Missing normalization freeze '+nm)
        add('frozen/normalization/'+nm,p,declared[0])
    rules=BASE.parent/'g2_design_score_2026_11_24_v2/input_packet/G2_RULES_v1_0_IMMUTABLE.md'
    add('frozen/'+rules.name,rules,'2c4ce220f6b8a8ab13ec567ff297707b92e52f162248571fa3e8b1c3ade4ff4f')
    for p in sorted(path.iterdir()):
        if p.is_file():
            add('review/'+p.name,p)
    packet=zip_verified(path/'G2CONFIRM1_REVIEW_CORE.zip',core,dict(area='G2CONFIRM1',plan=PLAN))
    write(path/'PACKAGE_COMPLETE.json',dict(status='READY_FOR_INDEPENDENT_SECTION8_REVIEW',core=packet,
          minimal_parts=parts,report=ref(path/'FINAL_REPORT.json'),analysis_complete=ref(done_path),
          retained_full_cell_archive_count=len(selected)))
    with (path/'SHA256SUMS.txt').open('x',encoding='ascii') as stream:
        for p in [packet,*parts,ref(path/'MINIMAL_RAW_INDEX.json'),ref(path/'PACKAGE_COMPLETE.json')]:
            src=Path(p['source']).relative_to(path).as_posix()
            stream.write(f"{p['sha256']}  {src}\n")
    print(str(path/'PACKAGE_COMPLETE.json'))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.parse_args()
    main()

