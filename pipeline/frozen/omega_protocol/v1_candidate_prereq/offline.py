"""Reference graph diagnostics only. No decoding or read-performance outcomes."""
from gates import *
import gzip,heapq
from collections import Counter,defaultdict
from contextlib import ExitStack
D=Q/'diagnostics'
cond=R/'note03_freeze/cond2'
labels='full local_positive folder_positive'.split()
def verify_pv():
    p=cond/'pv_iid.csv'
    row,=[x for x in rows(cond/'diagnostics/output_manifest.csv') if 'pv_iid.csv' in x.values()]
    require(sha(p) in row.values(),'STOP_D3_PV_PROVENANCE')
    by=defaultdict(dict)
    for x in rows(p):by[x['block']][int(x['symbol_id'])]=(x['payload_eligible']=='True',float(x['p_v_iid']))
    require(len(by)==96 and all(set(v)==set(range(288)) for v in by.values()),'pv keyset')
    return by
def load_profiles(r):
    root=B/f'units/H15000/B/r{r:02}_t01'
    manifest={e['path']:e['sha256'] for e in obj(root/'COMPLETE.json')['persistent']}
    ret=[]
    for stage in ['samples','fallback']:
        p=root/f'scratch/{stage}/oligo_abundance_profile.csv';require(sha(p)==manifest[str(p.relative_to(root))],'profile integrity')
        by=defaultdict(list)
        with p.open(encoding='utf8',newline='') as f:
            for x in csv.DictReader(f):
                if x['barcode'][-1]!='G':by[x['barcode']].append((x['sequence'],float(x['raw_abundance_weight'])>0))
        ret.append(by)
    return ret
def score(graph):
    # Equivalent choice to the source's ascending scan: choose the smallest row
    # with exactly one unrecovered neighbor at each step.
    adj=[[] for _ in range(288)];left=[set(v) for v in graph]
    for i,row in enumerate(graph):
        for v in row:adj[v].append(i)
    ripple={i for i,x in enumerate(left) if len(x)==1};queue=list(ripple);heapq.heapify(queue);trace=[]
    while ripple:
        trace.append(len(ripple))
        while queue[0] not in ripple:heapq.heappop(queue)
        i=heapq.heappop(queue);v,=left[i]
        for j in adj[v]:
            left[j].remove(v)
            if not left[j]:ripple.remove(j)
            elif len(left[j])==1:ripple.add(j);heapq.heappush(queue,j)
    require(len(trace)==288,'non BP-success selected H')
    mn,avg,ini,mx=min(trace),sum(trace)/len(trace),trace[0],max(trace)
    return (1000000.+100.*mn+10.*avg+2.*ini+.5*mx,mn,avg,ini,mx)
def acquire_graph(w):
    graph=[[] for _ in range(1296)]
    with next(w.glob('H_*.txt')).open() as f:
        for line in f:
            rr,cc=map(int,line.split())
            if rr>1296:break
            if cc<=864:
                v=cc-1-((rr-1)//432)*288;require(0<=v<288,'local H col');graph[rr-1].append(v)
            else:require(cc==864+rr,'H identity')
    return graph
def occupancy(m,pv):
    probs=[p for eligible,p in pv.values() if p>0]
    tot=sum(probs);pi=[p/tot for p in probs]
    target=[1-(1-p)**m for p in pi];mu=sum(target)
    var=sum(x*(1-x) for x in target)
    for i,p in enumerate(pi):
        for q in pi[:i]:
            var+=2*(max(0,1-p-q)**m-((1-p)*(1-q))**m)
    return 1/sum(p*p for p in pi),mu,math.sqrt(max(0,var)) if m>1 else 0.
def writers(stack):
    fs={}
    for name,fields in {
      'D1':'r prefix file population n degree_histogram_1_to_288 mean_degree P1',
      'D2':'r prefix file scope degree attempts constraint_passes final_accepts q_d',
      'D3':'r prefix file m unique_symbols max_multiplicity max_excess M_payload_eligible payload_eligible_coverage M_eff rho1_M rho1_M_eff null_mean null_sd weighted_null_z',
      'D4':'r prefix file population uncovered_symbols',
      'D5':'r prefix file generated_graphs_before_success generated_graphs_including_success enc_seed_attempt_count first_graph_BP_success',
      'D6':'r prefix file total_score intercept min_ripple_weight min_ripple avg_ripple_weight avg_ripple initial_ripple_weight initial_ripple max_ripple_weight max_ripple'}.items():
        p=D/(name+'.csv'+('.gz' if name=='D2' else ''))
        f=stack.enter_context(gzip.open(p,'xt',encoding='utf8',newline='',compresslevel=4) if name=='D2' else p.open('x',encoding='utf8',newline=''))
        wr=csv.writer(f,lineterminator='\n');wr.writerow(fields.split());fs[name]=wr.writerow
    return fs
def run():
    pv=verify_pv();D.mkdir(exist_ok=True)
    ref=rows(Q/'GATE2.csv');instrows=rows(Q/'INSTRUMENTATION.csv')
    require(len(ref)==len(instrows)==2046,'incomplete equivalence evidence')
    insthash={(int(x['r']),x['prefix']):x['diag_sha256'] for x in instrows}
    memo={}
    with ExitStack() as stack:
        add=writers(stack)
        for r in range(1,65):
            local,folder=load_profiles(r)
            for _,g in sorted(k for k in available if k[0]==r):
                w=refdir('B',r,g); graph=acquire_graph(w)
                ol=read(w/f'encoded_oligos_{g}.txt').splitlines()
                selected=[x for x in read(w/'logs/encoder.stderr').splitlines() if x.startswith('[local][SELECTED]')]
                diag=Q/'runs/RSD_B_REFERENCE_DIAG'/f'r{r:02}'/g/'diagnostic.csv'
                require(sha(diag)==insthash[r,g],'instrumentation identity')
                counts=defaultdict(Counter);attempts=defaultdict(dict)
                for line in read(diag).splitlines():
                    scope,offset,seed,gn,d,at,pa,ac=line.split(',');i=int(offset)//288;d=int(d)
                    counts[i,scope,d].update(at=int(at),pa=int(pa),ac=int(ac))
                    if scope=='ALL':attempts[i][seed]=int(gn)
                for i,s in enumerate('ATC'):
                    f=g+s; key=[r,g,f]; gg=graph[i*432:(i+1)*432]
                    seq=ol[i*432:(i+1)*432]
                    require(seq==[x for x,_ in local[f]]==[x for x,_ in folder[f]] and len(seq)==432,'abundance row order')
                    for name,mask in zip(labels,[[True]*432,[v for _,v in local[f]],[v for _,v in folder[f]]]):
                        pop=[x for x,b in zip(gg,mask) if b];hist=Counter(map(len,pop))
                        add['D1'](key+[name,len(pop),json.dumps([hist[d] for d in range(1,289)],separators=(',',':')),sum(map(len,pop))/len(pop),hist[1]/len(pop)])
                        add['D4'](key+[name,288-len({v for x in pop for v in x})])
                    h1=Counter(x[0] for x in gg if len(x)==1);m=sum(h1.values());u=len(h1);M=sum(x[0] for x in pv[f].values())
                    require(all(pv[f][v][0] for v in h1),'payload eligibility violation')
                    if (f,m) not in memo:memo[f,m]=occupancy(m,pv[f])
                    me,mu,sd=memo[f,m];mx=max(h1.values(),default=0)
                    add['D3'](key+[m,u,mx,max(0,mx-1),M,u/M,me,m/M,m/me,mu,sd,(u-mu)/sd if sd else 'NA'])
                    total,mn,avg,ini,mx=score(gg)
                    logfields=dict(re.findall(r'(\w+)=([^, ]+)',selected[i]))
                    require(int(logfields['init_ripple'])==ini and int(logfields['max_ripple'])==mx and int(logfields['min_ripple'])==mn and abs(float(logfields['avg_ripple'])-avg)<=.000501 and abs(float(logfields['best_score'])-total)<=.000501,'offline score disagrees with selected graph')
                    add['D6'](key+[total,1000000.,100.,mn,10.,avg,2.,ini,.5,mx])
                    n=sum(attempts[i].values());add['D5'](key+[n-1,n,len(attempts[i]),int(n==1)])
                    selhist=Counter(map(len,gg))
                    for scope in ['SELECTED','ALL']:
                        for d in range(1,289):
                            v=counts[i,scope,d];at,pa,ac=v['at'],v['pa'],v['ac']
                            require(0<=ac<=pa<=at and (scope!='SELECTED' or ac==selhist[d]),'degree-counter contract')
                            add['D2'](key+[scope,d,at,pa,ac,pa/at if at else 'NA'])
            if r%8==0:print('offline families',r,flush=True)
if __name__=='__main__':run()

