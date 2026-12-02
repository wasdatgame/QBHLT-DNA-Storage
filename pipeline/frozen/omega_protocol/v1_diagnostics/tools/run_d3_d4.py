from common import *
from concurrent.futures import ThreadPoolExecutor
import collections,math,hashlib
def main():
 parent=C/'qblt_fallback_global_gaussian_exact.cpp';gate(parent)
 guard(sha(D/'instrumentation/fallback_parent.cpp')==sha(parent),'STOP_CODE_HASH_MISMATCH')
 run('build_ceiling',['/usr/bin/g++','-O3','-DNDEBUG','-std=c++17','-fopenmp',pos(D/'instrumentation/ceiling_driver.cpp'),'-o',pos(D/'instrumentation/ceiling_driver.exe')],parents=[parent])
 ident=load(D/'instrumentation/identity.json')
 for p in (D/'instrumentation').iterdir():
  if p.is_file() and p.name!='identity.json':ident['outputs'][str(p)]=sha(p)
 ident['ceiling_driver']='Separate diagnostic input driver calls unmodified frozen abundance, CRC, row matching, payload and BP functions; removes only finite sampling/error per D3 definition.'
 dump('instrumentation/identity.json',ident)
 def job(x):
  arm,condition=x;root=D/f'runs/ceiling/{condition}/{arm}';root.mkdir(parents=True,exist_ok=False)
  pool=artifact(arm)/'encoded_oligos_all_32_groups.txt'
  run(f'positive_{condition}_{arm}',['/usr/bin/python3','-B',pos(D/'instrumentation/local_positive.py'),pos(pool),condition,pos(root/'local_positive'),pos(N/f'decoder/{arm}/file_samples/oligo_abundance_profile.csv')],parents=[C/'sampling_total_gaussian_file.py'],instrument=True)
  run(f'ceiling_{condition}_{arm}',[pos(D/'instrumentation/ceiling_driver.exe'),pos(pool),pos(artifact(arm)),pos(root/'local_positive'),condition,pos(root/'ceiling.csv')],parents=[parent],instrument=True)
  abundance_hash=sha(root/'local_positive/abundance.json')
  return [dict(sigma_condition=condition,arm=arm,prefix=r['prefix'],file=r['file'],graph_family='historical master=42+1009*i; gseed=444+1009*i',abundance_identity=f'bias_seed=20260819; fixed across trial1..3; local profile SHA256={abundance_hash}',BP_possible=int(r['BP_possible']),recovered_count=int(r['recovered_count']),target_count=int(r['target_count']),equations=int(r['equations']),positive_folder_strands=int(r['positive_folder_strands']),positive_local_strands=int(r['positive_local_strands']),inconsistent=int(r['inconsistent']),value_mismatch=int(r['value_mismatch'])) for r in read(root/'ceiling.csv')]
 with ThreadPoolExecutor(max_workers=4) as pool:rows=[r for batch in pool.map(job,[(a,c) for c in ('primary','sensitivity') for a in 'ABC']) for r in batch]
 guard(len(rows)==576,'D3 incomplete');write('D3_STRUCTURAL_CEILING.csv',rows)
 summary=[]
 for condition in ('primary','sensitivity'):
  for arm in 'ABC':
   selected=[r for r in rows if r['sigma_condition']==condition and r['arm']==arm]
   summary.append(dict(sigma_condition=condition,arm=arm,blocks=len(selected),BP_possible=sum(r['BP_possible'] for r in selected),current_realization_ceiling=sum(r['BP_possible'] for r in selected)/len(selected)))
 write('D3_summary.csv',summary)
 text='# D3 current-realization ceiling\n\n'+json.dumps(summary,ensure_ascii=False,indent=2)
 text+='\n\nAbundance is fixed per barcode and stage for bias_seed=20260819 across historical trials 1..3; these are one unique realization per condition, not three independent realizations. Local stage Python abundance and folder C++ abundance are distinct realizations; each target receives all positive local strands from its local realization, plus all positive A/T/C/G folder strands from the folder realization. Native CRC, matching and BP functions are unchanged. No channel errors or finite-read sampling are used. Primary local weights were exactly checked against the Note02 stored profile. Sensitivity uses frozen code defaults TruncNormal(0.645,0.10,[0.58,0.90]), multiplier1.\n'
 (D/'D3_STRUCTURAL_CEILING.md').write_text(text,encoding='utf-8')
 print('D3 primary/sensitivity execution COMPLETE.',flush=True)
 eligible_path=P/'note03_freeze/cond2/payload_eligible.csv'
 guard(sha(eligible_path)=='013bd14895398d047b58e90b013f64a7debf5fd592dc2ff1202263d14c8fad02','STOP_FREEZE_GATE_MISMATCH payload reference')
 eligible=collections.defaultdict(set)
 for r in read(eligible_path):
  if r['payload_eligible']=='True':eligible[r['block']].add(int(r['symbol_id']))
 # Same native build_rsd formula; nominal law only, no optimization or inference.
 K=288;c=.025;delta=.1;s=c*math.sqrt(K)*math.log(K/max(delta,1e-12));ks=max(1,min(K,math.floor(K/s)))
 rho=[0.]+[1/K]+[1/(d*(d-1)) for d in range(2,K+1)]
 tau=[0.]*(K+1)
 for d in range(1,ks):tau[d]=s/(K*d)
 tau[ks]=max(0.,s*math.log(s/max(delta,1e-12))/K)
 z=sum(rho[d]+tau[d] for d in range(1,K+1));nominal=[(rho[d]+tau[d])/z for d in range(K+1)]
 blocks=[];histrows=[];summaries=[];globals=[];input_hashes=[];globalhash={}
 all_hist=collections.Counter()
 groups=sorted(p.name for p in artifact('A').iterdir() if p.is_dir() and len(p.name)==3)
 guard(len(groups)==32,'historical prefix count')
 for arm in 'ABC':
  hist=collections.Counter();ghist=collections.Counter()
  for prefix in groups:
   hp=list((artifact(arm)/prefix).glob('H_*.txt'));guard(len(hp)==1,'historical H count');hp=hp[0]
   dna=oligos(arm,prefix);seqs=dna.read_text().splitlines();hd=collections.defaultdict(list)
   for line in hp.read_text().splitlines():
    r,col=map(int,line.split())
    if col<=864:hd[r].append(col)
   for p in (hp,dna):input_hashes.append(dict(role='historical_graph_or_oligo',path=str(p),sha256=sha(p),bytes=p.stat().st_size))
   for j,suf in enumerate('ATC'):
    name=prefix+suf;neighbors=[[col-j*288-1 for col in hd[r]] for r in range(j*432+1,(j+1)*432+1)]
    degrees=[len(n) for n in neighbors];hist.update(degrees);d1=[n[0] for n in neighbors if len(n)==1];m=len(d1);u=len(set(d1));E=len(eligible[name]);epass=sum(v in eligible[name] for v in d1)
    blocks.append(dict(arm=arm,prefix=prefix,file=name,local_droplets=432,d1_count=m,d1_unique_source_symbols=u,structural_redundancy=1-u/m if m else '',payload_eligible_symbols=E,selected_d1_payload_eligible_count=epass,selected_d1_payload_eligible_fraction=epass/m if m else '',payload_eligible_coverage=len(set(d1)&eligible[name])/E if E else '',realized_P_d1=m/432,realized_P_d2=degrees.count(2)/432,realized_mean_degree=sum(degrees)/432))
   grows=[hd[r] for r in range(1297,1501)];ghist.update(map(len,grows))
   graphh=hashlib.sha256(json.dumps(grows,separators=(',',':')).encode()).hexdigest();oligoh=hashlib.sha256(('\n'.join(seqs[1296:])+'\n').encode()).hexdigest()
   globalhash[arm,prefix]=(graphh,oligoh)
  all_hist.update(hist)
  sel=[r for r in blocks if r['arm']==arm];M=sum(r['d1_count'] for r in sel);U=sum(r['d1_unique_source_symbols'] for r in sel);E=sum(r['payload_eligible_symbols'] for r in sel);epass=sum(r['selected_d1_payload_eligible_count'] for r in sel)
  summaries.append(dict(arm=arm,local_droplets=sum(hist.values()),realized_P_d1=hist[1]/sum(hist.values()),realized_P_d2=hist[2]/sum(hist.values()),realized_mean_degree=sum(d*n for d,n in hist.items())/sum(hist.values()),nominal_mean_degree=sum(d*nominal[d] for d in range(1,289)),nominal_P_d1=nominal[1],nominal_P_d2=nominal[2],selected_d1_rows=M,d1_unique_source_symbols=U,structural_redundancy=1-U/M,payload_eligible_symbols=E,selected_d1_payload_eligible_fraction=epass/M,payload_eligible_coverage=U/E))
  for degree in range(1,289):histrows.append(dict(arm=arm,degree=degree,count=hist[degree],realized_probability=hist[degree]/sum(hist.values()),nominal_RSD_probability=nominal[degree]))
  globals.append(dict(arm=arm,global_rows=sum(ghist.values()),global_P_d1=ghist[1]/sum(ghist.values()),global_mean_degree=sum(d*n for d,n in ghist.items())/sum(ghist.values())))
 globalchecks=[dict(prefix=p,A_graph_sha256=globalhash['A',p][0],B_graph_sha256=globalhash['B',p][0],C_graph_sha256=globalhash['C',p][0],A_oligo_sha256=globalhash['A',p][1],B_oligo_sha256=globalhash['B',p][1],C_oligo_sha256=globalhash['C',p][1],exact=len({globalhash[a,p] for a in 'ABC'})==1) for p in groups]
 M=sum(r['selected_d1_rows'] for r in summaries);U=sum(r['d1_unique_source_symbols'] for r in summaries);E=sum(r['payload_eligible_symbols'] for r in summaries)
 summaries.append(dict(arm='ALL_ARMS_pooled_arm_block_units',local_droplets=sum(all_hist.values()),realized_P_d1=all_hist[1]/sum(all_hist.values()),realized_P_d2=all_hist[2]/sum(all_hist.values()),realized_mean_degree=sum(d*n for d,n in all_hist.items())/sum(all_hist.values()),nominal_mean_degree=summaries[0]['nominal_mean_degree'],nominal_P_d1=nominal[1],nominal_P_d2=nominal[2],selected_d1_rows=M,d1_unique_source_symbols=U,structural_redundancy=1-U/M,payload_eligible_symbols=E,selected_d1_payload_eligible_fraction=sum(r['selected_d1_payload_eligible_count'] for r in blocks)/M,payload_eligible_coverage=U/E))
 for degree in range(1,289):histrows.append(dict(arm='ALL_ARMS_pooled_arm_block_units',degree=degree,count=all_hist[degree],realized_probability=all_hist[degree]/sum(all_hist.values()),nominal_RSD_probability=nominal[degree]))
 write('D4_DEGREE_DIAGNOSTIC.csv',summaries);write('D4_degree_histogram.csv',histrows);write('D4_d1_by_block.csv',blocks);write('D4_global_sanity.csv',globals);write('D4_global_identity.csv',globalchecks);write('evidence/historical_artifact_hashes.csv',input_hashes)
 (D/'D4_DEGREE_DIAGNOSTIC.md').write_text('# D4 Degree / d=1 diagnostic\n\n'+json.dumps(summaries,ensure_ascii=False,indent=2)+'\n\nGlobal sanity:\n'+json.dumps(globals,indent=2)+'\n\nGlobal A/B/C graph and oligo exact identity: '+str(all(x['exact'] for x in globalchecks))+'\n\nNote03 payload-eligible definition and 1-U/m structural redundancy are reused. Unique symbols are summed within each arm×block; ALL_ARMS pools arm×block units, not a cross-arm source union. No hypothesis test or candidate evaluation.\n',encoding='utf-8')
 dump('execution_D3_D4_complete.json',dict(D3_primary=True,D3_sensitivity=True,D4=True,at=now()))
 print('D4 historical artifact parsing COMPLETE.',flush=True)
if __name__=='__main__':main()
