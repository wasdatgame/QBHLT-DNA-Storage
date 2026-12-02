from canonical import *
import math,collections,itertools
import numpy as np
def profile_hash(path,columns):
    out=hashlib.sha256()
    with path.open(encoding='utf-8-sig',newline='') as f:
        for row in csv.DictReader(f):out.update(('\t'.join(row[k] for k in columns)+'\n').encode())
    return out.hexdigest()
def audit_crn():
    audit=[];effective=[]
    def pair(kind,r,t,p,vals,method):
        audit.append(dict(component=kind,r=r,t=t,scope=p,A=vals[0],B=vals[1],exact=vals[0]==vals[1],method=method))
    for r in (1,2,3):
        for g in G:
            roots=[P/f'batches/encode_{a}/artifact/r{r:02d}'/g for a in 'AB']
            def gh(pt):
                raw=next(pt.glob('H_*.txt')).read_bytes().splitlines(keepends=True)
                return hashlib.sha256(b''.join(x for x in raw if int(x.split()[0])>1296)).hexdigest()
            pair('global_graph',r,'',g,[gh(pt) for pt in roots],'SHA256 native global H rows')
            pair('global_oligos',r,'',g,[hashlib.sha256(b''.join((pt/f'encoded_oligos_{g}.txt').read_bytes().splitlines(keepends=True)[1296:])).hexdigest() for pt in roots],'SHA256 in row order')
            for s in 'ATC':
                pair('source',r,'',g+s,[sha(pt/f'source_{g}{s}.txt') for pt in roots],'source bytes')
        for t in (1,2,3):
            vals={}
            for a in 'AB':
                job=f'r{r:02d}_t{t:02d}';out=P/f'batches/decode_{a}/science'/job;log=P/f'batches/decode_{a}/logs'/job
                vals[a]={}
                for stage in ('sample','fallback'):
                    rec=load(log/(stage+'.json'));args=rec['argv']
                    expected=poolseed('PILOT','SAMPLING',r,t)
                    require(rec['manifest_uint32']==expected==rec['actual_decoder_seed']==flag(args,'--seed'),'STOP_WRAPPER_SEED_INJECTION_MISMATCH')
                    cfg={k:flag(args,k) for k in ('--seed','--bias-seed','--sub-rate','--ins-rate','--del-rate','--weight-mean','--bias-multiplier','--file-sigma-mean','--file-sigma-sd','--file-sigma-min','--file-sigma-max','--workers')}
                    vals[a][stage+'_args']=json.dumps(cfg,sort_keys=True)
                    msg=next(x for x in (log/(stage+'.stdout')).read_text(encoding='utf-8').splitlines() if x.startswith('[BIAS]' if stage=='sample' else '[START]'))
                    token='truncated_normal(mean=1.05,sd=0.15,range=[0.8,1.3])' if stage=='sample' else 'truncated_normal(1.05,0.15,[0.8,1.3])'
                    require(token in msg and 'seed=20260819' in msg,'STOP_ABUNDANCE_CONDITION_MISMATCH')
                    effective.append(dict(arm=a,r=r,t=t,stage=stage,native_effective_config_line=msg,passed_fields=vals[a][stage+'_args'],H_max=15000,logged_as_passed_value='CLI fields not echoed by parent; native line also retained'))
                vals[a]['local_abundance']=profile_hash(out/'samples/oligo_abundance_profile.csv',['global_oligo_index','barcode','base_file_sigma','file_bias_sigma','raw_abundance_weight','within_local_sampling_probability'])
                vals[a]['folder_abundance']=profile_hash(out/'fallback/oligo_abundance_profile.csv',['folder_prefix','folder_oligo_index','barcode','base_file_sigma','file_bias_sigma','raw_abundance_weight','within_folder_sampling_probability'])
                vals[a]['local_stream_summaries']=profile_hash(out/'samples/manifest_all.csv',['barcode','trial','seed','source_pool_oligos','read_count','unique_source_oligos','source_count_mean','source_count_std','substitutions','deletions','insertions','original_base_count','output_base_count'])
            for component in vals['A']:
                pair(component,r,t,'96 files',[vals[a][component] for a in 'AB'],'Native profiles/summary and actual CLI. Per-draw stream identity supported by frozen D1 contract for equal seeds, barcodes, weights and trial.')
    table(P/'PILOT_CRN_CHECK.csv',audit);table(P/'PILOT_EFFECTIVE_CONFIG.csv',effective)
    return all(x['exact'] for x in audit)
def main():
    require((P/'PILOT_DETERMINISM.csv').is_file(),'STOP_PILOT_INCOMPLETE replay')
    dump(P/'analysis_started.json',dict(at=utc(),canonical_batches_complete=True))
    crn=audit_crn()
    costs={};tau={};checkpoints=[];rev=[]
    for arm in 'AB':
        for r,t in itertools.product(range(1,4),repeat=2):
            root=P/f'batches/decode_{arm}/science/r{r:02d}_t{t:02d}'
            loc=rows(root/'local/decode_results_all.csv');fb=rows(root/'fallback/fallback_per_trial.csv')
            lookup={(x['barcode'],int(x['folder_rsn'])):x for x in fb}
            require(len(loc)==96 and {x['barcode'] for x in loc}=={g+s for g in G for s in 'ATC'} and all(x['trial']=='1' for x in loc+fb),'STOP_PILOT_INCOMPLETE')
            require(len(lookup)==len(fb) and set(lookup)=={(x['barcode'],h) for x in loc if x['success']=='0' for h in range(1000,15001,1000)},'STOP_PILOT_INCOMPLETE fallback')
            for x in loc:
                b=x['barcode'];local=int(x['success']);prev=0;first=None
                for h in range(0,15001,1000):
                    succ=local if h==0 or local else int(lookup[b,h]['fallback_success'])
                    if succ and first is None:first=h//1000
                    checkpoints.append(dict(arm=arm,prefix=b[:3],file=b,r=r,t=t,internal_trial=1,H=h,success=succ,path='local' if not h else ('absorbed_local_success' if local else 'native_fallback')))
                    if prev==1 and succ==0:rev.append(dict(arm=arm,prefix=b[:3],file=b,r=r,t=t,H_previous=h-1000,H=h))
                    prev=succ
                tau[arm,b,r,t]=first
                costs[arm,b,r,t]=5000+1000*first if first is not None else 20000
    raw=[];means=[];X=np.zeros((32,3,3,3),float)
    for i,g in enumerate(G):
        for j,s in enumerate('ATC'):
            b=g+s
            for r,t in itertools.product(range(1,4),repeat=2):
                ac,bc=costs['A',b,r,t],costs['B',b,r,t]
                raw.append(dict(prefix=g,file=b,r=r,t=t,tau_A=tau['A',b,r,t] if tau['A',b,r,t] is not None else 'INF',tau_B=tau['B',b,r,t] if tau['B',b,r,t] is not None else 'INF',R_A=ac,R_B=bc,D_A_minus_B=ac-bc))
                X[i,j,r-1,t-1]=ac-bc
    Y=X.mean(axis=1)
    for i,g in enumerate(G):
        for r,t in itertools.product(range(1,4),repeat=2):means.append(dict(prefix=g,r=r,t=t,Y=float(Y[i,r-1,t-1])))
    require(len(raw)==864 and len(means)==288 and len(checkpoints)==27648,'STOP_PILOT_INCOMPLETE')
    table(P/'PILOT_CHECKPOINTS.csv',checkpoints);table(P/'PILOT_RAW.csv',raw);table(P/'PILOT_PREFIX_MEAN.csv',means)
    monotone=[]
    for a in 'AB':
        group=[x for x in rev if x['arm']==a]
        monotone.append(dict(arm=a,transitions=len(group),affected_units=len({(x['file'],x['r'],x['t']) for x in group}),first_examples=json.dumps(group[:5])))
    table(P/'PILOT_MONOTONICITY_SANITY.csv',monotone)
    if rev:table(P/'reversal_events.csv',rev)
    n_P,n_R,n_T=Y.shape
    grand=Y.mean();yp=Y.mean(axis=(1,2));ypr=Y.mean(axis=2)
    ss_p=float(n_R*n_T*np.sum((yp-grand)**2));ss_r=float(n_T*np.sum((ypr-yp[:,None])**2));ss_t=float(np.sum((Y-ypr[:,:,None])**2))
    total=float(np.sum((Y-grand)**2));error=abs(ss_p+ss_r+ss_t-total)
    require(np.isclose(ss_p+ss_r+ss_t,total,rtol=1e-12,atol=1e-7),'STOP_ANOVA_SS_IDENTITY')
    anova=[dict(source=name,SS=ss,df=df,MS=ss/df) for name,ss,df in [('prefix',ss_p,31),('seed_within_prefix',ss_r,64),('trial_within_seed',ss_t,192)]]
    table(P/'PILOT_ANOVA_PREFIX_SCALE.csv',anova)
    mp,mr,mt=[x['MS'] for x in anova]
    ra=(mp-mr)/9;rg=(mr-mt)/3
    Ahat=max(0.,ra);gpl=max(0.,rg);sg=3*gpl;st=3*mt
    components=[dict(component=k,raw=v,truncated=max(0.,v),was_negative=v<0,method='PREFIX_SCALE_NESTED_ANOVA_EXACT_FORMULA') for k,v in [('Ahat',ra),('sigma_g2_pl',rg),('sigma_t2_pl',mt),('sigma_g2',3*rg),('sigma_t2',3*mt)]]
    table(P/'PILOT_VARIANCE_COMPONENTS.csv',components)
    # Descriptive nested file decomposition; not passed to the selection routine.
    xp=X.mean(axis=(1,2,3));xf=X.mean(axis=(2,3));xr=X.mean(axis=3)
    desc=[('prefix',27*np.sum((xp-X.mean())**2),31),('file|prefix',9*np.sum((xf-xp[:,None])**2),64),('graph|file',3*np.sum((xr-xf[:,:,None])**2),192),('trial|graph',np.sum((X-xr[:,:,:,None])**2),576)]
    fms=[float(v/df) for _,v,df in desc];fc=[(fms[0]-fms[1])/27,(fms[1]-fms[2])/9,(fms[2]-fms[3])/3,fms[3]]
    table(P/'PILOT_FILE_LEVEL_ANOVA_DESCRIPTIVE.csv',[dict(source=k,SS=float(v),df=df,MS=m,raw_component=rawv,truncated_component=max(0.,rawv),used_for_selection=False) for (k,v,df),m,rawv in zip(desc,fms,fc)])
    timing=[];summary=[];rawtiming=[]
    for arm in 'AB':
        batch={}
        for stage in ('encode','decode'):
            bd=P/f'batches/{stage}_{arm}';rec=load(bd/'complete.json');batch[stage]=rec['wall_seconds']
            timing.append(rec)
            for p in sorted((bd/'logs').rglob('*.json')):
                q=load(p);rawtiming.append(dict(arm=arm,batch=stage,r=q['r'],t=q.get('t'),prefix=q.get('prefix','ALL32'),stage=q['stage'],start=q['start'],end=q['end'],wall_seconds=q['elapsed_seconds'],exit_code=q['exit_code'],job_log=str(p)))
        summary.append(dict(arm=arm,T_enc_batch_seconds=batch['encode'],T_dec_batch_seconds=batch['decode'],E_seconds_per_family=batch['encode']/3,D_seconds_per_family_trial=batch['decode']/9))
    table(P/'PILOT_TIMING_RAW.csv',rawtiming);table(P/'PILOT_TIMING_BATCHES.csv',timing);table(P/'PILOT_COST_SUMMARY.csv',summary)
    grid=[]
    for S in range(8,65):
        for T in range(3,65):
            ca,cb=[S*x['E_seconds_per_family']+S*T*x['D_seconds_per_family_trial'] for x in summary]
            grid.append(dict(S=S,T=T,SE=math.sqrt((Ahat+sg/(3*S)+st/(3*S*T))/32),Cost_A_seconds=ca,Cost_B_seconds=cb,max_cost_seconds=max(ca,cb),feasible=max(ca,cb)<=21600))
    table(P/'ST_FEASIBLE_GRID.csv',grid)
    dump(P/'planning_audit.json',dict(total_SS=total,component_SS_sum=ss_p+ss_r+ss_t,absolute_SS_identity_error=error,paired_rows=864,prefix_rows=288,checkpoint_rows=len(checkpoints),CRN_status='CRN_FULL_INPUT_CONTRACT_VERIFIED' if crn else 'PILOT_CRN_DEVIATION',monotonicity_reversal_count=len(rev),affected_units=sum(x['affected_units'] for x in monotone)))
    files=['PILOT_RAW.csv','PILOT_PREFIX_MEAN.csv','PILOT_ANOVA_PREFIX_SCALE.csv','PILOT_VARIANCE_COMPONENTS.csv','PILOT_COST_SUMMARY.csv','ST_FEASIBLE_GRID.csv','scheduler_spec.json','PILOT_CHECKPOINTS.csv','PILOT_TIMING_BATCHES.csv','PILOT_MONOTONICITY_SANITY.csv','PILOT_CRN_CHECK.csv','planning_audit.json']
    table(P/'ST_SELECTION_INPUT_HASHES.csv',[dict(role=n,path=str(P/n),sha256=sha(P/n),bytes=(P/n).stat().st_size) for n in files])
    (P/'ST_SELECTION_INPUT_HASHES.sha256').write_text(sha(P/'ST_SELECTION_INPUT_HASHES.csv'),encoding='ascii')
    print('ANOVA SS identity PASS; all selection inputs sealed. Selection has not executed.')
if __name__=='__main__':
    try:main()
    except Exception as e:
        dump(P/'planning_STOP.json',dict(at=utc(),reason=str(e)));raise
