"""Verify D2 selected-graph and D5 counters against independent B-1 encoder stderr."""
from gates import *
lookup={(int(z['r']),z['file']):z for z in rows(Q/'diagnostics/D5.csv')}
checks=[]
for r,g in sorted(available):
    root=refdir('B',r,g)
    lines=read(root/'logs/encoder.stderr').splitlines()
    selected=[x for x in lines if x.startswith('[local][CANDIDATE]')]
    seeds=[x for x in lines if re.match(r'^\[local[123]\]\[ENC-SEED-SUCCESS\]',x)]
    require(len(seeds)==len(selected)==3,'B first-success semantics')
    totals=[[0,0,0] for _ in range(3)]
    for line in read(Q/'runs/RSD_B_REFERENCE_DIAG'/f'r{r:02}'/g/'diagnostic.csv').splitlines():
        typ,offset,seed,n,d,a,p,c=line.split(',')
        if typ=='SELECTED':
            v=totals[int(offset)//288]
            for j,k in enumerate((a,p,c)):v[j]+=int(k)
    for i,s in enumerate('ATC'):
        z=lookup[r,g+s];info=dict(re.findall(r'(\w+)=(\d+)',selected[i]))
        seed_n=int(re.search(r'attempt=(\d+)',seeds[i])[1])
        graph_n=(seed_n-1)*1000+int(info['graph_attempt'])+1
        a,p,c=totals[i]
        require(int(z['enc_seed_attempt_count'])==seed_n and int(z['generated_graphs_including_success'])==graph_n and int(z['generated_graphs_before_success'])==graph_n-1,'D5 source disagreement')
        require(a-p==int(info['constraint_reject_this_graph']) and p-c==int(info['duplicate_reject_this_graph']) and c==432,'D2 source disagreement')
        checks.append(dict(r=r,prefix=g,file=g+s,attempts=a,passes=p,accepted=c,generated_graphs=graph_n,status='MATCH_NATIVE_LOG'))
table(Q/'diagnostics/COUNTER_CROSSCHECK.csv',checks)

