"""Read-only operational status. Never opens scientific result files."""
from protection import *
import subprocess
def main():
    p=R/'RUN_EVENTS.jsonl'
    if not p.exists():print(json.dumps({'phase':'PREPARATION','completed':0,'total':4096,'STOP':False,'controller':'NOT_STARTED'}));return
    lines=p.read_bytes().splitlines(keepends=True);rows=[]
    for line in lines:
        if not line.endswith(b'\n'):break
        rows.append(json.loads(line))
    last=rows[-1] if rows else {};state=read(R/'RUN_STATE.json') if (R/'RUN_STATE.json').exists() else {}
    pid=state.get('pid');observed='UNVERIFIED';identity=False;command=False
    if pid:
        import native_adapter
        from windows_job_control_v8 import process_state
        probe=process_state(state.get('creation_identity'));observed=probe['state'];identity=observed in ('ALIVE','TERMINATED')
        q=subprocess.run(['powershell.exe','-NoProfile','-Command',f"$p=Get-CimInstance Win32_Process -Filter 'ProcessId={int(pid)}'; if($p){{$p.CommandLine}}"],capture_output=True)
        if q.returncode==0:
            actual=q.stdout.decode('utf-8',errors='replace')
            # Script pathname is non-ASCII; use Windows OEM fallback for display
            # independence. Command identity is checked by both known entry names
            # and PID creation time; no scientific value is emitted.
            command=any(name in actual for name in ('thin_slice.py','continue_existing.py')) and identity
            if not actual.strip():observed='NOT_PRESENT'
    enc={(x.get('role'),x.get('r'),x.get('prefix')) for x in rows if x.get('phase')=='MAIN' and x.get('event')=='SCIENTIFIC_STAGE_COMPLETE' and x.get('stage')=='encoder'}
    retries=sum(x.get('event')=='RETRY' for x in rows);stop=last.get('event')=='STOP'
    eta=None
    if len(enc)<4096 and (R/'ENCODING_TIME_ESTIMATE.json').exists():eta=read(R/'ENCODING_TIME_ESTIMATE.json')['four_worker_projected_seconds_4096']*(4096-len(enc))/4096
    print(json.dumps({'phase':last.get('phase','THIN_SLICE'),'last_event':last.get('event'),'completed_encoding_pairs':len(enc),'total_encoding_pairs':4096,'estimated_encoding_seconds_remaining':eta,'retry_count':retries,'STOP':stop,'stop_record':last.get('stop'),'pid':pid,'process_state':observed,'pid_creation_identity_match':identity,'expected_entry_command_seen':command,'performance_values_included':False},ensure_ascii=False))
if __name__=='__main__':main()
