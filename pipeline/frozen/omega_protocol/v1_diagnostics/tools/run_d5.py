from common import *
from concurrent.futures import ThreadPoolExecutor
import re
def encoder_args(arm,prefix):
 exe=N/f'encoder/{arm}/QBLT_encoding_96.exe';i=PREFIXES.index(prefix)+1
 args=[pos(exe),'-K','288','-N','432','--N-global','204','--local-c','0.025','--local-delta','0.1','--global-c','0.01','--global-delta','0.001','--global-low-mode','random','--global-high-mode','random']
 for b,s in enumerate('ATC',1):args += [f'--barcode{b}',prefix+s,f'--input{b}',pos(artifact('A')/prefix/f'source_{prefix}{s}.txt')]
 return args+['--global-barcode',prefix+'G','--seed',str(42+1009*i),'--gseed',str(444+1009*i),'--graphs-per-enc-seed','1000','--max-enc-seed-attempts','5']
def main():
 guard(not (D/'STOP.json').exists(),'Prior STOP exists')
 effective=load(D/'D2_nested_extension.json')['effective_h_max']
 timings=[]
 def enc(job):
  arm,p=job;root=D/f'runs/cost/encoder/{arm}/{p}';root.mkdir(parents=True,exist_ok=False)
  rec=run(f'cost_encoder_{arm}_{p}',encoder_args(arm,p),cwd=root,parents=[N/f'encoder/{arm}/QBLT_encoding_96.exe'])
  log=(D/f'logs/cost_encoder_{arm}_{p}.err').read_text(encoding='utf-8')
  counts=[int(n) for n in re.findall(r'\[local\]\[SELECTED\].*?candidates=(\d+)',log)]
  candidates=re.findall(r'\[local\]\[CANDIDATE\] offset=(\d+).*?graph_attempt=(\d+)',log)
  attempts=sum(max(int(at) for off,at in candidates if int(off)==j*288)+1 if counts[j]==(100 if arm=='A' else 1) else 1000 for j in range(3))
  hp=next(root.glob('H_*.txt'));old=next((artifact(arm)/p).glob('H_*.txt'))
  guard(sha(hp)==sha(old) and sha(root/'encoded_oligos.txt')==sha(oligos(arm,p)),'STOP_DIAGNOSTIC_NONDETERMINISTIC historical encoder identity')
  return dict(stage='encoder',arm=arm,prefix=p,file='ATC',trial='NA',H_max='',graph_seed=f'master={42+1009*(PREFIXES.index(p)+1)};gseed={444+1009*(PREFIXES.index(p)+1)}',wall_seconds=rec['wall_seconds'],CPU_seconds='NOT_COLLECTED',graph_attempts=attempts,BP_success_candidates=';'.join(map(str,counts)),processed_reads=0,checkpoint_count=0,success_failure='SUCCESS',timing_scope='one prefix:3 local blocks+204 global rows')
 with ThreadPoolExecutor(max_workers=4) as pool:timings.extend(pool.map(enc,[(a,p) for a in 'AB' for p in PREFIXES]))
 # Encoder-stage deterministic replay, excluded from cost summaries.
 replay=D/'runs/cost/encoder_replay';replay.mkdir(parents=True,exist_ok=False)
 run('cost_encoder_determinism',encoder_args('A','ACA'),cwd=replay,parents=[N/'encoder/A/QBLT_encoding_96.exe'])
 old=D/'runs/cost/encoder/A/ACA'
 matches=[dict(file=n,first_sha256=sha(old/n),replay_sha256=sha(replay/n),exact=sha(old/n)==sha(replay/n)) for n in ['encoded_oligos.txt','droplets.txt',next(old.glob('H_*.txt')).name]]
 write('evidence/encoder_determinism_gate.csv',matches);guard(all(x['exact'] for x in matches),'STOP_DIAGNOSTIC_NONDETERMINISTIC')
 print('D5 encoder timing execution and encoder determinism Gate COMPLETE.',flush=True)
 def decoder(job):
  arm,p=job;root=D/f'runs/cost/decoder/{arm}/{p}';root.mkdir(parents=True,exist_ok=False)
  args=['/usr/bin/python3','-B',pos(C/'sampling_total_gaussian_file.py'),'--input-file',pos(oligos(arm,p)),
   '--output-root',pos(root/'samples'),'--sampling-numbers','5000','--trials','3','--sub-rate','0.00595','--del-rate','0.0011','--ins-rate','0.00025',
   '--seed','20260808','--bias-seed','20260819','--bias-multiplier','1','--weight-mean','1','--file-sigma-mean','1.05','--file-sigma-sd','0.15',
   '--file-sigma-min','0.8','--file-sigma-max','1.3','--expected-total','1500','--expected-per-barcode','432','--expected-local-barcodes','3','--workers','1']
  recs=[]
  recs.append(run(f'cost_sample_{arm}_{p}',args,parents=[C/'sampling_total_gaussian_file.py']))
  recs.append(run(f'cost_cluster_{arm}_{p}',[pos(C/'qblt_exact_cluster_consensus_crc.exe'),'--input-root',pos(root/'samples'),'--output-root',pos(root/'clustered'),'--min-cluster-size','1','--workers','1'],parents=[C/'qblt_exact_cluster_consensus_crc.exe']))
  recs.append(run(f'cost_local_{arm}_{p}',['/usr/bin/python3','-B',pos(C/'decoding_file.py'),'--clustered-root',pos(root/'clustered'),'--encoded-root',pos(artifact(arm)),'--output-dir',pos(root/'local'),'--workers','1'],parents=[C/'decoding_file.py']))
  args=fallback_args(arm,p,effective,root/'fallback',root/'local/decode_results_all.csv')
  args[args.index('--file-clustered-root')+1]=pos(root/'clustered')
  recs.append(run(f'cost_fallback_{arm}_{p}',args,parents=[C/'qblt_fallback_global_gaussian_exact.exe']))
  old=read(D/f'inputs/{arm}_{p}.csv');new=read(root/'local/decode_results_all.csv')
  normalize=lambda rs:sorted([{k:v for k,v in r.items() if k!='input_file'} for r in rs],key=lambda r:(r['barcode'],int(r['trial'])))
  guard(normalize(old)==normalize(new),'STOP_DIAGNOSTIC_NONDETERMINISTIC local pipeline')
  reference=D/f'runs/Run{effective//1000}/{arm}/{p}/fallback_per_trial.csv'
  guard(read(root/'fallback/fallback_per_trial.csv')==read(reference),'STOP_INSTRUMENTATION_INTERFERENCE cost vs observer')
  results=[];fallback_rows=read(root/'fallback/fallback_per_trial.csv');failed=sum(int(r['success'])==0 for r in new)
  for name,rec,reads,cps in zip(('sampling','clustering','local_BP','fallback'),recs,(45000,45000,0,failed*effective),(0,0,9,len(fallback_rows))):
   results.append(dict(stage=name,arm=arm,prefix=p,file='ATC',trial='1..3',H_max=effective,graph_seed='historical',wall_seconds=rec['wall_seconds'],CPU_seconds='NOT_COLLECTED',graph_attempts='',BP_success_candidates='',processed_reads=reads,checkpoint_count=cps,success_failure='SUCCESS',timing_scope='prefix batch of 3 files x 3 trials; measured process wall time, not per-unit fabricated timing'))
  return results
 with ThreadPoolExecutor(max_workers=4) as pool:
  for i,batch in enumerate(pool.map(decoder,[(a,p) for a in 'AB' for p in PREFIXES]),1):
   timings.extend(batch)
   if i%4==0:print(f'D5 native full pipeline timing {i}/8 prefix batches COMPLETE.',flush=True)
 write('D5_COST.csv',timings)
 summary=[]
 for arm in 'AB':
  en=sum(r['wall_seconds'] for r in timings if r['arm']==arm and r['stage']=='encoder')
  de=sum(r['wall_seconds'] for r in timings if r['arm']==arm and r['stage']!='encoder')
  summary.append(dict(arm=arm,encoder_process_seconds_per_32prefix_seed_equivalent=en/4*32,
    decoder_process_seconds_per_32prefix_trial_equivalent=de/(4*3)*32,
    encoder_worker4_wall_equivalent=en/4*32/4,decoder_worker4_wall_equivalent=de/(4*3)*32/4,
    effective_H_max=effective,measured_prefixes=4,measured_trials_per_prefix=3,
    method='First4-prefix diagnostic scaling; worker4 equivalents idealized from sum process wall/4, not a measured full-family batch; raw individual process times retained.'))
 write('D5_summary.csv',summary)
 # Measured batch elapsed wall time, unlike the idealized extrapolation above.
 from datetime import datetime
 for stage,prefix in [('encoder','cost_encoder_'),('decoder','cost_')]:
  recs=[load(p) for p in (D/'logs').glob(prefix+'*.exit.json') if 'determinism' not in p.name and (stage=='encoder' or 'cost_encoder' not in p.name)]
  elapsed=(max(datetime.fromisoformat(r['finished_at']) for r in recs)-min(datetime.fromisoformat(r['at']) for r in recs)).total_seconds()
  dump(f'evidence/D5_{stage}_batch_throughput.json',dict(stage=stage,process_jobs=len(recs),batch_elapsed_wall_seconds=elapsed,workers=4,threads_per_worker=1,concurrent_processes=4,completed_prefixes=8,scope='actual measured diagnostic batch; no CPU affinity changes'))
 (D/'D5_COST.md').write_text('# D5 Cost / runtime diagnostic\n\n'+json.dumps(summary,ensure_ascii=False,indent=2)+'\n\nTiming: time.perf_counter around each native child process (startup and I/O included); CPU seconds not collected. Four concurrent single-thread workers; all internal --workers=1 and OMP/MKL/OPENBLAS threads=1. Native decoder timing uses effective H_max='+str(effective)+'. Native fallback continues through all checkpoints even after success; no early-stop timing claim. Local sample/cluster/BP stages are timed as 3-file×3-trial batches, not invented individual durations. Actual batch throughput is recorded separately from extrapolated equivalents. Frozen machine reference SHA256='+sha(F/'reference_machine.json')+'\n\nPROTOCOL_INTERPRETATION_NOTE_01: 최종 Cost(S, T)는 §7 본문에 따라 pilot에서 측정한 값을 사용한다. D5는 timing methodology를 검증하고 planning용 사전 runtime estimate를 제공한다.\n\nS,T not selected; no feasible set or SE computed; no planning-budget stop applied.\n',encoding='utf-8')
 dump('execution_D5_complete.json',dict(at=now(),complete=True,effective_h_max=effective,encoder_determinism='PASS',pilot_executed=False,S_T_selected=False))
 print('D5 COMPLETE.',flush=True)
if __name__=='__main__':main()
