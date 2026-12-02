"""New G1 execution audits only; never executes historical Gates."""
from support_lock_v7 import *
import runner_lock_v7 as runner

def encoding_integrity():
    differences=[];proofs=[];failedsets={role:set() for role in ROLES};d1=0
    freeze=obj(E/'g1_freeze/CANDIDATE_G1_FREEZE_RECORD.json')
    require(freeze['loader_roundtrip']=='BIT_IDENTICAL_FULL_PMF_AND_CDF','STOP_G1_NOT_APPLIED')
    for r in range(1,65):
        for g in runner.binding()['prefixes']:
            records={role:obj(encoded(role,r)/g/'logs/encoder.json') for role in ROLES}
            for role,record in records.items():
                c=record['config'];require(c['GLOBAL_POLICY']=='G1_RESIDUAL_RSD_B5000_v1' and c['global_tuple_id']=='G1' and c['global_pmf_sha256']=='88a6a625950335a58ed2dcb2e9a1b0eac072a6025bef0da25ccfb17c5891bd2f','STOP_G1_NOT_APPLIED')
                if record['status']!='COMPLETE':failedsets[role].add((r,g))
                if record['status']!='LOCAL_PREFIX_FAILURE':require(record['local_invariance']['comparison']=='LOCAL_H_DROPLET_OLIGO_BYTE_IDENTICAL','STOP_G1_LOCAL_INVARIANCE_BROKEN')
            if records[ROLES[0]]['status']!=records[ROLES[1]]['status']:raise RuntimeError('STOP_G1_GLOBAL_INVARIANCE_BROKEN')
            if records[ROLES[0]]['status']!='COMPLETE':
                if r==1 and g in runner.binding()['prefixes'][:4]:proofs.append(dict(r=r,prefix=g,status='EXCLUDED_GLOBAL_ENCODING_FAILURE'))
                continue
            globs={role:global_parts(encoded(role,r)/g) for role in ROLES}
            require(globs[ROLES[0]]==globs[ROLES[1]],'STOP_G1_GLOBAL_INVARIANCE_BROKEN')
            replay=r==1 and g in runner.binding()['prefixes'][:4]
            for role in ROLES:
                if (r,g) in {(21,'TCG'),(49,'GAG')}:differences.append(dict(role=role,r=r,prefix=g,status='G0_ENCODING_FAILED_NOT_COMPARABLE'));continue
                reference=E/'gg2'/('RSD_B' if role==ROLES[0] else 'RB1_B')/f'r{r:02}'/g
                equal=globs[role]==global_parts(reference)
                differences.append(dict(role=role,r=r,prefix=g,status='IDENTICAL_TO_G0' if equal else 'DIFFERENT_FROM_G0'));replay|=equal
            degrees=[len(row) for row in graph(encoded(ROLES[0],r)/g)[1296:]];d1+=degrees.count(1)
            if replay:
                exe=P/'degree_replay_probe.exe';h=obj(P/'G1_DEGREE_REPLAY_PROBE.json')['exe_sha256'];verified(exe,h)
                work=P/'degree_replay'/f'r{r:02}'/g;cfg=records[ROLES[0]]['config']
                run_aux([pos(exe),pos(cfg['global_pmf_path']),str(cfg['global_seed'])],work,exe,h)
                expected=[int(x) for x in read(work/'stdout').splitlines()]
                require(expected==degrees,'STOP_G1_NOT_APPLIED')
                proofs.append(dict(r=r,prefix=g,status='204_DEGREES_IDENTICAL_BOTH_ARMS',output_sha256=sha(work/'stdout')))
    require(failedsets[ROLES[0]]==failedsets[ROLES[1]],'STOP_G1_GLOBAL_INVARIANCE_BROKEN')
    require(any(x['status']=='DIFFERENT_FROM_G0' for x in differences) and d1>0,'STOP_G1_NOT_APPLIED')
    table(P/'G1_VS_G0_GLOBAL_DIFF.csv',differences)
    put(P/'G1_ENCODING_INTEGRITY.json',dict(status='PASS',both_arms_global_identical=True,local_identity='PASS',degree_replays=proofs,global_degree1_rows=d1,failed_sets={k:sorted(v) for k,v in failedsets.items()},loader_CDF_reused_record_sha256=sha(E/'g1_freeze/CANDIDATE_G1_FREEZE_RECORD.json')))

def subset_audit(role):
    result=[]
    native=Path(runner.binding()['decoder_templates']['local']['path']);nativeh=runner.binding()['decoder_templates']['local']['sha256']
    instrument=ROOT/'v1_diagnostics/instrumentation/fallback_observe.exe';ih='4d738f2f4370007c94a04210ad71708fbd0db35b0cd370099f18a944af683de4'
    for t in range(1,4):
        root=measured(role,1,t);active=obj(encoded(role,1)/'POOL_COMPLETE.json')['active_prefixes'] if (encoded(role,1)/'POOL_COMPLETE.json').exists() else [];work=P/'audits'/role/f'r01_t{t:02}'
        if not active:
            result.extend(dict(role=role,r=1,t=t,prefix=g,status='NO_DECODING_ENCODING_FAILURE',paired_keys=3) for g in runner.binding()['prefixes'][:4]);continue
        cfg=runner.profile(role,1,active[0],t,'local',active);args=runner.invocation(cfg)['argv'].copy();args[1]=pos(native);setarg(args,'--output-dir',pos(work/'native_local'))
        run_aux(args,work/'native_local_execution',native,nativeh)
        for name in ['decode_results_all.csv','decode_summary.csv','decode_summary_by_sampling.csv']:
            if (root/'local'/name).exists():require((work/'native_local'/name).exists() and sha(root/'local'/name)==sha(work/'native_local'/name),'STOP_INSTRUMENTATION_ALTERS_OUTPUT')
        # Same context keeps input_file byte-identical; compare complete science CSV.
        require(sha(root/'local/decode_results_all.csv')==sha(work/'native_local/decode_results_all.csv'),'STOP_INSTRUMENTATION_ALTERS_OUTPUT')
        cfg=runner.profile(role,1,active[0],t,'fallback',active);args=runner.invocation(cfg)['argv'].copy();setarg(args,'--file-decode-results',pos(work/'native_local/decode_results_all.csv'));setarg(args,'--output-dir',pos(work/'native_fallback'))
        fbexe=Path(runner.binding()['decoder_templates']['fallback']['path']);fbhash=runner.binding()['decoder_templates']['fallback']['sha256']
        run_aux(args,work/'native_fallback_execution',fbexe,fbhash)
        for name in ['fallback_per_trial.csv','fallback_decoding_results.csv']:require(sha(root/'fallback'/name)==sha(work/'native_fallback'/name),'STOP_INSTRUMENTATION_ALTERS_OUTPUT')
        old=old_measure(role,1,t)
        # Local input sequences are unchanged. Global sequence bytes are permitted
        # to differ; compare abundance by fixed within-prefix oligo index.
        for name,fields in [('samples/oligo_abundance_profile.csv',['barcode','file_bias_sigma','raw_abundance_weight','within_local_sampling_probability']),('fallback/oligo_abundance_profile.csv',['barcode','folder_oligo_index','file_bias_sigma','raw_abundance_weight','within_folder_sampling_probability']),('samples/manifest_all.csv',['barcode','trial','seed','source_pool_oligos','read_count','unique_source_oligos','substitutions','deletions','insertions'])]:
            a=rows(root/name);b=rows(old/'scratch'/name)
            for g in runner.binding()['prefixes'][:4]:
                if g not in active:continue
                def canon(rr):return [[x[k] for k in fields] for x in rr if x['barcode'][:3]==g]
                require(canon(a)==canon(b),'STOP_G1_CRN_BROKEN '+name)
        local=rows(root/'local/decode_results_all.csv');fb=rows(root/'fallback/fallback_per_trial.csv')
        for g in runner.binding()['prefixes'][:4]:
            if g not in active:
                result.append(dict(role=role,r=1,t=t,prefix=g,status='NO_DECODING_ENCODING_FAILURE',paired_keys=3));continue
            dest=work/'read_order'/g;dest.mkdir(parents=True,exist_ok=False);table(dest/'local.csv',[x for x in local if x['prefix']==g])
            args=runner.invocation(cfg)['argv'].copy();args[0]=pos(instrument)
            setarg(args,'--input-file',pos(encoded(role,1)/g/f'encoded_oligos_{g}.txt'));setarg(args,'--file-decode-results',pos(dest/'local.csv'));setarg(args,'--output-dir',pos(dest/'sidecar'))
            run_aux(args,dest/'execution',instrument,ih)
            require(rows(dest/'sidecar/fallback_per_trial.csv')==[x for x in fb if x['prefix']==g],'STOP_INSTRUMENTATION_ALTERS_OUTPUT')
            oldstreamroot=old/'audit'/g/'sidecar'
            refpath=old/'audit'/g/('index_hashes.csv' if role==ROLES[0] else 'comparison.csv')
            reference={(x['file'],int(x['H'])):x for x in rows(refpath)}
            for s in 'ATC':
                bar=g+s;stream=dest/f'sidecar/{bar}_1.indices';data=stream.read_bytes().splitlines(keepends=True) if stream.exists() else []
                for depth in range(1000,15001,1000):
                    oldrow=reference[bar,depth];digest=hashlib.sha256(b''.join(data[:depth])).hexdigest()
                    require(min(len(data),depth)==int(oldrow['sampled_count']) and digest==oldrow['index_order_sha256'],'STOP_G1_CRN_BROKEN READ_ORDER')
                # Instrument dumps mt19937_64 sampling/error states, independent
                # of sequence substitutions. Validate actual checkpoint states.
                state=dest/f'sidecar/{bar}_1.states';oldstate=oldstreamroot/f'{bar}_1.states'
                if state.exists() or oldstate.exists():require(state.exists() and oldstate.exists() and sha(state)==sha(oldstate),'STOP_G1_CRN_BROKEN RNG_FLOW')
                else:require(not data,'STOP_G1_CRN_RNG_EVIDENCE_MISSING')
            result.append(dict(role=role,r=1,t=t,prefix=g,status='BYTE_IDENTICAL_ON_OFF_AND_CRN',paired_keys=3))
    put(P/'audits'/role/'COMPLETE.json',dict(status='PASS',fixed_subset_keys=36,checks=result))
