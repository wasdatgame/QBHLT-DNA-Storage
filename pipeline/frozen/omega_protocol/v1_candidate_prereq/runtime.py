from common import *
from collections import defaultdict
parse=datetime.fromisoformat
NA='NOT_RECONSTRUCTABLE_FROM_LOG'
events=defaultdict(list)
def add(a,r,kind,p):
    z=obj(p);events[(int(r)-1)//4+1,a,kind].append((parse(z['start']),parse(z['end'])))
for z in rows(B/'BASELINE_COMPLETION_MANIFEST.csv'):
    w=Path(z['reference']).parent
    if z['stage']=='encode':add(z['arm'],z['r'],'encode',w/'logs/encoder.json')
    elif z['stage']=='H15000':
        for stage in ['sample','cluster','local','fallback']:add(z['arm'],z['r'],'decode',w/f'logs/{stage}.json')
add('A',21,'encode',B/'units/encode/A/r21/TCG/logs/encoder.json')
complete={int(z['batch'][5:]):parse(z['at']) for z in rows(B/'BASELINE_EXECUTION_LOG.csv') if z['H']=='15000' and z['status']=='COMPLETE'}
def duration(xs):
    xs=sorted(xs);a,b=xs[0];sec=0.
    for x,y in xs[1:]:
        if x>b:sec+=(b-a).total_seconds();a=x
        b=max(b,y)
    return sec+(b-a).total_seconds()
detail=[];batches=[];total=[]
for i in range(1,17):
    windows=[]
    for a in 'AB':
        for typ in ['encode','decode']:
            xs=events[i,a,typ];windows+=xs
            first,last=min(x for x,y in xs),max(y for x,y in xs)
            detail.append(dict(batch=i,arm=a,stage=typ,invocations=len(xs),first_child_start=first.isoformat(),last_child_end=last.isoformat(),observed_span_including_pauses_s=(last-first).total_seconds(),observed_native_invocation_union_s=duration(xs)))
    total+=windows;start=min(x for x,y in windows)
    batches.append(dict(batch=i,first_observed_native_start=start.isoformat(),recorded_batch_complete=complete[i].isoformat(),first_observed_native_to_complete_s=(complete[i]-start).total_seconds(),exact_scheduler_dispatch_start=NA))
table(Q/'B1_RUNTIME_STAGES.csv',detail);table(Q/'B1_RUNTIME_BATCHES.csv',batches)
first=min(x for x,y in total);end=parse(obj(B/'b1_resume/COMPLETE.json')['at'])
stops=[B/'INCOMPLETE/tool_events/windows-path-001/main_execution_STOP.json',B/'main_execution_STOP.json',B/'b1_resume/initial_crn_stop.json']
put(Q/'B1_RUNTIME.json',dict(status='PARTIAL',method='First and last child timestamps and batch COMPLETE events. Stage window can include idle/interruption time. Union is elapsed time covered by one or more measured native invocations, not summed CPU time. Budget measurement excluding serialization and hash I/O cannot be exactly reconstructed from child logs.',first_native_start=first.isoformat(),main_H15000_last_batch_complete=complete[16].isoformat(),last_final_seal=end.isoformat(),observed_first_native_to_final_seal_s=(end-first).total_seconds(),observed_first_native_to_H15000_batch16_complete_s=(complete[16]-first).total_seconds(),exact_scheduler_elapsed_excluding_operational_gaps=NA,interruptions=[dict(path=str(p),event=obj(p)) for p in stops],scope='B-1 main native invocations; excludes one determinism replay and audit-only sidecars from stage windows; includes failed A/r21/TCG native encoder.',derived_from_existing_logs_only=True))

