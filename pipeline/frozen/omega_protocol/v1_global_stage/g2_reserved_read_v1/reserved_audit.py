"""Read-only validation and evidence indexing for the reserved runner's new outputs."""
from pathlib import Path
import math

ARMS=('G0','G2a')
FAMS=(9,26,56)
DEPTHS=tuple(range(1000,15001,1000))

def bind_io(file_sha,read_csv,write_csv,write_json,require):
    global sha,rows,csvout,jsonout,need
    sha,rows,csvout,jsonout,need=file_sha,read_csv,write_csv,write_json,require

def keyset(table):
    keys=[(int(x['r']),x['prefix'],x['barcode'],int(x['trial'])) for x in table]
    need(len(keys)==len(set(keys))==288,'288 unique manifest keys')
    return set(keys)
def unique(table,key,expected,label):
    indexed={key(x):x for x in table}
    need(len(indexed)==len(table) and (expected is None or set(indexed)==expected),
         'duplicate/missing/unexpected keys '+label,'STOP_G2_RESERVED_INCOMPLETE_INPUT')
    return indexed
def btk(x): return x['barcode'],int(x['trial'])
def ctk(x): return *btk(x),int(x['folder_rsn'])
def label(t): return 'INF' if t is None else t
def pruned(d,keys): return {k:v for k,v in d.items() if k not in keys}
def bits(x):
    need(x in ('0','1'),'binary result field '+str(x),'STOP_G2_RESERVED_INCOMPLETE_INPUT')
    return int(x)
def wanted(r,keys): return {(b,t) for n,_,b,t in keys if n==r}
def cell_info(out,arm,r): return out/'future_read'/arm/f'r{r:02d}_t01'
def ids(row,field):
    nums=tuple(map(int,row[field].split()))
    need(all(1<=x<=1500 for x in nums),'row ID range '+field,'STOP_G2_RESERVED_PAIRING')
    return nums

def stage1_pair(base,cand,r,keys):
    same=[]
    unit=wanted(r,keys)
    for n,paths in (('local/decode_results_all.csv',{'input_file'}),
                    ('clustered/summary_all.csv',{'input_file','crc_pass_consensus_file','clusters_file'})):
        p=unique(rows(base/n),btk,unit,str(base/n))
        q=unique(rows(cand/n),btk,unit,str(cand/n))
        for k,a in p.items():
            b=q[k]
            need(pruned(a,paths)==pruned(b,paths) and int(b['sampling_number'])==5000 and int(b.get('total_reads',5000))==5000,
                 f'Stage 1 table difference r{r} {k} {n}','STOP_G2_RESERVED_PAIRING')
    for b,t in sorted(unit):
        folder=f'{b}/sampling_5000'
        hashes=[]
        for suffix in (f'samples/{folder}/sample_{t:03d}.txt',
                       f'clustered/{folder}/sample_{t:03d}_crc_passed_consensus.txt'):
            old,new=sha(base/suffix),sha(cand/suffix)
            need(old==new,f'Stage 1 raw bytes r{r}/{b}/{suffix}','STOP_G2_RESERVED_PAIRING')
            hashes.append(new)
        same.append(dict(r=r,prefix=b[:3],barcode=b,trial=t,read_budget=5000,
                         sha256_stage1_raw_read=hashes[0],sha256_stage1_crc_consensus=hashes[1]))
    csvout(cand/'STAGE1_PAIRED_IDENTITY.csv',same)

def gather(arm,out,keys,contract):
    observations={}
    raw={}
    entries={}
    for r in FAMS:
        folder=cell_info(out,arm,r)
        unit=wanted(r,keys)
        s=unique(rows(folder/'local/decode_results_all.csv'),btk,unit,str(folder/'local'))
        need(all(int(x['sampling_number'])==5000 and x['prefix']==b[:3] for (b,_),x in s.items()),
             'Stage 1 read budget/key '+str(folder))
        c=unique(rows(folder/'ceiling/ceiling.csv'),lambda x:x['file'],{b for b,t in unit},str(folder/'ceiling'))
        need(all(x['prefix']==b[:3] and int(x['target_count'])==288 for b,x in c.items()),'ceiling identity')
        early={(b,t) for (b,t),x in s.items() if bits(x['success'])==1}
        checkpoints={(b,t,h) for b,t in unit-early for h in DEPTHS}
        trace=unique(rows(folder/f'r{r:02d}_t01.csv'),ctk,checkpoints,str(folder/'native trace'))
        pertrial=unique(rows(folder/'fallback/fallback_per_trial.csv'),ctk,None,str(folder/'per-trial'))
        need(checkpoints<=set(pertrial),'missing per-trial metrics')
        for k,d in pertrial.items():
            if k not in checkpoints:
                need(k[:2] in early and d['file_success']=='1' and d['fallback_attempted']=='0' and int(d['folder_reads_used'])==0,
                     f'unexpected per-trial key {arm} {r} {k}')
                continue
            x=trace[k]
            need(d['file_success']=='0' and d['fallback_attempted']=='1' and int(d['file_rsn'])==5000 and
                 int(d['folder_reads_used'])==k[2] and int(d['total_rsn'])==5000+k[2] and
                 all(d[n]==x[n] for n in ('equations_used','recovered_all_symbols','recovered_target_symbols','fallback_success')),
                 f'native per-trial counters {arm} {r} {k}')
            file,folder_rows,order=(ids(x,n) for n in ('file_rows','folder_rows','equation_order'))
            need(len(order)==int(x['equations_used']) and set(order)==set(file)|set(folder_rows),
                 f'row set/order contract {arm} {r} {k}')
        for b,t in unit:
            success=bits(s[b,t]['success'])
            tau=contract.derive_tau(success,{h:bits(trace[b,t,h]['fallback_success']) for h in DEPTHS if (b,t,h) in trace},1)
            k=r,b[:3],b,t
            ceil=bits(c[b]['BP_possible'])
            need(tau is None or ceil==1,f'finite tau but ceiling failed {arm} {k}')
            observations[k]=(tau,ceil)
            entries[k]=success
        raw[r]=(trace,pertrial,early,entries,c)
    need(set(observations)==keys,'observation population')
    return observations,raw

def save_tau(arm,out,values,raw):
    csvout(out/(arm+'_TAU_288.csv'),[dict(arm=arm,r=r,prefix=p,barcode=b,trial=t,tau=label(values[k][0]),
        stage1_success=raw[r][3][k],ceiling_success=values[k][1]) for k in sorted(values) for r,p,b,t in (k,)])

def paired_profiles(out,r,prefixes,b,c):
    baseline=cell_info(out,'G0',r)
    candidate=cell_info(out,'G2a',r)
    pools=[]
    for arm in ARMS:
        p=out/'future_input'/arm/f'r{r:02d}'
        seq=(p/'encoded_oligos_all_32_groups.txt').read_bytes().splitlines()
        pools.append((seq,{k:seq[i*1500:(i+1)*1500] for i,k in enumerate(prefixes)}))
    evidence={}
    local_pos=[]
    for name,index_fields in (('samples/oligo_abundance_profile.csv',('global_oligo_index',)),
                                 ('fallback/oligo_abundance_profile.csv',('folder_prefix','folder_oligo_index'))):
        f=lambda x:tuple(x[k] for k in index_fields)
        old=unique(rows(baseline/name),f,None,name)
        new=unique(rows(candidate/name),f,set(old),name)
        need(len(old)==48000,'48,000 abundance slots '+name,'STOP_G2_RESERVED_PAIRING')
        positive={}
        for k,x in old.items():
            y=new[k]
            if len(k)==1:
                n=int(k[0])
                need(1<=n<=48000,'file abundance index')
                a,g=pools[0][0][n-1],pools[1][0][n-1]
                if x['is_local']=='1' and float(x['raw_abundance_weight'])>0:
                    positive[x['barcode']]=positive.get(x['barcode'],0)+1
            else:
                p,n=k; n=int(n)
                need(p in prefixes and 1<=n<=1500,'folder abundance index')
                a,g=pools[0][1][p][n-1],pools[1][1][p][n-1]
                if float(x['raw_abundance_weight'])>0: positive[p]=positive.get(p,0)+1
            need(x['sequence'].encode('ascii')==a and y['sequence'].encode('ascii')==g and
                 pruned(x,{'sequence'})==pruned(y,{'sequence'}),
                 f'paired abundance and slot binding r{r} {name} {k}','STOP_G2_RESERVED_PAIRING')
        count_field='positive_local_strands' if len(index_fields)==1 else 'positive_folder_strands'
        for barcode in b:
            p=barcode if len(index_fields)==1 else barcode[:3]
            need(int(b[barcode][count_field])==int(c[barcode][count_field])==positive.get(p,0),
                 f'ceiling positive slot count {r} {barcode} {count_field}','STOP_G2_RESERVED_PAIRING')
        evidence[name]=48000
    return evidence

def pair(out,keys,prefixes,g0,g2):
    comparison=[]
    flags={}
    profiles={}
    required=True
    totals=dict(N=0,local_equal=0,global_equal=0,equation_order_equal=0)
    by_family=[]
    for r in FAMS:
        a,b,early,_,bc=g0[r]
        x,y,other,_,cc=g2[r]
        need(set(a)==set(x) and early==other,'exact Stage 2 participant/early key sets r'+str(r),'STOP_G2_RESERVED_PAIRING')
        profiles[str(r)]=paired_profiles(out,r,prefixes,bc,cc)
        by=dict(r=r,N=0,local_equal=0,global_equal=0,equation_order_equal=0)
        for k in sorted(a):
            old,new=a[k],x[k]
            f0,f1=ids(old,'file_rows'),ids(new,'file_rows')
            p0,p1=ids(old,'folder_rows'),ids(new,'folder_rows')
            o0,o1=ids(old,'equation_order'),ids(new,'equation_order')
            l0,l1={n for n in p0 if n<=1296},{n for n in p1 if n<=1296}
            g0set,g1set={n for n in p0 if n>1296},{n for n in p1 if n>1296}
            same_file=set(f0)==set(f1)
            same_consume=b[k]['folder_reads_used']==y[k]['folder_reads_used']
            required &= same_file and same_consume
            by['N']+=1
            by['local_equal']+=l0==l1
            by['global_equal']+=g0set==g1set
            by['equation_order_equal']+=o0==o1
            bar,t,h=k
            join=lambda x:' '.join(map(str,sorted(x)))
            comparison.append(dict(r=r,prefix=bar[:3],barcode=bar,trial=t,folder_rsn=h,
              file_row_set_equal=int(same_file),folder_read_counter_equal=int(same_consume),
              local_set_equal=int(l0==l1),global_set_equal=int(g0set==g1set),equation_order_equal=int(o0==o1),
              local_G0_only=join(l0-l1),local_G2a_only=join(l1-l0),
              global_G0_only=join(g0set-g1set),global_G2a_only=join(g1set-g0set),
              file_G0_only=join(set(f0)-set(f1)),file_G2a_only=join(set(f1)-set(f0)),
              file_order_equal=int(f0==f1),folder_order_equal=int(p0==p1),
              G0_file_duplicates=len(f0)-len(set(f0)),G2a_file_duplicates=len(f1)-len(set(f1)),
              G0_folder_duplicates=len(p0)-len(set(p0)),G2a_folder_duplicates=len(p1)-len(set(p1)),
              G0_crc_pass_clusters=b[k]['crc_pass_clusters'],G2a_crc_pass_clusters=y[k]['crc_pass_clusters'],
              G0_folder_consumed=b[k]['folder_reads_used'],G2a_folder_consumed=y[k]['folder_reads_used'],
              row_difference_cause='UNKNOWN' if (p0!=p1 or f0!=f1 or o0!=o1) else 'NONE'))
        for k in totals: totals[k]+=by[k]
        by_family.append(by)
        for n,p,barcode,t in sorted(keys):
            if r==n:
                flags[n,p,barcode,t]=True
    table=out/'STAGE2_ROW_PAIRING.csv'
    csvout(table,comparison)
    n=totals['N']
    jsonout(out/'PAIRING_SUMMARY.json',dict(status='PASS' if required else 'FAIL',stage1_pairs=288,
          stage1_tables_reads_and_consensus_byte_match=True,file_rows_and_folder_read_counters_equal=bool(required),
          abundance_and_slot_evidence=profiles,per_family=by_family,**totals,
          local_ratio=totals['local_equal']/n,global_ratio=totals['global_equal']/n,
          designer_addendum_03_ratios_reference={'local_99_percent':100*totals['local_equal']>=99*n,
                                                'global_98_percent':100*totals['global_equal']>=98*n},
          scope='The reserved frozen gate is unchanged; Global admitted-row differences are observational.',
          stage2_raw_channel_reads_or_crc_strings_retained=False,
          stage2_row_evidence_sha256=sha(table)))
    need(required,'file rows or consumption counter differs; see STAGE2_ROW_PAIRING.csv','STOP_G2_RESERVED_PAIRING')
    csvout(out/'PAIRING_FLAGS_288.csv',[dict(r=r,prefix=p,barcode=b,trial=t,local_and_crn_PASS=int(flags[k]))
                                          for k in sorted(flags) for r,p,b,t in (k,)])
    return flags

def summaries(out,keys,g0,g2):
    answer=[]
    failures=[]
    for r in (*FAMS,0):
        units=[k for k in sorted(keys) if r==0 or k[0]==r]
        for a,vals in zip(ARMS,(g0,g2),strict=True):
            tails=[vals[k][0] for k in units]
            m=lambda h:sum(min(h,t if t is not None else h) for t in tails)
            answer.append(dict(r=r if r else 'ALL',arm=a,N=len(units),sum_min_7=m(7),M7_read=1000*m(7)/len(units),
                  sum_min_15=m(15),M15_read=1000*m(15)/len(units),tau_INF=sum(t is None for t in tails)))
        b,c=answer[-2:]
        c['delta_M7_vs_G0_read']=1000*(c['sum_min_7']-b['sum_min_7'])/len(units)
        b['delta_M7_vs_G0_read']=0
    for k in sorted(keys):
        r,p,b,t=k
        if g0[k][0] is None or g2[k][0] is None or g0[k][1]!=g2[k][1]:
            failures.append(dict(r=r,prefix=p,barcode=b,trial=t,G0_tau=label(g0[k][0]),G2a_tau=label(g2[k][0]),
                                 G0_ceiling=g0[k][1],G2a_ceiling=g2[k][1]))
    csvout(out/'FAMILY_AND_TOTAL_METRICS.csv',answer)
    csvout(out/'FAILURE_AND_CEILING_DIFFERENCES.csv',failures,
           ['r','prefix','barcode','trial','G0_tau','G2a_tau','G0_ceiling','G2a_ceiling'])
