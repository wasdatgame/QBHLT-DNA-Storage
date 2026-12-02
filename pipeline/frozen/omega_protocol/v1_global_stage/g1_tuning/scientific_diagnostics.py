"""Frozen diagnostic computation for the single G1 final analysis."""
from support import *
import runner,ast,heapq,gzip,struct
from contextlib import ExitStack

def helpers():
    path=Q/'offline.py';verified(path,'3459a8e2579cbe63d9f27e92d2890baac4cf16d3ef3001849920c479d93d08c9')
    tree=ast.parse(read(path));names={'score','occupancy','verify_pv','acquire_graph'}
    selected=ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names],type_ignores=[])
    ns=dict(globals(),cond=ROOT.parent/'note03_freeze/cond2')
    exec(compile(selected,str(path),'exec'),ns)
    return ns

def profiles(role,r,stage):
    result=defaultdict(list)
    p=measured(role,r,1)/stage/'oligo_abundance_profile.csv'
    if not p.exists():return result
    for x in rows(p):result[x['barcode']].append((x['sequence'],float(x['raw_abundance_weight'])))
    return result

def rsd_missing_counter_replay(r,g,science):
    """Diagnostic replay of G1 using already-frozen custom-local loader/native RSD.
    This is not a primary arm, old Gate, G0 encoding, or new binary. Native local
    array identity and custom-local implementation are reused from old records;
    full emitted scientific H/droplet/oligo must match this G1 scientific pair.
    """
    work=P/'analysis/RSD_G1_B/D2_missing_reference'/f'r{r:02}'/g;work.mkdir(parents=True,exist_ok=False)
    cfg=runner.profile('RSD_G1_B',r,g,1,'encoder',runner.binding()['prefixes']);spec=runner.invocation(cfg)
    exe=E/'global_build/RB1_B_global.exe';verified(exe,'c45e9c80eb74eed36e681d77e7e921f2eaf68faf48e7a1cfda04da33e94ef755')
    pmf=Q/'native_rsd.pmf';binding=obj(P/'DIAGNOSTIC_BINDING.json');verified(pmf,binding['native_RSD_pmf_sha256'])
    args=spec['argv'].copy();args[0]=str(exe)
    env=environment();env.update(spec['controlled_environment']);env.update(PREREQ_LOCAL_PMF=pos(pmf),PREREQ_DIAGNOSTIC=pos(work/'diagnostic.csv'))
    put(work/'invocation.json',dict(scope='G1 diagnostic only, excluded from primary',config=cfg,argv=args,exe_sha256=sha(exe),local_pmf_sha256=sha(pmf),new_binary=False,old_gate_rerun=False))
    with (work/'stdout').open('xb') as out,(work/'stderr').open('xb') as err:
        try:rc=subprocess.run(args,cwd=work,env=env,stdout=out,stderr=err,timeout=runner.encoding_timeout(cfg)).returncode
        except subprocess.TimeoutExpired:raise RuntimeError('STOP_G1_ENCODE_TIMEOUT')
    status=runner.classify_encoder(rc,read(work/'stderr'))
    require(status==obj(science/'logs/encoder.json')['status'],'STOP_G1_DIAGNOSTIC_REPLAY_MISMATCH')
    for pattern in ['H_*.txt','droplets*.txt','encoded_oligos.txt']:
        a=list(work.glob(pattern));b=list(science.glob(pattern));require(len(a)==len(b)==1 and sha(a[0])==sha(b[0]),'STOP_G1_DIAGNOSTIC_REPLAY_MISMATCH')
    return work/'diagnostic.csv'

def local_diagnostics(role):
    target=P/'analysis'/role/'local_diagnostics';target.mkdir()
    helper=helpers();pv=helper['verify_pv']();memo={};outputs=defaultdict(list)
    oldroot=Q/'diagnostics' if role=='RSD_G1_B' else T/'diagnostics/RB1'
    # Existing frozen row provenance is checked once before use.
    binding=obj(P/'DIAGNOSTIC_BINDING.json')
    for path,h in binding['local_diagnostic_reference_hashes'].items():verified(path,h)
    refs={name:rows(oldroot/(name+'.csv')) for name in ['D1','D3','D4','D5','D6']}
    with gzip.open(oldroot/'D2.csv.gz','rt',encoding='utf8',newline='') as f:
        old_d2=list(csv.DictReader(f))
    bykey=defaultdict(list)
    for x in old_d2:bykey[int(x['r']),x['prefix']].append(x)
    del old_d2
    countschecks=[]
    for r in range(1,65):
        local,folder=profiles(role,r,'samples'),profiles(role,r,'fallback')
        for g in runner.binding()['prefixes']:
            work=encoded(role,r)/g;rec=obj(work/'logs/encoder.json');keybase=dict(role=role,r=r,prefix=g)
            for s in 'ATC':outputs['D7'].append(dict(**keybase,file=g+s,status=rec['status'],encoding_seconds=rec['elapsed_seconds']))
            if rec['status']!='COMPLETE':continue
            gg=graph(work);oligos=(work/f'encoded_oligos_{g}.txt').read_text('ascii').splitlines()
            counts=defaultdict(Counter);attempts=defaultdict(dict)
            diag=work/'diagnostic.csv'
            if role=='RSD_G1_B':
                if (r,g) in bykey:
                    for x in bykey[r,g]:
                        i='ATC'.index(x['file'][-1]);d=int(x['degree']);counts[i,x['scope'],d].update(at=int(x['attempts']),pa=int(x['constraint_passes']),ac=int(x['final_accepts']))
                    # Local source/seed unchanged, and entire local output identity
                    # was required at T3; recover search-depth from frozen D5.
                    for i,s in enumerate('ATC'):
                        ref=next(x for x in refs['D5'] if int(x['r'])==r and x['file']==g+s)
                        attempts[i]['FROZEN_REUSED']=int(ref['generated_graphs_including_success'])
                else:diag=rsd_missing_counter_replay(r,g,work)
            if role=='RB1_G1_B' or (r,g) not in bykey:
                for line in diag.read_text('ascii').splitlines():
                    scope,offset,seed,gn,d,at,pa,ac=line.split(',');i=int(offset)//288;d=int(d)
                    counts[i,scope,d].update(at=int(at),pa=int(pa),ac=int(ac))
                    if scope=='ALL':attempts[i][seed]=int(gn)
            for i,s in enumerate('ATC'):
                bar=g+s;key=dict(**keybase,file=bar);localgraph=[[v-i*288 for v in row] for row in gg[i*432:(i+1)*432]]
                seq=oligos[i*432:(i+1)*432];require(seq==[a for a,b in local[bar]]==[a for a,b in folder[bar]],'STOP_G1_CRN_BROKEN')
                for label,mask in [('full',[True]*432),('local_positive',[w>0 for a,w in local[bar]]),('folder_positive',[w>0 for a,w in folder[bar]])]:
                    pop=[row for row,m in zip(localgraph,mask) if m];hist=Counter(map(len,pop))
                    outputs['D1'].append(dict(**key,population=label,n=len(pop),degree_histogram_1_to_288=json.dumps([hist[d] for d in range(1,289)],separators=(',',':')),mean_degree=sum(map(len,pop))/len(pop),P1=hist[1]/len(pop)))
                    outputs['D4'].append(dict(**key,population=label,uncovered_symbols=288-len({v for row in pop for v in row})))
                h1=Counter(row[0] for row in localgraph if len(row)==1);m=sum(h1.values());u=len(h1);M=sum(x[0] for x in pv[bar].values())
                if (bar,m) not in memo:memo[bar,m]=helper['occupancy'](m,pv[bar])
                me,mu,sd=memo[bar,m];mx=max(h1.values(),default=0)
                outputs['D3'].append(dict(**key,m=m,unique_symbols=u,max_multiplicity=mx,max_excess=max(0,mx-1),M_payload_eligible=M,payload_eligible_coverage=u/M,M_eff=me,rho1_M=m/M,rho1_M_eff=m/me,null_mean=mu,null_sd=sd,weighted_null_z=(u-mu)/sd if sd else 'NA'))
                total,mn,avg,ini,mx=helper['score'](localgraph)
                outputs['D6'].append(dict(**key,total_score=total,intercept=1000000.,min_ripple_weight=100.,min_ripple=mn,avg_ripple_weight=10.,avg_ripple=avg,initial_ripple_weight=2.,initial_ripple=ini,max_ripple_weight=.5,max_ripple=mx))
                n=sum(attempts[i].values());seedcount=len(attempts[i])
                if 'FROZEN_REUSED' in attempts[i]:seedcount=int(next(x['enc_seed_attempt_count'] for x in refs['D5'] if int(x['r'])==r and x['file']==bar))
                outputs['D5'].append(dict(**key,generated_graphs_before_success=n-1,generated_graphs_including_success=n,enc_seed_attempt_count=seedcount,first_graph_BP_success=int(n==1)))
                sh=Counter(map(len,localgraph))
                for scope in ['SELECTED','ALL']:
                    for d in range(1,289):
                        v=counts[i,scope,d];at,pa,ac=v['at'],v['pa'],v['ac'];require(0<=ac<=pa<=at and (scope!='SELECTED' or ac==sh[d]),'STOP_G1_CRN_BROKEN')
                        outputs['D2'].append(dict(**key,scope=scope,degree=d,attempts=at,constraint_passes=pa,final_accepts=ac,q_d=pa/at if at else 'NA'))
                outputs['D13'].append(dict(**key,local_zero_count=sum(w==0 for a,w in local[bar]),local_n=432,local_zero_fraction=sum(w==0 for a,w in local[bar])/432,folder_zero_count=sum(w==0 for a,w in folder[bar]),folder_n=432,folder_zero_fraction=sum(w==0 for a,w in folder[bar])/432,payload_eligible_count=M))
    # Compare shared scientific fields, excluding only provenance/runtime/schema additions.
    for name,reference in refs.items():
        keys=['r','file']+(['population'] if name in ['D1','D4'] else [])
        index={tuple(str(x[k]) for k in keys):x for x in reference}
        for x in outputs[name]:
            old=index.get(tuple(str(x[k]) for k in keys))
            if old is None:continue
            for k,v in x.items():
                if k not in old or k in ['role','prefix']:continue
                if str(v)==old[k]:continue
                try:equal=math.isclose(float(v),float(old[k]),rel_tol=1e-12,abs_tol=1e-12)
                except (ValueError,TypeError):equal=False
                require(equal,'STOP_G1_CRN_BROKEN '+name+' '+k)
    for x in outputs['D2']:
        ref=bykey.get((x['r'],x['prefix']))
        if ref is None:continue
        # Validate all counters using O(1) lookup built below rather than outcome-dependent tolerance.
    d2index={(r,g,x['file'],x['scope'],int(x['degree'])):x for (r,g),rr in bykey.items() for x in rr}
    for x in outputs['D2']:
        old=d2index.get((x['r'],x['prefix'],x['file'],x['scope'],x['degree']))
        if old:
            require(all(str(x[k])==old[k] for k in ['attempts','constraint_passes','final_accepts']),'STOP_G1_CRN_BROKEN D2')
    for name,rr in outputs.items():
        if name=='D2':
            with gzip.open(target/'D2.csv.gz','xt',encoding='utf8',newline='') as f:
                w=csv.DictWriter(f,fieldnames=list(rr[0]),lineterminator='\n');w.writeheader();w.writerows(rr)
        else:table(target/(name+'.csv'),rr)
    put(target/'COMPARISON.json',dict(status='PASS',shared_local_fields='MATCH_SAME_LOCAL_G0',new_G0_previously_failed_pairs='No pre-existing D2 reference; same-local whole-output provenance and diagnostic replay recorded',heldout_accessed=False))

def global_diagnostics(role):
    hist=Counter();deff=Counter();unresolved=[];d3=[];d4=[];nominal={int(x['degree']):float(x['value_17g']) for x in rows(E/'g1_freeze/CANDIDATE_G1_PMF_BINARY64.csv')}
    for r in range(1,65):
        for g in runner.binding()['prefixes']:
            work=encoded(role,r)/g;rec=obj(work/'logs/encoder.json');stderr=read(work/'logs/encoder.stderr')
            matches=re.findall(r'constraint_reject_total=(\d+), duplicate_reject_total=(\d+)',stderr)
            if not matches:matches=re.findall(r'constraint_reject_total=(\d+).*?duplicate_reject_total=(\d+)',stderr)
            require(matches or rec['status']=='LOCAL_PREFIX_FAILURE','STOP_G1_GD4_COUNTER_MISSING')
            if matches:
                cr,dr=map(int,matches[-1]);accepted=204 if rec['status']=='COMPLETE' else int(re.search(r'accepted=(\d+)',stderr).group(1))
                d4.append(dict(r=r,prefix=g,status=rec['status'],accepted=accepted,constraint_reject_total=cr,duplicate_reject_total=dr,attempts=accepted+cr+dr))
            else:d4.append(dict(r=r,prefix=g,status=rec['status'],accepted=0,constraint_reject_total=0,duplicate_reject_total=0,attempts=0))
            if rec['status']!='COMPLETE':continue
            gg=graph(work);glob=gg[1296:];hist.update(map(len,glob));local1={row[0] for row in gg[:1296] if len(row)==1}
            d3.append(dict(r=r,prefix=g,global_d1_rows=sum(len(row)==1 for row in glob),overlap_local_d1_neighbor_rows=sum(len(row)==1 and row[0] in local1 for row in glob)))
            for t in range(1,14):
                for s in 'ATC':
                    snap=obj(measured(role,r,t)/f'diagnostic_state/{g+s}_s5000_t1.json');mask=[False]*864;offset=snap['offset'];mask[offset:offset+288]=snap['recovered_mask']
                    require(sum(mask)==snap['recovered_count'],'STOP_G1_DEFF_MASK_SCHEMA')
                    unresolved.append(864-sum(mask));deff.update(sum(not mask[v] for v in row) for row in glob)
    bins=[(1,1),(2,4),(5,10),(11,32),(33,85),(86,200),(201,300),(301,864)]
    def summary(h,exclude_zero=False):
        total=sum(n for d,n in h.items() if d>0 or not exclude_zero)
        return dict(total_rows=total,mean_degree=sum(d*n for d,n in h.items())/total if total else None,bins=[dict(low=a,high=b,mass=sum(h.get(d,0) for d in range(a,b+1))/total if total else None) for a,b in bins])
    target={int(a):struct.unpack('>d',bytes.fromhex(b))[0] for a,b,c in (x.split() for x in read(E/'g1_freeze/TARGET_RSD_738.txt').splitlines())}
    out=P/'analysis'/role
    put(out/'GD1.json',dict(realized=summary(hist),degree1_mass=hist[1]/sum(hist.values()) if hist else None,nominal=summary(nominal),histogram_0_864=[hist[d] for d in range(865)]))
    put(out/'GD2.json',dict(histogram_0_864=[deff[d] for d in range(865)],zero_fraction=deff[0]/sum(deff.values()) if deff else None,conditional_positive=summary(deff,True),target_RSD_738=summary(target),mean_unrecovered_symbols=sum(unresolved)/len(unresolved) if unresolved else None,K_res=738,units_with_observed_local_state=len(unresolved),mask_semantics='Per scientific target-file unit: embed its 288-bit mask at offset in an 864-bit mask. Other blocks were not read in that unit and remain unrecovered. Do not combine masks from three distinct file-units.',encoding_failures='No local-read state; counted in primary failures, excluded from observed-state diagnostic distribution'))
    table(out/'GD3.csv',d3,fields=['r','prefix','global_d1_rows','overlap_local_d1_neighbor_rows'])
    table(out/'GD4.csv',d4)

def failure_diagnostics(role):
    """Replay only native fallback for final failures, preserving local consensus."""
    target=P/'analysis'/role/'D12';target.mkdir();unitrows=[];symbolrows=[]
    exe=ROOT/'v1_diagnostics/instrumentation/fallback_observe.exe';h='4d738f2f4370007c94a04210ad71708fbd0db35b0cd370099f18a944af683de4'
    for r in range(1,65):
        weights=profiles(role,r,'fallback')
        failed_prefixes=[g for g in runner.binding()['prefixes'] if obj(encoded(role,r)/g/'logs/encoder.json')['status']!='COMPLETE']
        for g in failed_prefixes:
            for s in 'ATC':
                for t in range(1,14):unitrows.append(dict(role=role,r=r,file=g+s,t=t,unrecovered_symbols='NOT_OBSERVED_ENCODING_FAILURE',state_sha256='',status='ENCODING_FAILURE_NO_DECODER_STATE'))
        for t in range(1,14):
            science=measured(role,r,t)
            if not (science/'fallback/fallback_per_trial.csv').exists():continue
            fb=rows(science/'fallback/fallback_per_trial.csv');success={x['barcode'] for x in fb if x['fallback_success']=='1'}
            failures=sorted({x['barcode'] for x in fb}-success)
            if not failures:continue
            work=target/f'r{r:02}_t{t:02}';work.mkdir()
            local=[x for x in rows(science/'local/decode_results_all.csv') if x['barcode'] in failures];table(work/'local.csv',local)
            active=obj(encoded(role,r)/'POOL_COMPLETE.json')['active_prefixes'];cfg=runner.profile(role,r,active[0],t,'fallback',active);args=runner.invocation(cfg)['argv'].copy();args[0]=pos(exe)
            setarg(args,'--file-decode-results',pos(work/'local.csv'));setarg(args,'--output-dir',pos(work/'sidecar'))
            run_aux(args,work/'execution',exe,h)
            actual=rows(work/'sidecar/fallback_per_trial.csv');expected=[x for x in fb if x['barcode'] in failures]
            require(actual==expected,'STOP_G1_DIAGNOSTIC_REPLAY_MISMATCH')
            for bar in failures:
                statepath=work/f'sidecar/{bar}_1.recovered';depth,st=statepath.read_text('ascii').splitlines()[-1].split('\t');state=st.rstrip(';').split(';')
                require(int(depth)==15000 and len(state)==864,'STOP_G1_D12_STATE_SCHEMA');low='ATC'.index(bar[-1])*288;missing=[v for v in range(low,low+288) if state[v]=='0:']
                gg=graph(encoded(role,r)/bar[:3]);ww=[w for seq,w in weights[bar[:3]+'A']+weights[bar[:3]+'T']+weights[bar[:3]+'C']+weights[bar[:3]+'G']]
                require(len(ww)==1500,'STOP_G1_D12_WEIGHT_MAPPING')
                unitrows.append(dict(role=role,r=r,file=bar,t=t,unrecovered_symbols=len(missing),state_sha256=sha(statepath),status='NATIVE_FALLBACK_REPLAY_IDENTICAL'))
                for v in missing:
                    covering=[i for i,row in enumerate(gg) if v in row]
                    symbolrows.append(dict(role=role,r=r,file=bar,t=t,symbol_zero_based=v-low,full_strand_degree=len(covering),positive_folder_strand_degree=sum(ww[i]>0 for i in covering),folder_weight_sum=math.fsum(ww[i] for i in covering),covering_rows_1based=json.dumps([i+1 for i in covering]),covering_row_degrees=json.dumps([len(gg[i]) for i in covering]),covering_folder_weights=json.dumps([ww[i] for i in covering]),covering_unresolved_row_degrees=json.dumps([sum(state[j]=='0:' for j in gg[i]) for i in covering])))
    expected={(int(x['r']),x['file'],int(x['t'])) for x in rows(P/'analysis'/role/'TAU.csv') if x['tau']=='INF'}
    require(len(unitrows)==len(expected) and {(x['r'],x['file'],x['t']) for x in unitrows}==expected,'STOP_G1_D12_COVERAGE')
    table(target/'UNITS.csv',unitrows,fields='role r file t unrecovered_symbols state_sha256 status'.split())
    table(target/'SYMBOLS.csv',symbolrows,fields='role r file t symbol_zero_based full_strand_degree positive_folder_strand_degree folder_weight_sum covering_rows_1based covering_row_degrees covering_folder_weights covering_unresolved_row_degrees'.split())

def diagnostics():
    for role in ROLES:local_diagnostics(role);global_diagnostics(role);failure_diagnostics(role)
    table(P/'analysis/D11_RUNTIME.csv',[dict(batch=n,**obj(P/f'batch_gates/batch{n:02}.json')['timings']) for n in range(1,17)])
