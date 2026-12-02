"""Single post-batch analysis, frozen before any G1 scientific execution."""
from support import *
from analysis_core import metric,gates,expansion,comparisons
import runner,importlib.util

def primary(role):
    tau=[];secondary=defaultdict(Counter);failures=set();ceiling={}
    checkpoint_fields='role r prefix file t checkpoint success recovered_target recovered_all equations_used CRC_pass decoder_status'.split()
    target=P/'analysis'/role;target.mkdir(parents=True,exist_ok=False)
    with (target/'CHECKPOINTS.csv').open('x',encoding='utf8',newline='') as f:
        wr=csv.DictWriter(f,fieldnames=checkpoint_fields,lineterminator='\n');wr.writeheader()
        for r in range(1,65):
            statuses={g:obj(encoded(role,r)/g/'logs/encoder.json')['status'] for g in runner.binding()['prefixes']}
            failures.update((r,g) for g,s in statuses.items() if s!='COMPLETE')
            for t in range(1,14):
                root=measured(role,r,t)
                local=rows(root/'local/decode_results_all.csv') if (root/'local/decode_results_all.csv').exists() else []
                fallback=rows(root/'fallback/fallback_per_trial.csv') if (root/'fallback/fallback_per_trial.csv').exists() else []
                bybar={x['barcode']:x for x in local};fb={(x['barcode'],int(x['folder_rsn'])):x for x in fallback}
                for g,status in statuses.items():
                    for suffix in 'ATC':
                        bar=g+suffix;key=dict(role=role,r=r,prefix=g,file=bar,t=t);first=None
                        for h in range(0,15001,1000):
                            if status!='COMPLETE':
                                s=rec=eq=crc=0;allrec='';stage=status
                            elif h==0 or bybar[bar]['success']=='1':
                                x=bybar[bar];s=int(x['success']);rec=int(x['recovered_symbols']);eq=int(x['equations_used']);crc=int(x['crc_pass_consensus']);allrec='';stage='LOCAL' if h==0 else 'ABSORBED_LOCAL_SUCCESS'
                            else:
                                x=fb[bar,h];s=int(x['fallback_success']);rec=int(x['recovered_target_symbols']);eq=int(x['equations_used']);crc=int(x['crc_pass_clusters']);allrec=int(x['recovered_all_symbols']);stage='FALLBACK'
                            if first is None and s:first=h//1000
                            wr.writerow(dict(**key,checkpoint=h,success=s,recovered_target=rec,recovered_all=allrec,equations_used=eq,CRC_pass=crc,decoder_status=stage))
                            secondary[h].update(units=1,native_checkpoint_success=s,recovered_target_sum=rec,equations_sum=eq,CRC_pass_sum=crc,fallback_executed=int(stage=='FALLBACK'),recovered_all_sum=int(allrec or 0),recovered_all_available=int(allrec!=''))
                        tau.append(dict(**key,tau=first if first is not None else 'INF',H_final=15000,final_success=int(first is not None)))
            ceiling.update(compute_ceiling(role,r,statuses))
    require(len(tau)==79872 and len(ceiling)==6144,'STOP_ANALYSIS_KEY_COUNT')
    table(target/'TAU.csv',tau)
    table(target/'SECONDARY.csv',[dict(role=role,H=h,stage='LOCAL' if h==0 else 'FOLDER_OR_ABSORBED',**x) for h,x in sorted(secondary.items())])
    table(target/'CEILING.csv',[dict(role=role,r=r,file=bar,BP_possible=v) for (r,bar),v in sorted(ceiling.items())])
    return metric([math.inf if x['tau']=='INF' else x['tau'] for x in tau],ceiling),ceiling,failures

def compute_ceiling(role,r,statuses):
    work=P/'analysis'/role/'ceiling'/f'r{r:02}';work.mkdir(parents=True,exist_ok=False)
    result={(r,g+s):0 for g,status in statuses.items() if status!='COMPLETE' for s in 'ATC'}
    if len(result)==96:return result
    positive=work/'local_positive';positive.mkdir()
    data=defaultdict(list)
    for x in rows(measured(role,r,1)/'samples/oligo_abundance_profile.csv'):
        if x['barcode'][-1]!='G' and float(x['raw_abundance_weight'])>0:data[x['barcode']].append(x['sequence'])
    for g,status in statuses.items():
        if status=='COMPLETE':
            for s in 'ATC':(positive/(g+s+'.txt')).write_bytes(''.join(x+'\n' for x in data[g+s]).encode('ascii'))
    exe=ROOT/'v1_diagnostics/instrumentation/ceiling_driver.exe'
    run_aux([pos(exe),pos(encoded(role,r)/'encoded_oligos_all_32_groups.txt'),pos(encoded(role,r)),pos(positive),'primary',pos(work/'ceiling.csv')],work/'execution',exe,'e832be41e4808c747658eece87086db769b5c597fa82668b3b1a7b0aa47fc6cc')
    for x in rows(work/'ceiling.csv'):result[r,x['file']]=int(x['BP_possible'])
    require(len(result)==96,'STOP_CEILING_KEY_COUNT');return result

def old_data():
    rec=obj(E/'DERIVED_BASELINE_2048.json')
    for x in rec['provenance']:verified(x['derived_path'],x['derived_sha256'])
    curves=obj(P/'ANALYSIS_CORE_VALIDATION.json')['baseline_curves']
    ceilings={arm:{(int(x['r']),x['file']):int(x['BP_possible']) for x in rows(E/f'derived_baseline_2048/{arm}_CEILING.csv')} for arm in curves}
    return curves,ceilings

def main():
    frozen=obj(P/'G1_ANALYSIS_CODE_FREEZE.json')
    for name,h in frozen['code_hashes'].items():verified(P/name,h)
    require(not (P/'ANALYSIS_STARTED.json').exists(),'STOP_G1_ANALYSIS_ALREADY_STARTED')
    for n in range(1,17):
        p=P/f'batch_gates/batch{n:02}.json';r=obj(p)
        require(r['status']=='PASS','STOP_G1_BATCH_INCOMPLETE')
        for name,h in r['persistent_hashes'].items():verified(P/name,h)
    require(obj(P/'T3_ALL_CHECKS.json')['status']=='PASS','STOP_G1_T3_INCOMPLETE')
    put(P/'ANALYSIS_STARTED.json',dict(at=now(),freeze_sha256=sha(P/'G1_ANALYSIS_CODE_FREEZE.json'),single_pass=True))
    base,oldceil=old_data();new={role:primary(role) for role in ROLES}
    allfour={'RSD/G0':base['RSD_B'],'RB1/G0':base['RB1_B'],'RSD/G1':new[ROLES[0]][0],'RB1/G1':new[ROLES[1]][0]}
    extend=expansion(allfour)
    put(P/'EXPANSION_DECISION.json',dict(expansion_required=extend,H_final=15000,comparison=allfour,extension_executed=False))
    if extend:raise RuntimeError('STOP_EXPANSION_REQUIRED')
    fixedfail={(21,'TCG'),(49,'GAG')}
    decisions={};compare={}
    for role in ROLES:
        is_rb=role=='RB1_G1_B';refs=['RB1_B','RSD_B'] if is_rb else ['RSD_B']
        decisions[role]=gates(new[role][0],[base[k] for k in refs],new[role][2],fixedfail,new[role][1],[oldceil[k] for k in refs])
        compare[role]=comparisons(new[role][0],base['RSD_B'],base['RB1_B'],base['RSD_A'])
    put(P/'G1_METRICS_GATES_COMPARISONS.json',dict(metrics=allfour,gates=decisions,comparisons=compare,RB1_G0_gates_reused=obj(E/'DERIVED_BASELINE_2048.json')['RB1_Gate_A_D']))
    from scientific_diagnostics import diagnostics
    diagnostics()
    winnerfile=E/'global_winner_selection.py';verified(winnerfile,'2f38e97c0f020f7581226df6b18896262baaa6e4b093c930a39c8ae5d65cfa83')
    spec=importlib.util.spec_from_file_location('frozen_winner',winnerfile);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    inputs={'RB1/G0':dict(gates=dict.fromkeys('ABCD','PASS'),E_R_H090=base['RB1_B']['E_R_H090'],H090=base['RB1_B']['H090'])}
    for role,label in zip(ROLES,['RSD/G1','RB1/G1']):inputs[label]=dict(gates=decisions[role]['gates'],E_R_H090=new[role][0]['E_R_H090'],H090=new[role][0]['H090'])
    winner=module.select_winner(inputs)
    eligible=[k for k,v in inputs.items() if all(x=='PASS' for x in v['gates'].values())]
    minimum=min(inputs[k]['E_R_H090'] for k in eligible);tied=[k for k in eligible if abs(inputs[k]['E_R_H090']-minimum)<=1e-9]
    put(P/'WINNER_SELECTION_RECORD.json',dict(inputs=inputs,eligible=eligible,tied=tied,tie_break_used=len(tied)>1,winner=winner,code_sha256=sha(winnerfile),mechanical_only=True,omega_opt_declared=False))
    registry=rows(E/'CANDIDATE_REGISTRY_GLOBAL_v1.csv')
    # Preserve all historical rows/fields in a new version; append scientific status records.
    fields=list(registry[0]);extra=['evaluation_role','new_evaluation_status','result_record']
    rowsout=[{**x,**dict.fromkeys(extra,'')} for x in registry]
    for role in ROLES:rowsout.append({**dict.fromkeys(fields,''),'evaluation_role':role,'new_evaluation_status':'EVALUATED_TUNING','result_record':str(P/'G1_TUNING_RESULT_RECORD.json')})
    table(P/'CANDIDATE_REGISTRY_GLOBAL_v2.csv',rowsout)
    heldout=E/'HELDOUT_ACCESS_LOG.json';verified(heldout,'ded3e27336a9c3ecb48556f6f469004d5bdf6f4bf3938ab8d7539ca67fe38b4c')
    artifacts={str(p.relative_to(P)):sha(p) for p in (P/'analysis').rglob('*') if p.is_file()}
    for name in ['WINNER_SELECTION_RECORD.json','G1_METRICS_GATES_COMPARISONS.json','T3_ALL_CHECKS.json','G1_ANALYSIS_CODE_FREEZE.json','EXPANSION_DECISION.json','CANDIDATE_REGISTRY_GLOBAL_v2.csv']:artifacts[name]=sha(P/name)
    put(P/'G1_TUNING_RESULT_RECORD.json',dict(status='READY_FOR_GLOBAL_FINALIST_PREPARATION_APPROVAL',metrics=allfour,gates=decisions,comparisons=compare,winner_record_sha256=sha(P/'WINNER_SELECTION_RECORD.json'),artifact_hashes=artifacts,heldout_decoding_started=False,finalist_prep_started=False,omega_opt_declared=False,heldout_access_log_unchanged=True,at=now()))
    print('READY_FOR_GLOBAL_FINALIST_PREPARATION_APPROVAL',flush=True)
if __name__=='__main__':main()
