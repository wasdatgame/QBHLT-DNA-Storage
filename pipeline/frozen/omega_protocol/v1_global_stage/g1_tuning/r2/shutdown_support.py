"""Hash-bound, one-incident shutdown recovery checks; no scientific computation."""
from protection import *
import subprocess,base64,xml.etree.ElementTree as ET

def current_process_check(old_identities):
    script="$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); @(Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'python|encoder|decoder|^bash\\.exe$|qblt' } | Select-Object ProcessId,ParentProcessId,CreationDate,Name,CommandLine) | ConvertTo-Json -Compress -Depth 4"
    command=[str(Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'),'-NoProfile','-NonInteractive','-EncodedCommand',base64.b64encode(script.encode('utf-16-le')).decode()]
    result=subprocess.run(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=60)
    need(result.returncode==0,'STOP_CURRENT_PROCESS_QUERY_FAILED')
    raw=result.stdout.decode('utf-8-sig').strip();processes=json.loads(raw) if raw else []
    if isinstance(processes,dict):processes=[processes]
    need(not [p for p in processes if p['ProcessId']!=os.getpid()],'STOP_OTHER_SCIENTIFIC_PROCESS')
    # Absence is supporting evidence, not a fabricated normal termination.
    sys.path.insert(0,str(P));from windows_job_control_v8 import process_state
    observations=[process_state(x) for x in old_identities]
    for obs in observations:
        need(obs['state']!='ALIVE','STOP_OLD_PROCESS_ACTIVE')
        if obs['state']=='UNKNOWN':
            o=obs.get('observation',{});need(o.get('winerror')==87,'STOP_OLD_PROCESS_QUERY_AMBIGUOUS')
    return {'processes':processes,'old_process_observations':observations,'normal_exit_proven':False}

def validate_shutdown_record(path,pending,history):
    record=read(safe(path));need(record['status']=='PASS' and record['authorization']=='USER_WINDOWS_SHUTDOWN_RECOVERY','STOP_SHUTDOWN_BINDING')
    for n,h in record['evidence_hashes'].items():need(sha(safe(n))==h,'STOP_SHUTDOWN_EVIDENCE_HASH')
    snapshot=Path(record['event_snapshot']);before=snapshot.read_bytes();current=(R/'RUN_EVENTS.jsonl').read_bytes()
    need(before.endswith(b'\n') and current.startswith(before),'STOP_PRE_SHUTDOWN_EVENTS_CHANGED')
    proof=read(record['no_write_proof']);need(proof['status']=='NO_LONGER_CAPABLE_OF_WRITE' and proof['normal_exit_proven'] is False,'STOP_NO_WRITE_PROOF')
    ns={'w':'http://schemas.microsoft.com/win/2004/08/events/event'};power=[]
    for x in read(proof['windows_events']):
        root=ET.fromstring(x['Xml']);data={e.get('Name'):e.text for e in root.findall('.//w:EventData/w:Data',ns)}
        power.append((x['Id'],x['TimeCreated'],data))
    shutdown=[x for x in power if x[0]==42 and x[2].get('TargetState')=='6' and x[2].get('EffectiveState')=='5']
    boot=[x for x in power if x[0]==27 and x[2].get('BootType')=='1']
    need(len(shutdown)==len(boot)==1 and shutdown[0][1]<boot[0][1],'STOP_SHUTDOWN_SEQUENCE_UNPROVEN')
    expected={(x['identity']['pid'],x['identity']['creation_filetime']):x for x in proof['children']}
    need(len(expected)==4 and set(pending)<=set(expected),'STOP_UNREVIEWED_PENDING_CHILD')
    need(all(x['at']<shutdown[0][1] for x in expected.values()),'STOP_CHILD_CREATED_AFTER_SHUTDOWN')
    for key,x in pending.items():need(x==expected[key],'STOP_CHILD_REGISTRATION_CHANGED')
    observations=current_process_check([proof['controller_identity']]+[x['identity'] for x in proof['children']])
    for x in record['measurement_map']:
        need(x['role']=='RSD_G1_B' and x['r']==8 and x['t'] in (2,3,4,5),'STOP_UNAPPROVED_UNIT_MAPPING')
        need(Path(x['selected'])==Path(x['original']).with_name(Path(x['original']).name+'_s1'),'STOP_ATTEMPT_MAPPING')
    need(len(record['measurement_map'])==4,'STOP_MAPPING_COUNT')
    return record,observations

def finish_batch_preserving(controller,n,timings,preserved,root):
    # Called only after the frozen scheduler has joined every worker. Retention
    # changes storage cleanup only; frozen batch hashing and Gate run unchanged.
    roots=tuple(Path(x) for x in preserved);original_unlink=Path.unlink;retained=[]
    def unlink(path,*args,**kwargs):
        p=Path(path)
        if any(p.is_relative_to(unit) for unit in roots):
            unit=next(unit for unit in roots if p.is_relative_to(unit));rel=p.relative_to(unit)
            need(len(rel.parts)>=4 and rel.parts[0]=='samples' and p.suffix=='.txt','STOP_UNEXPECTED_PRESERVED_DELETE')
            retained.append({'path':str(p),'sha256':sha(p),'actual_action':'RETAINED_ORIGINAL_INPUT'})
            return None
        return original_unlink(path,*args,**kwargs)
    Path.unlink=unlink
    try:controller.finish_batch(n,timings)
    finally:Path.unlink=original_unlink
    write(Path(root)/f'batch_gates/retention{n:02}.json',{'status':'PASS','batch':n,'retained':retained,'frozen_cleanup_log_interpretation':'Rows list frozen-policy replayable cleanup candidates. Entries in this retention record were deliberately NOT deleted under user preservation authorization.','gate_sha256':sha(Path(root)/f'batch_gates/batch{n:02}.json')})
