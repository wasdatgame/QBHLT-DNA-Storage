from wrapper.pipeline import *
import re,ast
PROMPT=Path('$USER_PROFILE/Downloads/PROMPT_OMEGA_WRAPPER_PILOT_ST_FINAL.md')
def seal(p):p.with_suffix('.sha256').write_text(sha(p),encoding='ascii')
def main():
    require(not (P/'P2.json').exists(),'Already validated')
    for p,h in [(F/'input/Omega_Baseline_Evaluation_Protocol_v1.md','c39a1b062a79f1274bb6478f06516a43cdaa8b197d29b2f36eb006938e115b09'),(F/'seed_manifest.csv','234bc802519f488882731f6cc32976e2858331987106940ae4be5f1321371aea'),(F/'freeze_record.json','74bb80b5afbf6ef20d53ac84fc40a9116c7cb853ce30c1d20cee2524ed3982d6')]:require(sha(p)==h,'STOP_FREEZE_GATE_MISMATCH')
    require(sha(D/'diagnostic_record.json')=='1d28c4d256de33fe9fe531b1859e10849228d5bb0c06f31be0591fd6000b0e7a','STOP_DIAGNOSTIC_GATE_MISMATCH')
    d=load(D/'diagnostic_record.json')
    require([d[k] for k in ['D1_status','D1_crn_status','D1_inference_structure','U4_status','D2_status','D3_primary_complete','D3_sensitivity_complete','D4_complete','D5_complete']]==['COMPLETE','FULL','PREFIX_CLUSTER_ONLY','RESOLVED','NESTED_EXTENSION_SUPPORTED',True,True,True,True] and d['D1_sampling_seed_mapping']['interface']=='WRAPPER_ONLY','STOP_DIAGNOSTIC_GATE_MISMATCH')
    for p in HASHES:verify(p)
    (P/'tmp').mkdir(exist_ok=True)
    notes=P/'PROTOCOL_INTERPRETATION_NOTES_PILOT.md';instruction=PROMPT.read_text(encoding='utf-8-sig')
    with notes.open('x',encoding='utf-8',newline='\n') as f:f.write((D/'PROTOCOL_INTERPRETATION_NOTES.md').read_text(encoding='utf-8')+'\n'+instruction.split('## NOTE_01 — Cost source',1)[1].split('# 6. Sampling wrapper',1)[0].join(['## NOTE_01 — Cost source','']))
    seal(notes)
    scheduler=dict(workers=4,threads_per_worker=1,concurrent_processes=4,arm_order=['A encoding','B encoding','A decoding','B decoding'],encoding_job='one family x prefix, 96 ordered jobs/arm',decoding_job='one entire family x external trial, all 32 prefixes x 3 files, 9 ordered jobs/arm',queue_order='FIFO: ascending r then cond2 prefix index for encode; ascending r,t for decode',launch='Python ThreadPoolExecutor(4), each job one Cygwin child at a time; internal --workers=1; no per-arm overlap; decoder stages sampler,cluster,local,fallback',timing='perf_counter_ns before pool launch to last native child return. Native H/oligos generated in batch; layout/serialization, hash validation after final child excluded. No replay in budget.',interrupted_batch='Quarantine whole arm-stage batch under INCOMPLETE and restart with identical seeds; retain complete other batches.',worker_scope='canonical PILOT and future measurements; W1 uses historical CLI')
    dump(P/'scheduler_spec.json',scheduler);seal(P/'scheduler_spec.json')
    groups=load(ROOT/'note03_freeze/cond2/cond2_config.json')['groups']
    require(len(groups)==32 and groups==sorted(groups) and groups[0]=='ACA' and groups[-1]=='TGT','STOP_PREFIX_INDEX_AMBIGUOUS')
    mapping=[]
    for i,g in enumerate(groups,1):
        log=N/f'encoder/A/artifact/{g}/encoding.log'
        m=re.search(r'\[seeds\].*master=(\d+), gseed=(\d+)',log.read_text(encoding='utf-8'))
        require(m and tuple(map(int,m.groups()))==(42+1009*i,444+1009*i),'STOP_PREFIX_INDEX_AMBIGUOUS')
        mapping.append(dict(prefix=g,i=i,historical_master=int(m[1]),historical_gseed=int(m[2]),evidence=str(log),sha256=sha(log)))
    table(P/'prefix_index_mapping.csv',mapping)
    print('P0/P1/code/prefix/notes/scheduler PASS',flush=True)
    # Declare metadata vs scientific fields from actual historical schemas before W1b comparisons.
    paths={'local':'file_decode/decode_results_all.csv','fallback':'fallback/fallback_per_trial.csv'}
    schema={}
    for stage,name in paths.items():
        ref=rows(N/f'decoder/A/{name}');fields=list(ref[0])
        keys=['barcode'] if stage=='local' else ['barcode','folder_rsn']
        filt=[x for x in ref if x['trial']=='1']
        require(len({tuple(x[k] for k in keys) for x in filt})==len(filt),'Ambiguous W1b key')
        schema[stage]=dict(reference_file=name,header=fields,key=keys,excluded=['trial']+(['input_file'] if stage=='local' else []),reason='trial excluded per prompt; local input_file is run-path provenance, as classified by Note02 compare_reproduction.py',scientific_fields=[k for k in fields if k not in keys+['trial','input_file']])
    dump(P/'W1B_COMPARISON_SCHEMA.json',schema)
    wrapper=P/'wrapper/pipeline.py';tree=ast.parse(wrapper.read_text(encoding='utf-8'))
    forbidden={'random','shuffle','seed','default_rng','rand','randint','urandom'}
    calls={n.func.attr if isinstance(n.func,ast.Attribute) else getattr(n.func,'id','') for n in ast.walk(tree) if isinstance(n,ast.Call)}
    require(not calls.intersection(forbidden),'STOP_WRAPPER_RNG_INTERFERENCE')
    evidence=[]
    for mode,arms in [('w1a','AB'),('w1b','AB'),('w1_replay','A')]:
        for arm in arms:
            out=P/f'validation/{mode}/{arm}';log=P/f'logs/{mode}/{arm}'
            decode(mode,arm,0,0,artifact(arm),out,log)
            refroot=N/f'decoder/{arm}'
            if mode=='w1a':
                for old,new in [('file_decode/decode_results_all.csv','local/decode_results_all.csv'),('file_decode/success_rate_by_depth.csv','local/success_rate_by_depth.csv'),('file_decode/success_rate_by_barcode_depth.csv','local/success_rate_by_barcode_depth.csv'),('fallback/fallback_decoding_results.csv','fallback/fallback_decoding_results.csv'),('fallback/fallback_per_trial.csv','fallback/fallback_per_trial.csv'),('file_samples/file_bias_summary.csv','samples/file_bias_summary.csv'),('fallback/folder_bias_summary.csv','fallback/folder_bias_summary.csv')]:
                    identical=sha(refroot/old)==sha(out/new)
                    require(identical,'STOP_WRAPPER_REPRODUCTION_MISMATCH '+old+' '+arm)
                    evidence.append(dict(mode=mode,arm=arm,file=new,method='native bytes',digest=sha(out/new),equal=True))
            else:
                for stage,spec in schema.items():
                    rel='local/decode_results_all.csv' if stage=='local' else 'fallback/fallback_per_trial.csv'
                    a=rows(refroot/spec['reference_file']) if mode=='w1b' else rows(P/f'validation/w1b/{arm}'/rel)
                    b=rows(out/rel)
                    require(list(b[0])==spec['header'],'STOP_WRAPPER_REPRODUCTION_MISMATCH header')
                    def canonical(rs):
                        return {tuple(x[k] for k in spec['key']):{k:x[k] for k in spec['scientific_fields']} for x in rs if x['trial']=='1'}
                    A=canonical(a);B=canonical(b)
                    require(len(B)==len(b) and A.keys()==B.keys(),'STOP_WRAPPER_REPRODUCTION_MISMATCH keys '+rel)
                    for key,reference in A.items():
                        for k,v in reference.items():require(B[key][k]==v,('STOP_WRAPPER_NONDETERMINISTIC' if mode=='w1_replay' else 'STOP_WRAPPER_REPRODUCTION_MISMATCH')+' '+repr([rel,key,k,v,B[key][k]]))
                    digest=hashlib.sha256(json.dumps(sorted(B.items()),sort_keys=True).encode()).hexdigest()
                    evidence.append(dict(mode=mode,arm=arm,file=rel,method='native unique key/all scientific fields',digest=digest,equal=True))
            print(mode,arm,'PASS',flush=True)
    table(P/'W1_checks.csv',evidence)
    dump(P/'wrapper_record.json',dict(wrapper_source_sha256=sha(wrapper),config_sha256=sha(CONFIG),parent_hashes={str(p):sha(p) for p in [C/'sampling_total_gaussian_file.py',C/'qblt_exact_cluster_consensus_crc.exe',C/'decoding_file.py',C/'qblt_fallback_global_gaussian_exact.exe']},D1_mapping=load(D/'D1_rng_contract.json')['sampling_seed_mapping'],W1a='PASS',W1b='PASS',schema_sha256=sha(P/'W1B_COMPARISON_SCHEMA.json'),seed_injection='PASS',rng_interference=False,deterministic_replay='PASS',comparison_evidence_sha256=sha(P/'W1_checks.csv')))
    seal(P/'wrapper_record.json')
    for name in ('PROTOCOL_INTERPRETATION_NOTES_PILOT.md','scheduler_spec.json','wrapper_record.json'):
        p=P/name;require(sha(p)==p.with_suffix('.sha256').read_text(),'P2 seal mismatch')
    dump(P/'P2.json',dict(P0='PASS',P1='PASS',code='PASS',prefix='PASS',wrapper='PASS',notes_sha256=sha(notes),scheduler_sha256=sha(P/'scheduler_spec.json'),wrapper_record_sha256=sha(P/'wrapper_record.json'),at=utc()))
if __name__=='__main__':
    try:main()
    except Exception as e:
        dump(P/'validation_STOP.json',dict(reason=str(e),at=utc(),pilot_executed=False));raise
