from common import *
import hashlib
def hashed(b):return hashlib.sha256(b).hexdigest()
def main():
 rows=[];first=None
 for arm in 'ABC':
  for prefix in PREFIXES:
   dirs=[D/f'runs/Run{h}/{arm}/{prefix}' for h in (15,20)]
   outputs=[{(r['barcode'],int(r['trial']),int(r['folder_rsn'])):r for r in read(p/'fallback_per_trial.csv')} for p in dirs]
   locals=read(D/f'inputs/{arm}_{prefix}.csv')
   for unit in locals:
    b=unit['barcode'];t=int(unit['trial']);islocal=unit['success']=='1'
    indices=[];states=[];rng=[]
    for root in dirs:
     if islocal:
      indices.append([]);states.append({});rng.append({})
     else:
      indices.append((root/f'{b}_{t}.indices').read_bytes().splitlines(keepends=True))
      states.append({int(x.split('\t',1)[0]):x.split('\t',1)[1] for x in (root/f'{b}_{t}.recovered').read_text().splitlines()})
      rng.append({int(x.split('\t',1)[0]):x.split('\t',1)[1] for x in (root/f'{b}_{t}.states').read_text().splitlines()})
    for h in range(1000,15001,1000):
     values=[]
     for i in range(2):
      if islocal:
       values.append(dict(sampled_read_identity_order_sha256=hashed(b''),equations=int(unit['equations_used']),crc_pass=int(unit['crc_pass_consensus']),recovered_state_sha256='LOCAL_SUCCESS_REUSED_IDENTICAL_INPUT',recovered_symbols=int(unit['recovered_symbols']),recovered_target=int(unit['recovered_symbols']),first_success_checkpoint=0,status='LOCAL_SUCCESS',rng_state_sha256='NO_FALLBACK_DRAW'))
      else:
       r=outputs[i][b,t,h]
       successes=[k for k in range(1000,h+1,1000) if outputs[i][b,t,k]['fallback_success']=='1']
       values.append(dict(sampled_read_identity_order_sha256=hashed(b''.join(indices[i][:h])),equations=int(r['equations_used']),crc_pass=int(r['crc_pass_clusters']),recovered_state_sha256=hashed(states[i][h].encode()),recovered_symbols=int(r['recovered_all_symbols']),recovered_target=int(r['recovered_target_symbols']),first_success_checkpoint=min(successes)//1000 if successes else 'NOT_YET',status=int(r['fallback_success']),rng_state_sha256=hashed(rng[i][h].encode())))
     for field in values[0]:
      exact=values[0][field]==values[1][field]
      row=dict(arm=arm,prefix=prefix,file=b,trial=t,checkpoint=h,field=field,Run15=values[0][field],Run20=values[1][field],exact=exact)
      rows.append(row)
      if not exact and first is None:first=row
 write('D2_checkpoint_identity.csv',rows)
 label='NESTED_EXTENSION_SUPPORTED' if first is None else 'NESTED_EXTENSION_UNSUPPORTED'
 result=dict(status=label,units=108,checkpoints_per_unit=15,field_comparisons=len(rows),mismatches=sum(not r['exact'] for r in rows),first_mismatch=first,effective_h_max=15000 if first is None else 20000,
    reused_local_stage='Identical historical source/read/consensus/local results in both runs. Local successes are no-fallback paths with tau=0 and empty added-read stream.',
    recovered_state_canonicalization='Full ordered 864-symbol presence/value serialization, SHA256; indices are decimal zero-based pool index plus LF; all exact integer/state comparisons.',
    native_behavior='Frozen fallback continues computing every requested checkpoint even after first success; first-success tau is extracted without modifying its decisions.')
 dump('D2_nested_extension.json',result)
 (D/'D2_NESTED_EXTENSION.md').write_text('# D2 Nested extension\n\n'+label+'\n\n'+json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print('D2 comparison COMPLETE: '+label,flush=True)
if __name__=='__main__':main()
