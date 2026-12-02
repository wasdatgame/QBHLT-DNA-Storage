"""Create an encoding-only review set from verified §8 receipts."""
from concurrent.futures import ThreadPoolExecutor
from difflib import unified_diff
import zipfile
from confirm_common import *

def package(target, files):
    from hashlib import file_digest
    rows=[]
    for member,path,item in files:
        need(member not in {r['member'] for r in rows},'STOP_S8_REVIEW_DUPLICATE_MEMBER',member)
        rows.append(dict(member=member,**proof(path,item)))
    with zipfile.ZipFile(target,'x',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for r in rows:z.write(r['path'],r['member'])
        z.writestr('FILE_MANIFEST.json',json.dumps(rows,ensure_ascii=False,indent=2).encode())
    need(target.stat().st_size<=25_000_000,'STOP_S8_REVIEW_PART_SIZE',target)
    with zipfile.ZipFile(target) as z:
        need(len(z.namelist())==len(rows)+1 and set(z.namelist())=={r['member'] for r in rows}|{'FILE_MANIFEST.json'},
             'STOP_S8_REVIEW_MEMBERS',target)
        for r in rows:
            with z.open(r['member']) as src:
                need(file_digest(src,'sha256').hexdigest()==r['sha256'],'STOP_S8_REVIEW_ROUNDTRIP',r['member'])
    return proof(target)|{'members':len(rows)}

def one_family(folder,r,pairs):
    files=[]
    for job,o,receipt in pairs:
        k=f"r{r:02d}/{job['prefix']}"
        path=Path(receipt['path'])
        x=load(path)
        files.append((k+'/COMPLETE.json',path,receipt['sha256']))
        root=path.parent/x['attempt']/'payload'
        for arm in ('G0','G2a'):
            if o[arm]['status']=='COMPLETE':
                for name in ('H','oligo'):
                    ref=o[arm][name]
                    files.append((f'{k}/{arm}/'+Path(ref['path']).name,ref['path'],ref['sha256']))
                names=('encode_COMMAND.json','encode_EXIT.json','encode.stderr','degrees.stdout')
                sub=arm+'/'
                for name in names:files.append((f'{k}/{arm}/{name}',root/arm/name,x['payload'][sub+name]['sha256']))
            else:
                for rel,ref in x['payload'].items():
                    if rel.startswith(arm+'/'):
                        files.append((k+'/failed/'+rel,root/rel,ref['sha256']))
    return package(folder/f'CONFIRM_ENCODING_R{r:02d}.zip',files)|{'pair_keys':len(pairs),'family':r}

def main():
    from bind_confirmation import collect
    p=production()
    freeze=load(HERE/'CONFIRM_PRODUCTION_FREEZE.json')
    need(load(HERE/'STATIC_CONTROLLER_VALIDATION.json')['status']=='PASS' and not (HERE/'m').exists()
         and not (HERE/'live_state').exists(),'STOP_S8_UNEXPECTED_PERFORMANCE_OUTPUT')
    pairs=collect()
    out=HERE/'review'
    out.mkdir(exist_ok=False)
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures=[executor.submit(one_family,out,r,[x for (family,_),x in pairs.items() if family==r]) for r in range(1,65)]
        records=[j.result() for j in futures]
    need(sum(x['pair_keys'] for x in records)==2048,'STOP_S8_REVIEW_PAIR_COUNT')
    p.immutable(HERE/'ENCODING_REVIEW_INDEX.json',dict(status='PASS',pairs=2048,cells_encoded_per_arm=2048,
                archives=records,native_confirm_performance_started=False,total_zip_bytes=sum(x['bytes'] for x in records)))
    changes=HERE/'CONTROLLER_DELTA.diff'
    with changes.open('x',encoding='utf8',newline='\n') as f:
        for base,version in (('production.py','production_confirm.py'),('paired_audit.py','paired_audit_confirm.py')):
            a=(P/base).read_text(encoding='utf-8-sig').splitlines(keepends=True)
            b=(HERE/version).read_text(encoding='utf-8-sig').splitlines(keepends=True)
            f.writelines(unified_diff(a,b,fromfile='section7/'+base,tofile='section8/'+version))
    core=[]
    def add(member,path,h=None):core.append((member,path,h))
    for item in freeze['implementation']+freeze['files']:
        add('new/'+Path(item['path']).name,item['path'],item['sha256'])
    for name in ('CONTROLLER_DELTA.diff','STATIC_CONTROLLER_VALIDATION.json','SEED_VERIFICATION.json',
                 'ENCODING_REVIEW_INDEX.json','CAPACITY_AND_TIME_PLAN.json','FOCUSED_CONTROLLER_TESTS.json','PREPARATION_REPORT.md'):
        if ('new/'+name) not in {x[0] for x in core}:add('new/'+name,HERE/name)
    for path in (HERE/'CONFIRM_PRODUCTION_FREEZE.json',Path(__file__)):
        add('new/'+path.name,path)
    for item in freeze['frozen_analysis']['frozen_inputs'].values():
        add('frozen/'+Path(item['path']).name,item['path'],item['sha256'])
    for item in freeze['frozen_analysis']['code'][:2]:
        add('frozen/'+Path(item['path']).name,item['path'],item['sha256'])
    add('frozen/CONFIRM_ANALYSIS_PREPARATION_FREEZE.json',PREP,
        'afc0407cc0200ccf8291736c2ceeda8e9b038825ce2eca63310a7192ea52bee2')
    add('frozen/CONFIRM_BOOTSTRAP_INDICES.json',A/'CONFIRM_BOOTSTRAP_INDICES.json',
        'bb3cef26733926a95ef169d112ff7de18c31e337e0d4b59a5451af7fcbedac04')
    add('frozen/G2_RULES_v1_0_IMMUTABLE.md',RULE,'2c4ce220f6b8a8ab13ec567ff297707b92e52f162248571fa3e8b1c3ade4ff4f')
    add('section7/SECTION7_CLOSURE.json',CLOSURE,CORE_SHA)
    v=load(CLOSURE)['verdict']
    add('section7/CLAUDE_VERDICT.md',v['path'],v['sha256'])
    add('section7/PARENT_CONTROLLER_FREEZE.json',freeze['section7_parent']['path'],freeze['section7_parent']['sha256'])
    unique={inp['path']:inp for job,_,_ in pairs.values() for inp in job['sources']}
    need(len(unique)==96,'STOP_S8_SOURCE_COUNT')
    for path,item in sorted(unique.items()):
        add('sources/'+Path(path).name,path,item['sha256'])
    packet=package(out/'00_CONFIRM_SEEDS_AND_CONTROLLER_REVIEW.zip',core)
    p.immutable(HERE/'PREPARATION_COMPLETE.json',dict(status='READY_FOR_INDEPENDENT_SECTION8_PRELAUNCH_REVIEW',
        performance_state='LAUNCH_BLOCKED',core=packet,encoding_index=proof(HERE/'ENCODING_REVIEW_INDEX.json'),
        freeze=proof(HERE/'CONFIRM_PRODUCTION_FREEZE.json'),archives=records))
    print(json.dumps(packet,ensure_ascii=False),flush=True)

if __name__=='__main__':
    main()

