"""Diagnostic error-free positive-abundance input, using byte-identical frozen functions."""
from pathlib import Path
import sys,importlib.util,csv,json
spec=importlib.util.spec_from_file_location('frozen_sampler',Path(__file__).with_name('sampling_parent.py'))
m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)
pool,condition,out,profile=sys.argv[1:];out=Path(out);out.mkdir(parents=True,exist_ok=False)
pools,_,_,_=m.load_and_partition(Path(pool),48000,208,96,432)
params=(1.05,.15,.8,1.3) if condition=='primary' else (.645,.10,.58,.90)
w,z,s,base=m.make_file_gaussian_weights(pools,20260819,1.,1.,*params)
if condition=='primary':
 expected={}
 with Path(profile).open(newline='',encoding='utf-8-sig') as f:
  for row in csv.DictReader(f):
   if row['is_local']=='1':expected.setdefault(row['barcode'],[]).append(float(row['raw_abundance_weight']))
 assert w==expected,'STOP_INSTRUMENTATION_INTERFERENCE abundance'
for barcode,seqs in pools.items():
 (out/(barcode+'.txt')).write_text(''.join(seq+'\n' for seq,value in zip(seqs,w[barcode]) if value>0),encoding='ascii')
(out/'abundance.json').write_text(json.dumps(dict(condition=condition,seed=20260819,sigma=s,weights=w),sort_keys=True))
