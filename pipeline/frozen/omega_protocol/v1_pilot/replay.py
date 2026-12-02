from canonical import *
def main():
    require(all((P/f'batches/{s}_{a}/complete.json').exists() for s in ('encode','decode') for a in 'AB'),'STOP_PILOT_INCOMPLETE')
    root=P/'determinism';encoded=root/'artifact';log=root/'logs';out=root/'science';out.mkdir(parents=True)
    encode_one('A',1,'ACA',encoded,log/'encode')
    orig=P/'batches/encode_A/artifact/r01/ACA';new=encoded/'ACA'
    source=P/'batches/decode_A/science/r01_t01';previous=P/'batches/decode_A/logs/r01_t01'
    checks=[]
    def check(label,a,b):
        checks.append(dict(item=label,canonical_sha256=a,replay_sha256=b,exact=a==b))
        require(a==b,'STOP_PILOT_NONDETERMINISTIC '+label)
    for p in [*orig.glob('H_*.txt'),orig/'encoded_oligos_ACA.txt',orig/'droplets.txt']:check(p.name,sha(p),sha(new/p.name))
    local_input=root/'ACAA.txt'
    local_input.write_bytes(b''.join(x for x in (new/'encoded_oligos_ACA.txt').read_bytes().splitlines(keepends=True) if x.startswith(b'ACAA')))
    require(len(local_input.read_bytes().splitlines())==432,'STOP_PILOT_INCOMPLETE')
    for stage in ('sample','cluster','local','fallback'):
        original=load(previous/(stage+'.json'));args=original['argv'].copy()
        changes={'sample':{'--input-file':pos(local_input),'--output-root':pos(out/'samples'),'--expected-total':432},
          'cluster':{'--input-root':pos(out/'samples'),'--output-root':pos(out/'clustered')},
          'local':{'--clustered-root':pos(out/'clustered'),'--encoded-root':pos(encoded),'--output-dir':pos(out/'local')},
          'fallback':{'--input-file':pos(new/'encoded_oligos_ACA.txt'),'--file-decode-results':pos(out/'local/decode_results_all.csv'),'--file-clustered-root':pos(out/'clustered'),'--encoded-root':pos(encoded),'--output-dir':pos(out/'fallback')}}[stage]
        for k,v in changes.items():setflag(args,k,v)
        if stage=='sample':args+=['--expected-local-barcodes','1']
        if stage in ('sample','fallback'):require(flag(args,'--seed')==poolseed('PILOT','SAMPLING',1,1),'STOP_WRAPPER_SEED_INJECTION_MISMATCH')
        invoke(log/'decode',stage,args,original['parent_path'],dict(area='PILOT',mode='prespecified_replay',r=1,t=1,arm='A',file='ACAA',actual_decoder_seed=poolseed('PILOT','SAMPLING',1,1),H_max=15000,primary_abundance_and_channel=original['primary_abundance_and_channel']),P)
    for rel in ['samples/ACAA/sampling_5000/sample_001.txt','clustered/ACAA/sampling_5000/sample_001_crc_passed_consensus.txt']:check(rel,sha(source/rel),sha(out/rel))
    for rel in ['local/decode_results_all.csv','fallback/fallback_per_trial.csv']:
        def scientific(p):
            data=[{k:v for k,v in r.items() if k!='input_file'} for r in rows(p) if r['barcode']=='ACAA' and r['trial']=='1']
            return hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()
        check(rel,scientific(source/rel),scientific(out/rel))
    table(P/'PILOT_DETERMINISM.csv',checks)
    print('PILOT determinism PASS: A/r1/ACAA/t1. Replay excluded from canonical timing and sample.')
if __name__=='__main__':
    try:main()
    except Exception as e:
        dump(P/'replay_STOP.json',dict(reason=str(e),at=utc()));raise
