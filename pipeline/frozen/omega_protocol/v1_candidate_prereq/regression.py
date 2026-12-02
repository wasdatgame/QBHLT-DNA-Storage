from gates import *
def regression():
    target=Q/'regression';runs=[]
    def record(name,result,expected):
        require(result==expected,name+' '+str(result));runs.append(dict(test=name,actual=result,expected=expected,passed=True))
    cfg=profile('FAILCLOSED_REGRESSION','A',1,'ACA',1,'NATIVE_RSD')
    for k in sorted(required):
        copy=cfg.copy();del copy[k]
        try:validate(copy);actual='UNEXPECTED_PASS'
        except RuntimeError as e:actual=str(e)
        record('missing_'+k,actual,missing)
    for layer in ['env','child_env','effective','cfg','cli']:
        c=cfg.copy();e=environment(c,target);eff=c.copy();x=N/'encoder/A/QBLT_encoding_96.exe'
        args=obj(refdir('A',1,'ACA')/'logs/encoder.json')['argv'].copy()
        if layer=='env':e['OMEGA_local_seed']='1'
        if layer=='child_env':e['BIAS_SEED']='123'
        if layer=='effective':eff['K_l']=1
        if layer=='cfg':c['selector']='FIRST_BP_SUCCESS'
        if layer=='cli':setarg(args,'--gseed',1)
        try:check_call(c,'encoder',args,e,eff,x);actual='UNEXPECTED_PASS'
        except RuntimeError as z:actual=str(z)
        record('mismatch_'+layer,actual,mismatch)
    def ref_rows(name,a):
        with (B/name).open(encoding='utf8',newline='') as f:
            return [z for z in csv.DictReader(f) if z['arm']==a and z['r']=='1' and z['prefix']=='ACA' and z['t']=='1']
    for a in 'AB':
        g='ACA';cfg=profile('FAILCLOSED_REGRESSION',a,1,g,1,'NATIVE_RSD')
        root=target/a;w=root/g;ref=refdir(a,1,g)
        require(encode(cfg,w)==0,'frozen regression encode')
        files=paths(w,g);record('encoding_'+a,[sha(p) for p in files],recorded(ref,paths(ref,g,True)))
        for s in 'ATC':shutil.copyfile(ref/f'source_{g}{s}.txt',w/f'source_{g}{s}.txt')
        shutil.copyfile(files[2],w/f'encoded_oligos_{g}.txt')
        dest=root/'decode'
        for stage in ['sample','cluster','local','fallback']:
            m=obj(B/f'units/H15000/{a}/r01_t01/logs/{stage}.json')
            args=m['argv'].copy();exe=Path(m['parent_path']);require(sha(exe)==m['parent_sha256'],'decoder identity')
            changes={'sample':{'--input-file':files[2],'--output-root':dest/'samples'},'cluster':{'--input-root':dest/'samples','--output-root':dest/'clustered'},'local':{'--clustered-root':dest/'clustered','--encoded-root':root,'--output-dir':dest/'local'},'fallback':{'--input-file':files[2],'--file-decode-results':dest/'local/decode_results_all.csv','--file-clustered-root':dest/'clustered','--encoded-root':root,'--output-dir':dest/'fallback'}}[stage]
            for key,v in changes.items():setarg(args,key,pos(v))
            if stage=='sample':setarg(args,'--expected-total',1500);args+=['--expected-local-barcodes','3']
            require(invoke(cfg,stage,args,exe,root/'logs')==0,'regression '+stage)
        loc=rows(dest/'local/decode_results_all.csv');fb={(x['barcode'],int(x['folder_rsn'])):x for x in rows(dest/'fallback/fallback_per_trial.csv')}
        cp=[];tt=[]
        for row in loc:
            bar=row['barcode'];key=dict(arm=a,r='1',prefix=g,file=bar,t='1')
            first=None;local=int(row['success'])
            for d in range(0,15001,1000):
                if local or d==0:
                    s=local;rec=row['recovered_symbols'];al='';eq=row['equations_used'];crc=row['crc_pass_consensus'];status='STAGE1' if d==0 else 'ABSORBED_LOCAL_SUCCESS'
                else:
                    z=fb[bar,d];s=int(z['fallback_success']);rec=z['recovered_target_symbols'];al=z['recovered_all_symbols'];eq=z['equations_used'];crc=z['crc_pass_clusters'];status='NATIVE_FALLBACK'
                if first is None and s:first=str(d//1000)
                cp.append(dict(**key,checkpoint=str(d),success=str(s),recovered_target=rec,recovered_all=al,equations_used=eq,CRC_pass=crc,decoder_status=status))
            tt.append(dict(**key,local_success=str(local),first_success_checkpoint=first or 'INF',tau=first or 'INF',H_final='15000',final_success=str(int(first is not None)),native_success_at_H_final=str(s)))
        for name,data in [('BASELINE_TAU.csv',tt),('BASELINE_CHECKPOINTS.csv',cp)]:
            keys=lambda x:(x['file'],int(x.get('checkpoint',0)))
            old=ref_rows(name,a)
            require(len(old)==len(data)==(3 if data is tt else 48) and sorted(old,key=keys)==sorted(data,key=keys),'Regression '+a+' '+name)
            record(a+' '+name,'IDENTICAL','IDENTICAL');table(root/name,data)
    table(Q/'FAIL_CLOSED_TEST_MANIFEST.csv',runs)
def stub_test():
    seen=[];evidence=[]
    def stub(cfg,w):
        w.mkdir(parents=True,exist_ok=False)
        if cfg['prefix']=='ACA':
            (w/'encoder.stderr').write_text('[local2][FATAL] all 5 encoding-seed attempts failed\n')
            return 1
        return 0
    def decode_spy(cfg,w):
        seen.append(cfg['prefix']);return 'DISPATCHED'
    for g in ('ACA','ACG'):
        cfg=profile('U5_FORCED_FAILURE_TEST','B',1,g,1,'NATIVE_RSD');w=Q/'u5'/g
        status=encode_or_route(cfg,w,stub,decode_spy,record_u5)
        if g=='ACA':
            tau=rows(w/'u5_tau.csv');cp=rows(w/'u5_checkpoints.csv');ce=rows(w/'u5_ceiling.csv')
            keys={(g+s,str(t)) for s in 'ATC' for t in range(1,14)}
            require(len(tau)==39 and {(z['file'],z['t']) for z in tau if z['tau']=='INF'}==keys and len(cp)==39*16 and {(z['file'],z['t'],int(z['checkpoint'])) for z in cp if z['success']=='0'}=={(f,t,h) for f,t in keys for h in range(0,15001,1000)} and len(ce)==3 and all(z['structural_success']=='0' for z in ce) and status=='PREFIX_FAILURE','U5')
        evidence.append(dict(r=1,prefix=g,status=status,decoder_called=g in seen,tau_INF_units=39 if g=='ACA' else 0,zero_checkpoints=624 if g=='ACA' else 0,ceiling_failures=3 if g=='ACA' else 0,scientific_sample=False))
    require(seen==['ACG'],'U5 isolation')
    table(Q/'U5_TEST_MANIFEST.csv',evidence)
if __name__=='__main__':
    for name,fn,out in [('FailClosed',regression,'FAIL_CLOSED_TEST_MANIFEST.csv'),('U5',stub_test,'U5_TEST_MANIFEST.csv')]:
        try:fn();log(name,'prerequisite copy','planned regression','PASS',{'manifest':sha(Q/out)})
        except BaseException as exc:log(name,'prerequisite copy',str(exc),'FAILED',{'implementation':sha(Q/'invocation.py')});raise

