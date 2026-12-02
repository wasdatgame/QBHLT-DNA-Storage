from common import *
from score_driver import cli

PAIR_STOP='STOP_PAIRING_OR_DISTRIBUTION_ERROR'
G0_STOP='STOP_G0_REGRESSION_MISMATCH'

def audit_path(arm,r):
    return OUT/'score_traces'/arm/f'{family(r)}.csv'

def key(x):
    return int(x['r']),x['prefix'],x['barcode'],int(x['trial'])

def cell_keys(r):
    return {(b,t) for n,_,b,t in read_keys() if n==r}

def prescore_code(arm):
    return G0_STOP if arm=='G0' else PAIR_STOP

def indexed(p,r):
    return unique(rows(p),lambda x:(x['barcode'],int(x['trial'])),cell_keys(r))

def remove_fields(rec,fields):
    return {k:v for k,v in rec.items() if k not in fields}

def check_stage1(arm,r,repeat,ref):
    home=raw(arm,r,repeat)
    old=legacy_measure(r)/'scratch' if arm=='G0' else raw('G0',r)
    files=(('local/decode_results_all.csv',{'input_file'}),
           ('clustered/summary_all.csv',{'input_file','crc_pass_consensus_file','clusters_file'}))
    evidence=[]
    for name,paths in files:
        newrows,oldrows=indexed(home/name,r),indexed(old/name,r)
        for k,x in newrows.items():
            need(remove_fields(x,paths)==remove_fields(oldrows[k],paths) and
                 int(x['sampling_number'])==5000 and int(x.get('total_reads',5000))==5000,
                 f'{arm} r{r} {k} {name} Stage1 differs',prescore_code(arm))
    for b,t in sorted(cell_keys(r)):
        consensus=f'clustered/{b}/sampling_5000/sample_{t:03d}_crc_passed_consensus.txt'
        sample=f'samples/{b}/sampling_5000/sample_{t:03d}.txt'
        crca,crcb=sha(home/consensus),sha(old/consensus)
        sha_a,sha_b=sha(home/sample),sha(old/sample)
        need(crca==crcb and sha_a==sha_b,f'{arm} r{r} {b} Stage1 read/consensus bytes differ',prescore_code(arm))
        evidence.append(dict(barcode=b,trial=t,read_budget=5000,cluster_total_reads=5000,
                     stage1_read_sha256=sha_a,stage1_consensus_sha256=crca))
    writecsv(home/'STAGE1_IDENTITY.csv',evidence)

def checkpoint_key(x):
    return x['barcode'],int(x['trial']),int(x['folder_rsn'])

def ids(x,f):
    seq=[int(s) for s in x[f].split()]
    need(all(1<=v<=1500 for v in seq),f'slot bounds {f}',PAIR_STOP)
    return seq

def audited_trace(arm,r):
    home=raw(arm,r)
    stage=indexed(home/'local/decode_results_all.csv',r)
    need(all(x['success'] in ('0','1') for x in stage.values()),'invalid Stage1 status')
    wanted={(b,t,h) for (b,t),x in stage.items() if x['success']=='0' for h in DEPTHS}
    trace=unique(rows(tracefile(arm,r)),checkpoint_key,wanted)
    per=unique(rows(home/'fallback/fallback_per_trial.csv'),checkpoint_key)
    start={k for k,v in stage.items() if v['success']=='1'}
    for k in set(per)-wanted:
        b,t,h=k
        d=per[k]
        need((b,t) in start and d['file_success']=='1' and d['fallback_attempted']=='0'
             and int(d['folder_reads_used'])==0,f'{arm} r{r} unexpected native output key {k}')
    need(wanted<=set(per) and
         {k[:2] for k in set(per)-wanted}<=start,'per-trial output coverage')
    for k,x in trace.items():
        d=per[k]
        need(d['file_success']=='0' and d['fallback_attempted']=='1' and int(d['file_rsn'])==5000 and
             int(d['folder_reads_used'])==k[2] and d['fallback_success']==x['fallback_success'] and
             all(d[f]==x[f] for f in ('equations_used','recovered_all_symbols','recovered_target_symbols')),
             f'{arm} r{r} inconsistent counters {k}',prescore_code(arm))
        f,folder,order=(ids(x,n) for n in ('file_rows','folder_rows','equation_order'))
        need(set(order)==set(f)|set(folder) and len(order)==int(x['equations_used']),
             f'{arm} r{r} equation/order mismatch {k}',prescore_code(arm))
    return trace,per,start

def ceiling(arm,r):
    wanted={b for b,_ in cell_keys(r)}
    p=raw(arm,r)/'ceiling/ceiling.csv'
    ret=unique(rows(p),lambda x:x['file'],wanted)
    for b,d in ret.items():
        need(d['prefix']==b[:3] and d['BP_possible'] in ('0','1') and int(d['target_count'])==288,
             f'{arm} r{r} ceiling schema/key {b}')
    return ret

def normalize_trace(arm):
    out=OUT/'score_traces'/arm
    out.mkdir(parents=True)
    for r in FAMILIES:
        p=audit_path(arm,r)
        shutil.copyfile(tracefile(arm,r),p)
        need(sha(p)==sha(tracefile(arm,r)),'normalizer trace bytes')
    out=OUT/f'{arm}_TAU_576.csv'
    cli('trace_to_tau_'+arm,'g2_trace_to_tau.py',[
        '--manifest',PK/'DESIGN_UNIT_KEYS_576.csv','--g0-reference',PK/'G0_REFERENCE_TAU_576.csv',
        '--trace-dir',OUT/'score_traces'/arm,'--arm',arm,'--out',out])
    return out

def audit_g0():
    stats=[]
    for r in FAMILIES:
        new,per,start=audited_trace('G0',r)
        meta=plan()['r_metadata'][str(r)]
        prior=Path(meta['original_trace'])
        ref=unique(rows(prior),checkpoint_key,set(new))
        before=unique(rows(Path(meta['old_per_trial'])),checkpoint_key,set(per))
        for k in new: need(new[k]==ref[k],f'r{r} G0 trace {k}',G0_STOP)
        for k in per: need(per[k]==before[k],f'r{r} G0 per-trial metrics {k}',G0_STOP)
        need(list(new)==list(ref) and list(per)==list(before),f'r{r} G0 checkpoint order',G0_STOP)
        c=ceiling('G0',r)
        old_path=RB/'ceiling'/f'r{r:02d}'/'ceiling.csv'
        old_audit=rd(old_path.with_name('COMPLETE.json'))
        old_digest=sha(old_path)
        need(old_audit['hashes']['ceiling.csv']==old_digest,f'r{r} old ceiling receipt',G0_STOP)
        old=unique(rows(old_path),lambda x:x['file'],set(c))
        for b,x in c.items(): need(x['BP_possible']=='1' and x==old[b],f'r{r} G0 ceiling {b}',G0_STOP)
        stats.append(dict(r=r,tau_units=96,stage1_success=len(start),checkpoints=len(new),
             old_trace_sha256=sha(prior),new_trace_sha256=sha(tracefile('G0',r)),ceiling_pass=96,
             old_ceiling_sha256=old_digest,ceiling_sha256=sha(raw('G0',r)/'ceiling/ceiling.csv')))
    g0=normalize_trace('G0')
    gate('baseline',g0)
    need({key(x):x['tau'] for x in rows(g0)}=={key(x):x['tau'] for x in rows(PK/'G0_REFERENCE_TAU_576.csv')},
         'G0 tau keys or values',G0_STOP)
    writej(OUT/'G0_REGRESSION.json',dict(status='PASS',tau_match=576,ceiling_all_one=576,
          checkpoint_rows=sum(x['checkpoints'] for x in stats),details=stats))

def gate(mode,g0):
    args=['--mode',mode,'--manifest',PK/'DESIGN_UNIT_KEYS_576.csv',
          '--reference',PK/'G0_REFERENCE_TAU_576.csv','--g0',g0]
    if mode=='design':
        args+=['--tau',OUT/'ALL_ARM_TAU_1728.csv','--encoding',OUT/'ENCODING_OUTCOME_576.csv',
               '--ceiling',OUT/'CEILING_1728.csv','--pairing',OUT/'G2_PAIRING_1152.csv']
    out=OUT/('G2_SCORE_GATE.json' if mode=='design' else 'G0_TAU_GATE.json')
    cli('gate_'+('G0' if mode=='baseline' else 'design'),'g2_design_gate.py',args+['--out',out])
    return out

def hfile(arm,r,p):
    files=sorted((source_root(arm,r)/p).glob('H_*.txt'))
    need(len(files)==1,f'H path {arm}, {r}, {p}')
    return files[0]

def local_h(arm,r,p):
    return [s for s in hfile(arm,r,p).read_text(encoding='ascii').splitlines() if int(s.split()[0])<=1296]

def pool(arm,r,p=None):
    enc=source_root(arm,r)
    return (enc/(f'{p}/encoded_oligos_{p}.txt' if p else 'encoded_oligos_all_32_groups.txt')).read_text(encoding='ascii').splitlines()

def profile_compatible(arm,r,ceils):
    home=raw(arm,r)
    base=raw('G0',r)
    for path,cols,expected in (
            ('samples/oligo_abundance_profile.csv',('global_oligo_index',),48000),
            ('fallback/oligo_abundance_profile.csv',('folder_prefix','folder_oligo_index'),48000)):
        def profile(d):
            return unique(rows(d/path),lambda x:tuple(x[n] for n in cols))
        a,b=profile(home),profile(base)
        need(len(a)==len(b)==expected and a.keys()==b.keys(),f'{arm} r{r} profile coverage {path}',PAIR_STOP)
        as_pool,bs_pool=pool(arm,r),pool('G0',r)
        as_by_prefix={p:as_pool[i*1500:(i+1)*1500] for i,p in enumerate(plan()['prefixes'])}
        bs_by_prefix={p:bs_pool[i*1500:(i+1)*1500] for i,p in enumerate(plan()['prefixes'])}
        positive={}
        for k,x in a.items():
            y=b[k]
            if len(k)==1:
                n=int(k[0]); need(1<=n<=48000,f'{arm} profile position',PAIR_STOP)
                sx,sy=as_pool[n-1],bs_pool[n-1]
            else:
                p,n=k; n=int(n)
                need(p in as_by_prefix and 1<=n<=1500,f'{arm} folder profile position',PAIR_STOP)
                sx,sy=as_by_prefix[p][n-1],bs_by_prefix[p][n-1]
                positive[p]=positive.get(p,0)+(float(x['raw_abundance_weight'])>0)
            need(x['sequence']==sx and y['sequence']==sy and
                 remove_fields(x,{'sequence'})==remove_fields(y,{'sequence'}),
                 f'{arm} r{r} profile {k} {path}',PAIR_STOP)
        if positive:
            need(all(int(d['positive_folder_strands'])==positive[b[:3]] for b,d in ceils.items()),
                 f'{arm} r{r} fallback vs ceiling positive slots',PAIR_STOP)

def audit_repeats():
    p=plan()
    out={}
    for arm in ARMS[1:]:
        path1,path2=tracefile(arm,2),tracefile(arm,2,True)
        a,b=path1.read_bytes(),path2.read_bytes()
        first=next((i for i,(x,y) in enumerate(zip(a,b)) if x!=y),min(len(a),len(b))) if a!=b else None
        detail=None
        if first is not None:
            start=a.rfind(b'\n',0,first)+1
            detail=dict(byte_offset_zero_based=first,row_one_based=a.count(b'\n',0,first)+1,
                        column_one_based=a.count(b',',start,first)+1,
                        expected_hex=a[first:first+24].hex(),actual_hex=b[first:first+24].hex())
        out[arm]=dict(status='PASS' if a==b else 'FAIL',first_difference=detail,
             original_path=str(path1.relative_to(OUT)),replay_path=str(path2.relative_to(OUT)),
             original_sha256=ds(a),replay_sha256=ds(b),driver_sha256=sha(OUT/'score_driver.py'),
             trace_binary_sha256=TRACE_HASH,original_commands=p['commands'][arm+'/r02_t01'],
             repeat_commands=p['commands'][arm+'/r02_t01/repeat'],
             staged_input_manifest_sha256=sha(OUT/'ENCODING_STAGING_MANIFEST.csv'))
    writej(OUT/'G2_R02_REPLAY_BYTE_AUDIT.json',out)
    need(all(x['status']=='PASS' for x in out.values()),'r02 bytes differ; see replay audit',PAIR_STOP)

def audit_pairing():
    report,flags,ceiling_data,enc_data=[],[],[],[]
    totals={a:dict(N=0,local_equal=0,global_equal=0,stage1_success=0,order_difference=0) for a in ARMS[1:]}
    for r in FAMILIES:
        known,baseline,started=audited_trace('G0',r)
        for arm in ARMS:
            c=ceiling(arm,r)
            ceiling_data.extend(dict(arm=arm,r=r,prefix=b[:3],barcode=b,ceiling_success=x['BP_possible'])
                               for b,x in c.items())
            enc_data.extend(dict(arm=arm,r=r,prefix=p,encoding_success=1) for p in plan()['prefixes'])
            if arm=='G0':
                continue
            actual,per,success=audited_trace(arm,r)
            need(set(known)==set(actual) and success==started,
                 f'{arm} r{r} checkpoint participation',PAIR_STOP)
            for p in plan()['prefixes']:
                need(local_h(arm,r,p)==local_h('G0',r,p) and pool(arm,r,p)[:1296]==pool('G0',r,p)[:1296],
                     f'{arm} r{r} {p} local encoding mismatch',PAIR_STOP)
            profile_compatible(arm,r,c)
            totals[arm]['stage1_success']+=len(success)
            for b,t in sorted(cell_keys(r)):
                flags.append(dict(arm=arm,r=r,prefix=b[:3],barcode=b,trial=t,local_same=1,stage1_same=1,
                     read_rng_same=1,channel_rng_same=1,sampling_seed_same=1,slot_abundance_same=1,decoder_config_same=1))
            for k,v in actual.items():
                b,t,h=k
                u=known[k]
                fa,fb=ids(v,'file_rows'),ids(u,'file_rows')
                wa,wb=ids(v,'folder_rows'),ids(u,'folder_rows')
                ea,eb=ids(v,'equation_order'),ids(u,'equation_order')
                local_a,local_b={n for n in wa if n<=1296},{n for n in wb if n<=1296}
                global_a,global_b={n for n in wa if n>1296},{n for n in wb if n>1296}
                ok_file=set(fa)==set(fb)
                count_ok=per[k]['folder_reads_used']==baseline[k]['folder_reads_used']
                a=totals[arm];a['N']+=1
                a['local_equal']+=local_a==local_b
                a['global_equal']+=global_a==global_b
                a['order_difference']+=ea!=eb
                dif=fa!=fb or wa!=wb or ea!=eb or per[k]['crc_pass_clusters']!=baseline[k]['crc_pass_clusters']
                report.append(dict(arm=arm,r=r,prefix=b[:3],barcode=b,trial=t,folder_rsn=h,
                      local_equal=int(local_a==local_b),global_equal=int(global_a==global_b),
                      file_set_equal=int(ok_file),read_counter_equal=int(count_ok),order_equal=int(ea==eb),
                      g0_crc_clusters=baseline[k]['crc_pass_clusters'],g2_crc_clusters=per[k]['crc_pass_clusters'],
                      g0_folder_reads_used=baseline[k]['folder_reads_used'],g2_folder_reads_used=per[k]['folder_reads_used'],
                      local_g0_only=' '.join(map(str,sorted(local_b-local_a))),
                      local_g2_only=' '.join(map(str,sorted(local_a-local_b))),
                      global_g0_only=' '.join(map(str,sorted(global_b-global_a))),
                      global_g2_only=' '.join(map(str,sorted(global_a-global_b))),
                      file_g0_only=' '.join(map(str,sorted(set(fb)-set(fa)))),
                      file_g2_only=' '.join(map(str,sorted(set(fa)-set(fb)))),
                      g0_file_duplicates=len(fb)-len(set(fb)),g2_file_duplicates=len(fa)-len(set(fa)),
                      g0_folder_duplicates=len(wb)-len(set(wb)),g2_folder_duplicates=len(wa)-len(set(wa)),
                      file_raw_equal=int(fa==fb),folder_raw_equal=int(wa==wb),reason='UNKNOWN' if dif else '',
                      original_stage2_read_strings='NOT_DIRECTLY_RECORDED'))
    require_each=all(x['file_set_equal'] and x['read_counter_equal'] for x in report)
    results=OUT/'G2_ROW_SET_PAIRING_REPORT.csv'
    writecsv(results,report)
    for a in totals.values():
        n=a['N']
        a.update(pass_thresholds=n>0 and 100*a['local_equal']>=99*n and 100*a['global_equal']>=98*n,
                 local_ratio=a['local_equal']/n,global_ratio=a['global_equal']/n)
    ok=require_each and all(a['pass_thresholds'] for a in totals.values())
    writej(OUT/'G2_ROW_SET_PAIRING_SUMMARY.json',dict(status='PASS' if ok else 'FAIL',per_arm=totals,
           thresholds_percent={"local":99,"global":98},file_and_consumption_match=require_each,
           report_sha256=sha(results),design_keys_sha256=sha(PK/'DESIGN_UNIT_KEYS_576.csv'),
           n_scope='all Stage2 checkpoints in paired 576-key design per arm',
           stage2_raw_read_and_crc_status='NOT_VERIFIED'))
    need(ok,'row-set thresholds/file rows/read counters; see pairing report',PAIR_STOP)
    writecsv(OUT/'G2_PAIRING_1152.csv',flags)
    writecsv(OUT/'ENCODING_OUTCOME_576.csv',enc_data)
    writecsv(OUT/'CEILING_1728.csv',ceiling_data)
