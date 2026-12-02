from collections import Counter, defaultdict, deque
from functools import cache
from pathlib import Path
import hashlib
import json
import sys
import zipfile

from stage2_inputs import (OUT, PROJECT, ARMS, DEPTHS, Stop, need, secure, sha, read_json,
                           write_json, file_rows, write_csv, select_local, text_lines)

FILES = ('fallback_per_trial.csv','fallback_decoding_results.csv')
TRACE_METRICS = ('equations_used','recovered_all_symbols','recovered_target_symbols',
                 'target_value_mismatches','inconsistent_equations','fallback_success')
OFFSETS = {'A':0,'T':288,'C':576}
TARGET_MASK = {b: ((1<<288)-1)<<i for b,i in OFFSETS.items()}
BASE_BITS = str.maketrans({'A':'00','C':'01','G':'10','T':'11'})
EXPECTED = {'RSD_G1_B': {'ACAA':22,'ACAT':22,'ACAC':2},
            'RB1_G1_B': {'ACAA':60,'ACAT':44,'ACAC':22}}
NUM_TRACE_COLS = ('folder_rsn','trial',*TRACE_METRICS)


def fkey(row):
    return row['barcode'],int(row['trial']),int(row['folder_rsn'])


def trace_path(cell):
    return OUT/('THIN_TRACE' if cell['thin'] else 'STAGE2_TRACE')/(cell['id']+'.csv')


def active_stage1(cell):
    if cell['stage1_replay']:
        return OUT/'stage1_replay'/cell['id']/'local/decode_results_all.csv'
    return Path(cell['old_stage1'])


def validate_trace_row(row):
    file_ids, folder_ids, order = [tuple(map(int,row[name].split())) for name in
                                    ('file_rows','folder_rows','equation_order')]
    a,b,c = set(file_ids),set(folder_ids),set(order)
    need(len(file_ids)==len(a) and len(folder_ids)==len(b) and not a&b
         and len(order)==len(c)==len(a)+len(b)==int(row['equations_used'])
         and c==a|b and file_ids==tuple(sorted(a)) and folder_ids==tuple(sorted(b))
         and all(1<=i<=1500 for i in order),
         'STOP_OFFLINE_REPLAY_MISMATCH', fkey(row))
    return file_ids, order


def collect_trace(cell):
    rows = file_rows(trace_path(cell))
    _, local_rows = select_local(active_stage1(cell),set(cell['barcodes']))
    local = {r['barcode']:r for r in local_rows}
    keys = list(map(fkey,rows))
    failed = {b for b,r in local.items() if r['success']=='0'}
    need(keys==sorted(keys) and len(set(keys))==len(keys)==15*len(failed)
         and set(keys)=={(b,1,d) for b in failed for d in DEPTHS},
         'STOP_SCOPE_ENFORCEMENT_FAILED',cell['id']+' trace key coverage')
    data=defaultdict(list)
    for row in rows:
        file_ids, order = validate_trace_row(row)
        for name in NUM_TRACE_COLS:
            row[name]=int(row[name])
        row.update(file_ids=file_ids,order=order)
        data[row['barcode']].append(row)
    for barcode,depths in data.items():
        need(all(row['file_ids']==depths[0]['file_ids'] for row in depths),
             'STOP_OFFLINE_REPLAY_MISMATCH', f'{cell["id"]}/{barcode} unstable file rows')
    return local, data


def native_index(path):
    rows=file_rows(path)
    indexed={fkey(x):x for x in rows}
    need(len(indexed)==len(rows),'STOP_REPLAY_MISMATCH',str(path)+' repeated checkpoint key')
    return indexed


def tau_value(value):
    if value == 'INF':
        return 'INF'
    v=int(value)
    need(0<=v<=15,'STOP_REPLAY_MISMATCH',f'invalid tau {value!r}')
    return v


def frozen_tau(cell):
    rows=[x for x in file_rows(Path(cell['tau'])) if int(x['r'])==cell['r'] and x['t']=='1']
    table={x['file']:x for x in rows}
    need(len(rows)==len(table)==96 and set(table)==set(cell['barcodes']),
         'STOP_REPLAY_MISMATCH',cell['id']+' tau coverage')
    need(all(x.get('role',cell['arm'])==cell['arm'] and x.get('arm','B')=='B'
             and int(x['H_final'])==15000 for x in rows),
         'STOP_REPLAY_MISMATCH',cell['id']+' tau arm/H')
    return table


def actual_tau(local_record, attempts):
    if local_record['success']=='1':
        return 0
    return next((a['folder_rsn']//1000 for a in attempts if a['fallback_success']==1),'INF')


def compare_prior(cell, new_dir):
    local, data = collect_trace(cell)
    frozen = frozen_tau(cell)
    expected_tau = {b:tau_value(row['tau']) for b,row in frozen.items()}
    submitted = {b:actual_tau(record,data[b]) for b,record in local.items()}
    tau_diff = [b for b,v in submitted.items() if v!=expected_tau[b]]
    attempt_n=sum(map(len,data.values()))
    need(not tau_diff,'STOP_REPLAY_MISMATCH',dict(cell=cell['id'],metric='tau',files=tau_diff))
    current=native_index(new_dir/FILES[0])
    need(set(current)=={fkey(x) for depths in data.values() for x in depths},
         'STOP_REPLAY_MISMATCH',cell['id']+' current per-trial coverage')
    for depths in data.values():
        for trace in depths:
            rec=current[fkey(trace)]
            for name in ('equations_used','recovered_all_symbols','recovered_target_symbols','fallback_success'):
                need(int(rec[name])==trace[name],'STOP_REPLAY_MISMATCH',dict(cell=cell['id'],key=fkey(trace),column=name))
    if not cell['old_trials']:
        return 'frozen_tau_all_96',attempt_n,'NOT_REQUIRED'
    oldpath=Path(cell['old_trials'])
    prior=native_index(oldpath)
    if set(prior)==set(current) and cell['original_stage1_rows']==96:
        same=sha(new_dir/FILES[0])==sha(oldpath)
        need(same,'STOP_REPLAY_MISMATCH',cell['id']+' per-trial byte compare')
        same_summary='UNAVAILABLE'
        if cell['old_summary']:
            same_summary='IDENTICAL' if sha(new_dir/FILES[1])==sha(Path(cell['old_summary'])) else 'DIFFERENT'
        return 'per_trial_byte_identical_and_tau_all_96',attempt_n,same_summary
    scoped = {key:row for key,row in prior.items() if key[0] in local and key[1]==1}
    need(scoped==current,'STOP_REPLAY_MISMATCH',cell['id']+' per-trial scoped row compare')
    return 'per_trial_scoped_values_and_tau_all_96',attempt_n,'NOT_REQUIRED_DIFFERENT_SCOPE'


def check_cell_replay(cell):
    native=OUT/'trace_native'/cell['id']/'trace'
    method,n,summary=compare_prior(cell,native)
    row=dict(cell=cell['id'],stage1_replayed=cell['stage1_replay'],method=method,checkpoints=n,
             tau_matched=96,original_summary_comparison=summary,
             trace_sha256=sha(trace_path(cell)),status='PASS')
    target=OUT/'REPLAY_CHECK.csv'
    if not target.exists():
        write_csv(target,[row])
    else:
        import csv
        need(cell['id'] not in {x['cell'] for x in file_rows(target)},'STOP_REPLAY_MISMATCH',cell['id']+' duplicate')
        with target.open('a',encoding='utf-8',newline='') as f:
            csv.DictWriter(f,list(row)).writerow(row)
    print('REPLAY PASS',cell['id'],n,method,flush=True)


def dna_value(seq):
    need(len(seq)==208 and not set(seq[20:200])-set('ACGT'),'STOP_OFFLINE_REPLAY_MISMATCH','payload')
    return int(seq[20:200].translate(BASE_BITS)[::-1],2)


@cache
def context(h, oligos, source_a, source_t, source_c):
    cols=defaultdict(set)
    for line in text_lines(h):
        row,col=map(int,line.split())
        if 1<=col<=864:
            cols[row].add(col-1)
    refs=text_lines(oligos)
    need(len(refs)==1500,'STOP_OFFLINE_REPLAY_MISMATCH',oligos+' count')
    eqs={row:(neighbors,sum(1<<n for n in neighbors),dna_value(refs[row-1]))
         for row,neighbors in cols.items()}
    need(len(eqs)==1500 and set(eqs)==set(range(1,1501)),'STOP_OFFLINE_REPLAY_MISMATCH',h+' row coverage')
    source={}
    for name, path in zip('ATC',(source_a,source_t,source_c),strict=True):
        strings=text_lines(path)
        need(len(strings)==288 and all(len(x)==360 and not set(x)-set('01') for x in strings),
             'STOP_OFFLINE_REPLAY_MISMATCH',path+' source coverage')
        source[name]=[int(x[::-1],2) for x in strings]
    return eqs,source


def cell_context(cell, prefix):
    e=cell['encodings'][prefix]
    return context(*(e[key] for key in ('h','oligos','source_A','source_T','source_C')))


def ordered_peel(order, eqs, base, original, alternate=None):
    neighbors, values = [], []
    for row in order:
        selected=eqs if row<=1296 or alternate is None else alternate
        columns,_,rhs=selected[row]
        neighbors.append(columns.copy())
        values.append(rhs)
    adjacency=[[] for _ in range(864)]
    queue=deque()
    for i, columns in enumerate(neighbors):
        for n in columns:
            adjacency[n].append(i)
        if len(columns)==1:
            queue.append(i)
    a=OFFSETS[base]
    restored={}
    inconsistent=global_release=target_global=0
    while queue:
        index=queue.popleft()
        columns=neighbors[index]
        if len(columns)!=1:
            continue
        symbol=next(iter(columns))
        candidate=values[index]
        if symbol in restored:
            inconsistent+=restored[symbol]!=candidate
            columns.clear()
            continue
        restored[symbol]=candidate
        if order[index]>1296:
            global_release+=1
            target_global+=a<=symbol<a+288
        for affected in adjacency[symbol]:
            dest=neighbors[affected]
            if symbol not in dest:
                continue
            values[affected]^=candidate
            dest.remove(symbol)
            if len(dest)==1:
                queue.append(affected)
            elif not dest and values[affected]:
                inconsistent+=1
    targets={col-a:rhs for col,rhs in restored.items() if a<=col<a+288}
    mismatch=sum(rhs!=original[pos] for pos,rhs in targets.items())
    return (dict(equations_used=len(order),recovered_all_symbols=len(restored),
                 recovered_target_symbols=len(targets),target_value_mismatches=mismatch,
                 inconsistent_equations=inconsistent,fallback_success=int(len(targets)==288 and mismatch==0 and inconsistent==0)),
            global_release,target_global,set(restored))


def extend_basis(pivots, line):
    while line:
        column=line.bit_length()
        if column not in pivots:
            pivots[column]=line
            break
        line^=pivots[column]


class Identifiability:
    """Reuse rank bases only while admitted row sets are nested."""
    def __init__(self, equations, base):
        self.equations=equations
        self.no_target=~TARGET_MASK[base]
        self.seen=set()
        self.full={}
        self.other={}

    def assess(self, order):
        current=set(order)
        if not self.seen.issubset(current):
            self.full.clear()
            self.other.clear()
            self.seen.clear()
        for row in current-self.seen:
            mask=self.equations[row][1]
            extend_basis(self.full,mask)
            extend_basis(self.other,mask & self.no_target)
        self.seen=current
        return len(self.full)-len(self.other)==288


def thin():
    p=read_json(OUT/'INVOCATION_PLAN.json')
    b=read_json(OUT/'TRACE_BUILD_RECORD.json')
    checks=[]
    for cell in p['cells']:
        if not cell['thin']:
            continue
        new=OUT/'thin_native'/cell['id']
        off,new_on = new/'off',new/'on'
        record={}
        scoped=cell['original_stage1_rows']==96
        if scoped:
            record['off_original']={filename:sha(off/filename)==sha(Path(original))
                                    for filename,original in zip(FILES,(cell['old_trials'],cell['old_summary']),strict=True)}
        else:
            prior=native_index(Path(cell['old_trials']))
            original_rows={k:v for k,v in prior.items() if k[0] in cell['barcodes'] and k[1]==1}
            record['off_original']={'per_trial_scoped_values':original_rows==native_index(off/FILES[0])}
        record['on_off']={name:sha(off/name)==sha(new_on/name) for name in FILES}
        need(all(record['off_original'].values()) and all(record['on_off'].values()),
             'STOP_TRACE_BUILD_MISMATCH',f'{cell["id"]} existing/OFF/ON CSVs disagree')
        compare_prior(cell,new_on)
        local,data=collect_trace(cell)
        cases={}
        for barcode,n in {'ACAA':292,'ACAT':300,'ACAC':301}.items():
            depths=data[barcode]
            need(len(depths)==15,'STOP_TRACE_BUILD_MISMATCH',barcode)
            first=depths[0]
            file_ids=set(first['file_ids'])
            eqs,sources=cell_context(cell,barcode[:3])
            order=[i for i in first['order'] if i in file_ids]
            metrics,*_=ordered_peel(order,eqs,barcode[-1],sources[barcode[-1]])
            seen=metrics['recovered_target_symbols']
            cases[barcode]=dict(file_rows=len(order),expected_file_rows=n,peeling_recovered=seen,
                                expected_peeling_recovered=EXPECTED[cell['arm']][barcode])
            need(len(order)==n and seen==EXPECTED[cell['arm']][barcode],
                 'STOP_TRACE_BUILD_MISMATCH',dict(cell=cell['id'],barcode=barcode,evidence=cases[barcode]))
        checks.append(dict(cell=cell['id'],**record,denominator=96,cases=cases))
    need(len(checks)==2,'STOP_TRACE_BUILD_MISMATCH','thin slice coverage')
    write_json(OUT/'THIN_SLICE_RECORD.json',dict(status='PASS',checks=checks))
    write_json(OUT/'ANALYSIS_CODE_FREEZE.json',dict(thin_slice='PASS',
               analysis_sha256=sha(Path(__file__)),trace_binary_sha256=b['binary_sha256'],
               trace_build_record_sha256=sha(OUT/'TRACE_BUILD_RECORD.json'),
               input_inventory_sha256=sha(OUT/'INPUT_INVENTORY.csv'),
               invocation_plan_sha256=sha(OUT/'INVOCATION_PLAN.json'),
               thin_slice_record_sha256=sha(OUT/'THIN_SLICE_RECORD.json')))
    print('S1 PASS: existing/OFF/ON outputs, six cases, analysis code frozen',flush=True)


def stage3_data(plan):
    cells=[x for x in plan['cells'] if not x['thin']]
    check=file_rows(OUT/'REPLAY_CHECK.csv')
    need(len(check)==12 and {x['cell'] for x in check}=={x['id'] for x in cells}
         and all(x['status']=='PASS' for x in check),'STOP_REPLAY_MISMATCH','12/12 gate')
    bindings={}
    local_failed_checkpoints=0
    for cell in cells:
        checkrow=next(x for x in check if x['cell']==cell['id'])
        need(checkrow['trace_sha256']==sha(trace_path(cell)),'STOP_INPUT_CHANGED',str(trace_path(cell)))
        local, data=collect_trace(cell)
        for barcode,row in local.items():
            base=barcode[-1]
            prefix=barcode[:3]
            eqs,sources=cell_context(cell,prefix)
            records=[]
            for checkpoint in data[barcode]:
                result,global_release,target_global,_=ordered_peel(checkpoint['order'],eqs,base,sources[base])
                mismatch={key:(result[key],checkpoint[key]) for key in TRACE_METRICS
                          if result[key]!=checkpoint[key]}
                need(not mismatch,'STOP_OFFLINE_REPLAY_MISMATCH',dict(cell=cell['id'],barcode=barcode,
                          depth=checkpoint['folder_rsn'],mismatch=mismatch))
                records.append((checkpoint,global_release,target_global))
                local_failed_checkpoints+=1
            bindings[cell['arm'],cell['r'],barcode]=(row,records)
        print('OFFLINE REPLAY PASS',cell['id'],sum(map(len,data.values())),flush=True)
    need(len(bindings)==1152,'STOP_SCOPE_ENFORCEMENT_FAILED','offline coverage')
    write_json(OUT/'OFFLINE_REPLAY_CHECK.json',dict(status='PASS',checkpoints=local_failed_checkpoints,
                cells=len(cells),observations=len(bindings)))
    return {(x['arm'],x['r']):x for x in cells},bindings


def calculate(cells, data):
    units=[]
    checkpoints=[]
    all_observations={}
    for (arm,r,barcode),(local,records) in sorted(data.items()):
        prefix,base=barcode[:3],barcode[-1]
        cell=cells[arm,r]
        eqs,sources=cell_context(cell,prefix)
        counterpart=arm.replace('_G0_','_G1_') if '_G0_' in arm else arm.replace('_G1_','_G0_')
        other,_=cell_context(cells[counterpart,r],prefix)
        _,other_records=data[counterpart,r,barcode]
        source=sources[base]
        unit=dict(arm=arm,r=r,prefix=prefix,barcode=barcode,t=1,stage1_success=int(local['success']),
                  tau=actual_tau(local,[rec for rec,_,_ in records]),
                  tau_noglobal='INF',tau_ident='INF',tau_ident_noglobal='INF',
                  tau_swap_to_G1='',tau_swap_to_G0='')
        swap_col='tau_swap_to_G1' if '_G0_' in arm else 'tau_swap_to_G0'
        unit[swap_col]='INF'
        if not records:
            need(unit['stage1_success']==1,'STOP_OFFLINE_REPLAY_MISMATCH',(arm,r,barcode))
            for key in ('tau_noglobal','tau_ident','tau_ident_noglobal',swap_col):
                unit[key]=0
        else:
            need(unit['stage1_success']==0,'STOP_OFFLINE_REPLAY_MISMATCH',(arm,r,barcode))
            first=records[0][0]
            file_ids=set(first['file_ids'])
            file_order=[i for i in first['order'] if i in file_ids]
            loc,*_,known=ordered_peel(file_order,eqs,base,source)
            full_rank=Identifiability(eqs,base)
            local_rank=Identifiability(eqs,base)
            stage1_ident=full_rank.assess(file_order)
            if stage1_ident:
                unit['tau_ident']=unit['tau_ident_noglobal']=0
            if loc['fallback_success']:
                unit['tau_noglobal']=unit[swap_col]=0
            for checkpoint,global_release,target_global in records:
                depth=checkpoint['folder_rsn']
                step=depth//1000
                order=checkpoint['order']
                only_local=[i for i in order if i<=1296]
                global_rows=[i for i in order if i>1296]
                start=OFFSETS[base]//288*432+1
                n_target=sum(start<=i<start+432 for i in only_local)
                without,*_=ordered_peel(only_local,eqs,base,source)
                residual=Counter(min(4,len(eqs[i][0]-known)) for i in global_rows)
                need(sum(residual.values())==len(global_rows),'STOP_OFFLINE_REPLAY_MISMATCH',fkey(checkpoint))
                ident=full_rank.assess(order)
                no_global_ident=local_rank.assess(only_local)
                swapped,*_=ordered_peel(order,eqs,base,source,alternate=other)
                for field,criterion in [('tau_noglobal',without['fallback_success']),
                                        ('tau_ident',ident),('tau_ident_noglobal',no_global_ident),
                                        (swap_col,swapped['fallback_success'])]:
                    if criterion and unit[field]=='INF':
                        unit[field]=step
                local_match=intersection=union=global_equal=''
                if other_records:
                    corresponding=other_records[step-1][0]
                    need(corresponding['folder_rsn']==depth,'STOP_OFFLINE_REPLAY_MISMATCH','swap pairing depth')
                    other_order=corresponding['order']
                    other_local={i for i in other_order if i<=1296}
                    other_global={i for i in other_order if i>1296}
                    local_match=int(set(only_local)==other_local)
                    intersection=len(set(global_rows)&other_global)
                    union=len(set(global_rows)|other_global)
                    global_equal=int(set(global_rows)==other_global)
                checkpoints.append(dict(arm=arm,r=r,prefix=prefix,barcode=barcode,t=1,folder_rsn=depth,
                    n_local_target=n_target,n_local_other=len(only_local)-n_target,n_global=len(global_rows),
                    rec_target=checkpoint['recovered_target_symbols'],rec_total=checkpoint['recovered_all_symbols'],
                    fallback_success=checkpoint['fallback_success'],global_release=global_release,
                    target_by_global=target_global,g_res_0=residual[0],g_res_1=residual[1],
                    g_res_2=residual[2],g_res_3=residual[3],g_res_4plus=residual[4],
                    succ_noglobal=without['fallback_success'],rec_target_noglobal=without['recovered_target_symbols'],
                    ident=int(ident),ident_noglobal=int(no_global_ident),swap_success=swapped['fallback_success'],
                    paired_local_rows_equal=local_match,paired_global_intersection_n=intersection,
                    paired_global_union_n=union,paired_global_rows_equal=global_equal))
        units.append(unit)
        all_observations[arm,r,barcode]=unit
    for unit in units:
        arm,r,barcode=(unit[key] for key in ('arm','r','barcode'))
        other=arm.replace('_G0_','_G1_') if '_G0_' in arm else arm.replace('_G1_','_G0_')
        unit['paired_actual_tau']=all_observations[other,r,barcode]['tau']
    return units,checkpoints


def clipped(value):
    return 15000 if value=='INF' else 1000*min(value,15)


def mean(values):
    return sum(values)/len(values) if values else None


TAUS=('tau','tau_noglobal','tau_ident','tau_ident_noglobal')
CPS=('n_global','global_release','target_by_global','g_res_0','g_res_1','g_res_2','g_res_3','g_res_4plus')


def tau_aggregates(rows):
    return {name:dict(n=len(rows),counts=dict(Counter(str(x[name]) for x in rows)),
                      mean_clipped_reads=mean([clipped(x[name]) for x in rows])) for name in TAUS}


def report_summary(units,checkpoints):
    out={'scope':'TUNING post hoc Stage 2 only','observations':len(units),'checkpoints':len(checkpoints),
         'stage1_successes':sum(x['stage1_success'] for x in units),
         'global_release_and_target_by_global':'attributions in observed ordered peeling queue',
         'checkpoint_success_denominator_includes_stage1_success':True,'arms':{}}
    need(len(checkpoints)==15*(1152-out['stage1_successes']),
         'STOP_SCOPE_ENFORCEMENT_FAILED','checkpoint rows vs failure coverage')
    for arm in ARMS:
        subset=[x for x in units if x['arm']==arm]
        rows=[x for x in checkpoints if x['arm']==arm]
        success=sum(x['stage1_success'] for x in subset)
        need(len(subset)==288 and len(rows)==15*(288-success),
             'STOP_SCOPE_ENFORCEMENT_FAILED',arm+' checkpoint rows')
        depth_report={}
        for depth in DEPTHS:
            observed=[x for x in rows if x['folder_rsn']==depth]
            detail={}
            for k in ('fallback_success','succ_noglobal','ident','ident_noglobal'):
                n=success+sum(x[k] for x in observed)
                detail[k]=dict(n=n,denominator=len(subset),fraction=n/len(subset))
            depth_report[str(depth)]=dict(success=detail,
               stage2_invoked_n=len(observed),stage2_only_means={k:mean([x[k] for x in observed]) for k in CPS})
        pivot={}
        for reference in ('tau_noglobal','tau_ident'):
            counts=defaultdict(Counter)
            for unit in subset:
                counts[str(unit['tau'])][str(unit[reference])]+=1
            pivot[reference]={k:dict(v) for k,v in counts.items()}
        key='tau_swap_to_G1' if '_G0_' in arm else 'tau_swap_to_G0'
        swap=Counter()
        capped=Counter()
        for unit in subset:
            s,o=unit[key],unit['paired_actual_tau']
            if s=='INF' or o=='INF':
                label='both_INF' if s==o else 'swap_INF' if s=='INF' else 'actual_INF'
            else:
                label=str(s-o)
            swap[label]+=1
            capped[str(clipped(s)-clipped(o))]+=1
        comparable=[x for x in rows if x['paired_local_rows_equal']!='']
        swap_info=dict(direction=key,equal_n=sum(x[key]==x['paired_actual_tau'] for x in subset),
            valid_n=len(subset),discrete_difference_counts=dict(swap),clipped_read_difference_counts=dict(capped),
            mean_swap_clipped_reads=mean([clipped(x[key]) for x in subset]),
            mean_counterpart_actual_clipped_reads=mean([clipped(x['paired_actual_tau']) for x in subset]),
            paired_checkpoint_n=len(comparable),local_rows_different_n=sum(not x['paired_local_rows_equal'] for x in comparable),
            global_row_sets_equal_n=sum(x['paired_global_rows_equal'] for x in comparable),
            global_row_sets_equal_fraction=mean([x['paired_global_rows_equal'] for x in comparable]))
        out['arms'][arm]=dict(n=288,stage1_successes=success,checkpoint_rows=len(rows),tau=tau_aggregates(subset),
               checkpoint_summary=depth_report,cross_tables=pivot,swap=swap_info,
               seed_family={str(r):tau_aggregates([x for x in subset if x['r']==r]) for r in (2,23,44)},
               prefix={p:tau_aggregates([x for x in subset if x['prefix']==p]) for p in sorted({x['prefix'] for x in subset})})
    for direction,arms in [('tau_swap_to_G1',('RSD_G0_B','RB1_G0_B')),('tau_swap_to_G0',('RSD_G1_B','RB1_G1_B'))]:
        out[direction+'_agreement']={'equal_n':sum(out['arms'][a]['swap']['equal_n'] for a in arms),'n':576}
    return out


def verify_inputs(inventory, plan):
    changed=[]
    for item in inventory:
        path=secure(item['path'])
        if not path.is_file() or sha(path)!=item['sha256']:
            changed.append(str(path))
    regenerated=[]
    for cell in plan['cells']:
        if cell['stage1_replay']:
            inv=OUT/'stage1_replay'/cell['id']/'STAGE1_REPLAY_INPUTS.csv'
            for item in file_rows(inv):
                path=secure(item['file'])
                if not path.is_file() or sha(path)!=item['sha256']:
                    changed.append(str(path))
                regenerated.append(dict(path=str(path),size=item['size'],sha256=item['sha256'],
                                        roles='stage1_replay_output_used_as_input',cells=cell['id']))
    write_json(OUT/'INPUT_RECHECK.json',dict(status='PASS' if not changed else 'FAIL',
              original_files=len(inventory),replayed_files=len(regenerated),changed=changed))
    need(not changed,'STOP_INPUT_CHANGED',changed)
    return regenerated


def export_tau(cells):
    rows=[]
    for cell in cells.values():
        rows.extend({'comparison_arm':cell['arm'],**row} for row in frozen_tau(cell).values())
    fields=list(dict.fromkeys(key for row in rows for key in row))
    write_csv(OUT/'TAU_SELECTED.csv',rows,fields)


def package(inventory):
    evidence={}
    for item in inventory:
        # The review includes the original invocations and source, not runtime binaries.
        if item['roles'] in ('build_or_runtime_tool','original_fallback_executable') or 'binary' in item['roles']:
            continue
        path=secure(item['path'])
        if path.is_relative_to(OUT):
            name='analysis/'+path.relative_to(OUT).as_posix()
        elif path.is_relative_to(PROJECT):
            name='original/'+path.relative_to(PROJECT).as_posix()
        else:
            name='provided/'+path.name
        evidence[name]=(path,item['sha256'])
    names=('stage2_inputs.py','stage2_analysis.py','build_trace.py','INPUT_INVENTORY.csv','INVOCATION_PLAN.json',
           'DERIVED_INPUTS.csv','LOCAL_IDENTITY_CHECK.csv','MISSING_INPUTS.csv','S0_STATUS.json','TRACE_BUILD_RECORD.json',
           'THIN_SLICE_RECORD.json','ANALYSIS_CODE_FREEZE.json','REPLAY_CHECK.csv','OFFLINE_REPLAY_CHECK.json',
           'TAU_SELECTED.csv','CHECKPOINT_RESULTS.csv','UNIT_RESULTS.csv','SUMMARY.json','INPUT_RECHECK.json',
           'OPS_CHANGE_LOG.jsonl','EXECUTED_COMMANDS.jsonl','build/STAGE2_TRACE.diff')
    payload=[OUT/name for name in names]
    for tree in ('STAGE2_TRACE','THIN_TRACE','trace_native','thin_native'):
        payload.extend(p for p in (OUT/tree).rglob('*.csv') if tree.endswith('TRACE') or p.name in FILES)
    for path in payload:
        evidence['analysis/'+path.relative_to(OUT).as_posix()]=(path,sha(path))
    entries=[dict(archive_path=name,source_path=str(path),size=path.stat().st_size,sha256=digest)
             for name,(path,digest) in sorted(evidence.items())]
    write_csv(OUT/'REVIEW_PACKAGE_MANIFEST.csv',entries)
    archive=OUT/'REVIEW_PACKAGE.zip'
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=3) as z:
        for entry in entries:
            z.write(entry['source_path'],entry['archive_path'])
        z.write(OUT/'REVIEW_PACKAGE_MANIFEST.csv','REVIEW_PACKAGE_MANIFEST.csv')
    with zipfile.ZipFile(archive) as z:
        need(len(z.infolist())==len(entries)+1,'STOP_REVIEW_PACKAGE_HASH_MISMATCH','entry count')
        for entry in entries:
            with z.open(entry['archive_path']) as f:
                digest=hashlib.file_digest(f,'sha256').hexdigest()
            need(digest==entry['sha256'],'STOP_REVIEW_PACKAGE_HASH_MISMATCH',entry['archive_path'])
        need(z.read('REVIEW_PACKAGE_MANIFEST.csv')==(OUT/'REVIEW_PACKAGE_MANIFEST.csv').read_bytes(),
             'STOP_REVIEW_PACKAGE_HASH_MISMATCH','manifest bytes')
    return dict(files=len(entries)+1,bytes=archive.stat().st_size,sha256=sha(archive))


def analysis():
    freeze=read_json(OUT/'ANALYSIS_CODE_FREEZE.json')
    build=read_json(OUT/'TRACE_BUILD_RECORD.json')
    need(freeze['analysis_sha256']==sha(Path(__file__)) and freeze['trace_binary_sha256']==sha(secure(build['binary'])),
         'STOP_INPUT_CHANGED','frozen analysis/binary')
    need(freeze['input_inventory_sha256']==sha(OUT/'INPUT_INVENTORY.csv') and
         freeze['invocation_plan_sha256']==sha(OUT/'INVOCATION_PLAN.json'),
         'STOP_INPUT_CHANGED','S0 inventory/plan')
    plan=read_json(OUT/'INVOCATION_PLAN.json')
    write_json(OUT/'S3_STARTED.json',dict(status='STARTED',analysis_sha256=freeze['analysis_sha256']))
    cells,bindings=stage3_data(plan)
    units,checkpoints=calculate(cells,bindings)
    summary=report_summary(units,checkpoints)
    write_csv(OUT/'UNIT_RESULTS.csv',units)
    write_csv(OUT/'CHECKPOINT_RESULTS.csv',checkpoints)
    export_tau(cells)
    inventory=file_rows(OUT/'INPUT_INVENTORY.csv')
    all_inputs=inventory+verify_inputs(inventory,plan)
    write_json(OUT/'SUMMARY.json',summary)
    packed=package(all_inputs)
    status=dict(status='READY_FOR_INDEPENDENT_REVIEW',trace_build=build['binary_sha256'],analysis_code=freeze['analysis_sha256'],
                s1='PASS',cells=12,stage1_replayed=sum(x['stage1_replay'] for x in cells.values()),
                offline_pass_n=len(checkpoints),stage1_success=sum(x['stage1_success'] for x in units),
                observations=len(units),inputs_unchanged=True,heldout_accessed=False,reencoding=False,package=packed,
                hashes={name:sha(OUT/name) for name in ('UNIT_RESULTS.csv','CHECKPOINT_RESULTS.csv','SUMMARY.json','REVIEW_PACKAGE.zip')})
    write_json(OUT/'COMPLETE.json',status)
    print(json.dumps(status,ensure_ascii=False),flush=True)


if __name__=='__main__':
    try:
        if sys.argv[1:]==['thin']:
            thin()
        elif sys.argv[1:]==['analyze']:
            analysis()
        else:
            raise ValueError('Specify thin or analyze')
    except Exception as exc:
        stage=sys.argv[1] if len(sys.argv)>1 else 'unknown'
        code=getattr(exc,'code','STOP_UNEXPECTED_ANALYSIS_ERROR')
        if stage=='thin' and code in ('STOP_REPLAY_MISMATCH','STOP_OFFLINE_REPLAY_MISMATCH'):
            code='STOP_TRACE_BUILD_MISMATCH'
        write_json(OUT/'STOP.json',dict(status=code,stage=stage,detail=str(exc)))
        raise
