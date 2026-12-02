"""Regenerate every actual adapter invocation; compare to frozen contract digests."""
from binding_adapter import *
import csv, argparse
def main(attempt,measurement_map=None):
    install();out=R/'contracts'/attempt;out.mkdir(parents=True,exist_ok=False)
    baseline=P/'resume_val02/CONTRACT_COMPARISON_10752.csv'
    need(sha(baseline)=='ac85a4225697bfd51d8393efbba64911399d79341df4b22ba53986416bb11e1b','STOP_PRIOR_CONTRACT_HASH')
    with baseline.open(encoding='utf8',newline='') as f:old=list(csv.DictReader(f))
    mapping=read(measurement_map)['entries'] if measurement_map else [];binding=Binding(R/'main',measurement_map=mapping);prefixes=binding.original.binding()['prefixes'];calls=[];keys=set()
    with (out/'comparison.csv').open('x',encoding='utf8',newline='') as f:
        writer=csv.writer(f);writer.writerow(['ordinal','role','r','prefix','trial','stage','expected','actual','status'])
        for i,row in enumerate(old,1):
            key=tuple(row[k] for k in ('role','r','prefix','trial','stage'));need(key not in keys,'STOP_CONTRACT_DUPLICATE');keys.add(key)
            cfg=binding.original.profile(row['role'],int(row['r']),row['prefix'],int(row['trial']),row['stage'],prefixes)
            actual=binding.invocation(cfg);logical=binding.check(cfg,actual);h=digest(logical)
            need(h==row['logical_sha256'],'STOP_SCIENTIFIC_CONTRACT_DIFFERENCE '+str(i))
            calls.append({'config':cfg,'invocation':actual,'timeout':logical['timeout'],'worker_cap':4,'logical_contract_sha256':h})
            writer.writerow([i,*key,row['logical_sha256'],h,'PASS'])
            if i%128==0:f.flush();print('CONTRACTS',i,10752,flush=True)
    need(len(calls)==10752 and sum(x['config']['stage']=='encoder' for x in calls)==4096,'STOP_CONTRACT_COVERAGE')
    codes={p.name:sha(p) for p in R.glob('*.py')}
    plan={'schema':'R2_ACTUAL_CALL_PLAN','measurement_path_map':mapping,'nominal_calls':calls,'encoding_calls':4096,'decoding_stage_calls':6656,'workers':4,'deadline':'2026-11-18T23:59:00+09:00','code_hashes':codes,'input_hashes':binding.original.binding()['protected_input_hashes'],'active_prefix_rule':'Frozen runner.profile/invocation conditioned only on exact completed encoder dispositions; runtime invocation re-compared to the same frozen function. Nominal decoder list has all 32 prefixes. No seed/row replacement.','analysis_once':True,'thin_slice_included':False}
    write(out/'plan.json',plan)
    write(out/'PASS.json',{'status':'PASS','count':10752,'differences':0,'encoder':4096,'decoder':6656,'at':now(),'code_hashes':codes,'plan_sha256':sha(out/'plan.json'),'comparison_sha256':sha(out/'comparison.csv'),'baseline_sha256':sha(baseline),'comparison_recomputed':True})
    print('CONTRACT_CHECK_PASS',attempt,flush=True)
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--attempt',required=True);ap.add_argument('--measurement-map');a=ap.parse_args()
    try:main(a.attempt,a.measurement_map)
    except BaseException as exc:
        write(R/'contracts'/a.attempt/'STOP.json',{'status':str(exc),'type':type(exc).__name__,'at':now()});raise
