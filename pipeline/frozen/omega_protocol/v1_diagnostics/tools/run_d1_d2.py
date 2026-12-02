from common import *
from concurrent.futures import ThreadPoolExecutor
import shutil

def main():
 # First diagnostic batch: frozen native and observation copy on the identical historical A/ACA input.
 native=D/'runs/gate_native';observed=D/'runs/Run15/A/ACA'
 native.parent.mkdir(exist_ok=True)
 for out in (native,observed):out.parent.mkdir(parents=True,exist_ok=True)
 run('gate_native',fallback_args('A','ACA',15000,native),parents=[C/'qblt_fallback_global_gaussian_exact.exe'])
 run('Run15_A_ACA',fallback_args('A','ACA',15000,observed,instrument=True),parents=[C/'qblt_fallback_global_gaussian_exact.cpp'],instrument=True)
 eq=[]
 for name in ('fallback_per_trial.csv','fallback_decoding_results.csv','folder_bias_summary.csv','oligo_abundance_profile.csv'):
  eq.append(dict(file=name,native_sha256=sha(native/name),observer_sha256=sha(observed/name),exact=(native/name).read_bytes()==(observed/name).read_bytes()))
 write('instrumentation/interference_gate.csv',eq)
 guard(all(x['exact'] for x in eq),'STOP_INSTRUMENTATION_INTERFERENCE')
 # Prespecified first executed arm A, ACA, first file A, trial1.
 rows=[r for r in read(D/'inputs/A_ACA.csv') if r['barcode']=='ACAA' and r['trial']=='1']
 write('inputs/determinism_ACAA_t1.csv',rows)
 det=D/'runs/determinism';run('determinism',fallback_args('A','ACA',15000,det,D/'inputs/determinism_ACAA_t1.csv',True),parents=[C/'qblt_fallback_global_gaussian_exact.cpp'],instrument=True)
 original=[r for r in read(observed/'fallback_per_trial.csv') if r['barcode']=='ACAA' and r['trial']=='1']
 guard(original==read(det/'fallback_per_trial.csv'),'STOP_DIAGNOSTIC_NONDETERMINISTIC')
 determinant=[]
 for ext in ('indices','states','recovered'):
  f='ACAA_1.'+ext;match=sha(observed/f)==sha(det/f);determinant.append(dict(file=f,first_sha256=sha(observed/f),replay_sha256=sha(det/f),exact=match))
 write('evidence/determinism_gate.csv',determinant);guard(all(x['exact'] for x in determinant),'STOP_DIAGNOSTIC_NONDETERMINISTIC')
 dump('determinism_gate.json',dict(status='PASS',arm='A',prefix='ACA',file='ACAA',trial=1,historical_sampling_seed=20260808,excluded_from_sample=True))
 print('Instrumentation Gate PASS; first diagnostic batch determinism Gate PASS.',flush=True)
 jobs=[(arm,p,h) for h in (15000,20000) for arm in 'ABC' for p in PREFIXES if (arm,p,h)!=('A','ACA',15000)]
 def fallback(job):
  arm,p,h=job;out=D/f'runs/Run{h//1000}/{arm}/{p}';out.parent.mkdir(parents=True,exist_ok=True)
  run(f'Run{h//1000}_{arm}_{p}',fallback_args(arm,p,h,out,instrument=True),parents=[C/'qblt_fallback_global_gaussian_exact.cpp'],instrument=True)
 with ThreadPoolExecutor(max_workers=4) as pool:
  for i,_ in enumerate(pool.map(fallback,jobs),1):
   if i%4==0:print(f'D2 diagnostic execution {i+1}/24 prefix runs COMPLETE.',flush=True)
 # Local-stage dynamic observations; no re-generated graph and no new random seeds.
 def sample(job):
  arm,p=job;out=D/f'runs/local_observe/{arm}/{p}';out.parent.mkdir(parents=True,exist_ok=True)
  args=['/usr/bin/python3','-B',pos(D/'instrumentation/sampling_observe.py'),'--input-file',pos(oligos(arm,p)),
   '--output-root',pos(out),'--sampling-numbers','5000','--trials','3','--sub-rate','0.00595','--del-rate','0.0011','--ins-rate','0.00025',
   '--seed','20260808','--bias-seed','20260819','--bias-multiplier','1','--weight-mean','1','--file-sigma-mean','1.05',
   '--file-sigma-sd','0.15','--file-sigma-min','0.8','--file-sigma-max','1.3','--expected-total','1500','--expected-per-barcode','432',
   '--expected-local-barcodes','3','--workers','1']
  run(f'local_observe_{arm}_{p}',args,parents=[C/'sampling_total_gaussian_file.py'],instrument=True)
  records=[]
  for suf in 'ATC':
   for trial in (1,2,3):
    rel=Path(p+suf)/'sampling_5000'/f'sample_{trial:03d}.txt'
    a=out/rel;b=N/f'decoder/{arm}/file_samples'/rel
    records.append(dict(arm=arm,prefix=p,file=p+suf,trial=trial,original_sha256=sha(b),instrumented_sha256=sha(a),exact=sha(a)==sha(b)))
  guard(all(x['exact'] for x in records),'STOP_INSTRUMENTATION_INTERFERENCE local '+arm+p)
  return records
 with ThreadPoolExecutor(max_workers=4) as pool:checks=[x for rows in pool.map(sample,[(a,p) for a in 'AB' for p in PREFIXES]) for x in rows]
 write('instrumentation/local_interference_gate.csv',checks)
 dump('execution_D1_D2_complete.json',dict(at=now(),D2_prefix_runs=24,D1_local_prefix_runs=8,interference_gate='PASS',determinism_gate='PASS'))
 print('D1 dynamic observations and D2 Run15/Run20 execution COMPLETE. No pilot/main execution.',flush=True)
if __name__=='__main__':main()
