from common import *
import hashlib,collections,math
def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def main():
 dynamic=[];shared=[]
 globalchecks={r['prefix']:r for r in read(D/'D4_global_identity.csv')}
 for p in PREFIXES:
  for suffix in 'ATC':
   b=p+suffix
   weights=[];folderweights=[]
   for a in 'AB':
    w=[r['raw_abundance_weight'] for r in read(D/f'runs/local_observe/{a}/{p}/oligo_abundance_profile.csv') if r['barcode']==b]
    weights.append(digest(w))
    fp=read(D/f'runs/Run15/{a}/{p}/oligo_abundance_profile.csv')
    folderweights.append(digest([(r['barcode'],r['raw_abundance_weight']) for r in fp]))
   for t in (1,2,3):
    states=[load(D/f'runs/local_observe/{a}/{p}/{b}/diagnostic_{t:03d}.json') for a in 'AB']
    fields={'abundance_sha256':weights,'sampled_indices_order_sha256':[r['indices_sha256'] for r in states],
     'trial_seed':[r['trial_seed'] for r in states], 'initial_rng_state_sha256':[r['initial_state_sha256'] for r in states],
     'final_sampling_state_sha256':[r['final_sampling_state_sha256'] for r in states],
     'final_error_state_sha256':[r['final_error_state_sha256'] for r in states],
     'global_graph_sha256':[globalchecks[p]['A_graph_sha256'],globalchecks[p]['B_graph_sha256']],
     'global_oligo_sha256':[globalchecks[p]['A_oligo_sha256'],globalchecks[p]['B_oligo_sha256']]}
    for field,vals in fields.items():dynamic.append(dict(stage='local',prefix=p,file=b,trial=t,component=field,A=vals[0],B=vals[1],status='MATCH' if vals[0]==vals[1] else 'MISMATCH'))
    roots=[D/f'runs/Run15/{a}/{p}' for a in 'AB']
    available=[(root/f'{b}_{t}.indices').exists() for root in roots]
    dynamic.append(dict(stage='fallback',prefix=p,file=b,trial=t,component='execution_path',A=str(available[0]),B=str(available[1]),status='MATCH' if available[0]==available[1] else 'PATH_DIVERGENCE'))
    dynamic.append(dict(stage='fallback',prefix=p,file=b,trial=t,component='abundance_sha256',A=folderweights[0],B=folderweights[1],status='MATCH' if folderweights[0]==folderweights[1] else 'MISMATCH'))
    if all(available):
     vals=[sha(root/f'{b}_{t}.indices') for root in roots]
     dynamic.append(dict(stage='fallback',prefix=p,file=b,trial=t,component='sampled_indices_order_sha256',A=vals[0],B=vals[1],status='MATCH' if vals[0]==vals[1] else 'MISMATCH'))
     vals=[sha(root/f'{b}_{t}.states') for root in roots]
     dynamic.append(dict(stage='fallback',prefix=p,file=b,trial=t,component='trial_and_checkpoint_rng_states_sha256',A=vals[0],B=vals[1],status='MATCH' if vals[0]==vals[1] else 'MISMATCH'))
    else:
     for field in ('sampled_indices_order_sha256','trial_and_checkpoint_rng_states_sha256'):
      dynamic.append(dict(stage='fallback',prefix=p,file=b,trial=t,component=field,A='EXECUTED' if available[0] else 'NO_FALLBACK_AFTER_LOCAL_SUCCESS',B='EXECUTED' if available[1] else 'NO_FALLBACK_AFTER_LOCAL_SUCCESS',status='NOT_JOINTLY_EXECUTED'))
 write('D1_dynamic_crn.csv',dynamic)
 differing=[r for r in dynamic if r['status'] in ('MISMATCH','PATH_DIVERGENCE')]
 crn='PARTIAL' if differing else 'FULL'
 if not any(r['status']=='MATCH' for r in dynamic):crn='NONE'
 # Existing historical Note02 results only, full 96 files x 3 trials.
 inputs=[];costs={}
 for arm in 'AB':
  local=N/f'decoder/{arm}/file_decode/decode_results_all.csv';fallback=N/f'decoder/{arm}/fallback/fallback_per_trial.csv'
  for path in (local,fallback):inputs.append(dict(role='existing_Note02_paired_correlation_input',path=str(path),sha256=sha(path),bytes=path.stat().st_size))
  fall=collections.defaultdict(list)
  for r in read(fallback):fall[r['barcode'],int(r['trial'])].append(r)
  values={}
  for r in read(local):
   key=(r['barcode'],int(r['trial']))
   successful=[int(f['folder_rsn']) for f in fall[key] if int(f['folder_rsn'])<=5000 and f['fallback_success']=='1']
   values[key]=5000 if r['success']=='1' else 5000+(min(successful) if successful else 5000)
  costs[arm]=values
 guard(costs['A'].keys()==costs['B'].keys() and len(costs['A'])==288,'paired historical unit mismatch')
 keys=sorted(costs['A']);x=[costs['A'][k] for k in keys];y=[costs['B'][k] for k in keys]
 mx=sum(x)/len(x);my=sum(y)/len(y);vx=sum((a-mx)**2 for a in x);vy=sum((b-my)**2 for b in y)
 corr=sum((a-mx)*(b-my) for a,b in zip(x,y))/math.sqrt(vx*vy) if vx and vy else 'NA_ZERO_VARIANCE'
 write('D1_paired_correlation.csv',[dict(arms='A/B',units=288,H_cap=5000,local_reads=5000,metric='capped first-success read cost',Pearson_correlation=corr,status='DESCRIPTIVE_ONLY_NO_TEST',new_execution_for_correlation=False)])
 write('evidence/D1_correlation_input_hashes.csv',inputs)
 write('evidence/D1_paired_cost_units.csv',[dict(prefix=k[0][:3],file=k[0],trial=k[1],A_capped_read_cost=costs['A'][k],B_capped_read_cost=costs['B'][k]) for k in keys])
 # Scope statements are static trace conclusions, not new inference or model modification.
 rows=[]
 def item(component,rng,seed,init,reset,scope,prefix,file,family,trial,arm,hmax):
  rows.append(dict(component=component,RNG_source=rng,seed_input=seed,initialization_location=init,reset_location=reset,scope=scope,
   prefix_shared=prefix,file_shared=file,graph_family_shared=family,trial_shared=trial,arm_shared=arm,H_max_consumption=hmax))
 enc=str(N/'encoder/A/QBLT_encoding_96.c');sam=str(C/'sampling_total_gaussian_file.py');fb=str(C/'qblt_fallback_global_gaussian_exact.cpp')
 item('local graph','mix32 plus xs32/xs01','--seed; derived block seeds; retry +1',enc+':2151-2161;1303-1314',enc+':1303-1314 per row/graph/retry','prefix process / block / graph attempt / row retry','NO','NO: block seed XOR differs','NO: master changes','N/A graph fixed across trials','same initial seeds; graph selection differs','none')
 item('global graph','xs32/xs01; dedicated fixed_degree_rng and row RNGs','--gseed',enc+':1653-1683;2309',enc+':1669 per prefix;1682 per row','prefix global graph','NO','shared A/T/C/G graph within prefix','NO when gseed differs','YES graph reused','YES with same gseed/source','none')
 item('local abundance','Python random.Random, gauss','--bias-seed; SHA256 first8 bytes FILE:barcode:GAUSSIAN_BIAS',sam+':286-308',sam+':287 per barcode','file barcode; vector positional index','NO','NO between ATC','YES if same bias seed and pool size','YES fixed','YES positional weights','none')
 item('folder abundance','std::mt19937_64; normal_distribution','--bias-seed; stable_text_seed(FILE:barcode:GAUSSIAN_BIAS)',fb+':404-459',fb+':444 per barcode','per A/T/C/G barcode, concatenated per prefix','NO','NO between barcodes; same prefix pool reused','YES if same bias seed/pool size','YES fixed','YES positional weights','none')
 item('local read indices','Python random.Random.random + bisect','--seed → SHA256(base:barcode:trial) → SOURCE_SAMPLING',sam+':210-220;442-466',sam+':443 per barcode/trial','barcode × trial','NO','NO','YES if same --seed and barcode/trial','NO sampling reset; abundance shared','YES when pool lengths/weights same','sequential max-depth loop; no preconsumption')
 item('folder read indices','mt19937_64 + discrete_distribution','--seed → stable_seed(barcode:trial:folder) → SOURCE_SAMPLING',fb+':562-567;1078-1092',fb+':1081 per failed barcode/trial','failed local file × trial; prefix pool','NO','independent target-file seeds; same prefix abundance','YES if same --seed/graph-independent index model','NO sampling reset; abundance shared','YES on jointly executed paths','reserve(H_max) changes hash capacity; draws sequential until max H')
 for stage,path,init in [('local',sam,':183-207;444'),('folder',fb,':569-589;1083')]:
  for kind in ('substitution','deletion','insertion'):
   item(stage+' '+kind,'Python Random' if stage=='local' else 'mt19937_64','derived IDS_ERRORS seed',path+init,'per barcode/trial; same error stream for all IDS types','barcode × trial error stream','NO','NO','YES if same --seed','NO across trials','same initial states; observations check checkpoint states','sequential per read/per nucleotide; substitution alternative depends on base but number of RNG draws does not')
 item('CRC','NONE','deterministic CRC and payload validation',fb+':200-269; encoder build_crc_input','N/A','read/oligo','NO RNG','NO RNG','deterministic','deterministic','same algorithm','no RNG consumption')
 item('prefix loop and folder pool','no shared random stream','barcode-derived independently seeded generators',fb+':404-459;1032-1049;1073-1086','fresh generator per barcode/trial','input pool loaded once but partitioned by prefix; no cross-prefix draws','NO','prefix-local pool and abundance reused','as described above','abundance shared only','same indexing/ordering under same shapes','only per-prefix exact_counts.reserve(max_H)')
 write('D1_rng_static_trace.csv',rows)
 # Search project text documents/code/config; expected artifacts are not treated as author specifications.
 search=[];pdf=[]
 for path in P.rglob('*'):
  if not path.is_file() or D==path or D in path.parents:continue
  if 'dependencies' in path.parts:continue
  if path.suffix.lower() in ('.pdf','.docx'):pdf.append(str(path))
  if path.suffix.lower() not in ('.md','.txt','.py','.cpp','.json','.sh'):continue
  if any(k in path.parts for k in ('runs','logs','file_samples','file_clustered','artifact','file_decode','fallback','tools')):continue
  if path.stat().st_size>2000000:continue
  try:text=path.read_text(encoding='utf-8-sig')
  except UnicodeError:continue
  for i,line in enumerate(text.splitlines(),1):
   if '0.645' in line and len(line)<3000:search.append(dict(path=str(path),line=i,text=line))
 dump('evidence/U4_search.json',dict(search_matches=search,PDF_DOCX_paths=pdf,precedence='actual config/code > author documents > memo',primary_override_not_a_sensitivity_conflict=True))
 sensitivity=dict(status='RESOLVED',mean=.645,SD=.10,truncation_lower=.58,truncation_upper=.90,bias_multiplier=1,
  code_variables=['FILE_SIGMA_MEAN','FILE_SIGMA_SD','FILE_SIGMA_MIN','FILE_SIGMA_MAX','BIAS_MULTIPLIER_K','WEIGHT_MEAN'],
  abundance='w=max(0,N(1,(base_sigma*bias_multiplier)^2))',definition='base_sigma ~ TruncNormal(0.645,0.10,[0.58,0.90])',
  provenance='Frozen Python/C++ code default; Note02 actual execution config overrides to primary1.05/.15/[.8,1.3]. Defaults and explicit primary override are different conditions, not contradictory sensitivity definitions.',
  evidence=[sam+':5-21,58-69,250-308',fb+':42-53,384-459',str(N/'config/reproduction_config.json'),str(P/'Readme.txt')+':143'],
  author_documents='Project text/report search recorded; no PDF/DOCX files found' if not pdf else 'See U4_search.json')
 mapping=dict(interface='WRAPPER_ONLY',manifest_label='OMEGA-{AREA}-SAMPLING-r###-t###',
  assignment='For each external (family r,trial t), wrapper invokes local sampler with --trials 1 and --seed=manifest uint32; invokes fallback with the same --seed and the resulting internal trial=1 CSV. External r,t are retained by wrapper/output directory; do not relabel trial before fallback.',
  abundance='--bias-seed is separate; historical/default20260819 held fixed to preserve observed fixed-per-file abundance across trials/families. SAMPLING uint32 determines read/error streams only, not abundance.',
  components_controlled=['local source-sampling RNG','local IDS RNG','fallback source-sampling RNG','fallback IDS RNG'],
  components_not_controlled=['local/global graph','abundance fixed by separate --bias-seed'],
  internal_trial='1 for each separate external-t invocation; SHA/FNV includes barcode and internal1',
  not_executed='No PILOT/TUNING/HELDOUT manifest value used in this diagnostic.')
 record=dict(status='COMPLETE',static_trace=rows,abundance_scope='per barcode per stage, fixed across trials and unchanged graph-family/arm indices when bias_seed/pool shape unchanged; Python local and C++ folder are distinct realizations',
  sampling_scope='barcode × trial, separately seeded source sampling and errors',channel_error_scope='barcode × trial, one IDS stream shared among substitution/deletion/insertion',prefix_shared_state=False,trial_shared_state=True,
  trial_shared_component='abundance vector; no shared evolving sampling/error state',crn_status=crn,
  shared_components=sorted({r['stage']+':'+r['component'] for r in dynamic if r['status']=='MATCH'}),
  diverging_components=sorted({r['stage']+':'+r['component'] for r in differing}),
  divergence_location=fb+':1045-1049 filters !local_success before any fallback RNG creation; local graph intervention can change whether path executes. On jointly executed paths compare indices and states directly.',
  dynamic_units=36,local_dynamic_inputs='4 prefixes×3 files×3 trials A/B; original raw sample hashes exact',
  paired_correlation=corr,paired_correlation_n=288,paired_correlation_H_cap=5000,
  inference_structure='PREFIX_CLUSTER_ONLY',inference='32-prefix paired cluster bootstrap; resample all S×T within prefix; no additional family clustering axis. Shared fixed abundance is within prefix. Common numeric base seeds feed independently keyed per-barcode streams, not a shared evolving cross-prefix RNG.',
  sampling_seed_mapping=mapping,U4=sensitivity,
  stage_abundance_caveat='Equal distribution parameters do not yield identical local-vs-folder realizations: Python SHA/Random vs C++ FNV/mt19937_64; CRN is evaluated between arms within each stage.',
  native_early_stop_fact='Native fallback evaluates every requested checkpoint even after success. Diagnostic records this fact and does not modify code or judge pilot readiness.')
 dump('D1_rng_contract.json',record)
 md=['# D1 RNG contract','',f'Status: COMPLETE; CRN_{crn}; INFERENCE_STRUCTURE=PREFIX_CLUSTER_ONLY; SAMPLING_SEED_MAPPING=WRAPPER_ONLY','',
  f'Existing Note02 A/B capped first-success read-cost Pearson correlation (H cap5000,288 matched units): {corr}. Descriptive only; no test.','',
  '## Static trace','', '|component|RNG|seed|initialization/reset|scope|prefix shared|file shared|family shared|trial shared|arm shared|Hmax|',
  '|---|---|---|---|---|---|---|---|---|---|---|']
 for r in rows:md.append('| '+' | '.join(str(r[k]).replace('|','/') for k in ['component','RNG_source','seed_input','initialization_location','scope','prefix_shared','file_shared','graph_family_shared','trial_shared','arm_shared','H_max_consumption'])+' |')
 md+=['','## Abundance / dynamic CRN / mapping / U4','',json.dumps({k:v for k,v in record.items() if k!='static_trace'},ensure_ascii=False,indent=2),'',
  'CRN은 짝 비교의 분산을 줄이는 장치이며 일부 경로 분기가 추정량의 편향을 자동으로 뜻하지 않는다. 진행 가능 여부는 판단하지 않았다. Bootstrap 및 main 분석은 실행하지 않았다.']
 (D/'D1_RNG_CONTRACT.md').write_text('\n'.join(md)+'\n',encoding='utf-8')
 print('D1 contract/CRN/mapping/U4 reporting COMPLETE.',flush=True)
if __name__=='__main__':main()
