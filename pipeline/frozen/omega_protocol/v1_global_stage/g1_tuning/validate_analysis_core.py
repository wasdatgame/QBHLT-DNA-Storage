from preflight import P,E,sha,put
from analysis_core import metric,gates
import csv,json,math,datetime
def rows(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def main():
    derived=json.loads((E/'DERIVED_BASELINE_2048.json').read_text(encoding='utf-8-sig'))
    for entry in derived['provenance']:
        if sha(entry['derived_path'])!=entry['derived_sha256']:raise RuntimeError('STOP_G1_TUNING_IDENTITY_MISMATCH')
    data={}
    for arm in ['RSD_B','RB1_B','RSD_A']:
        tau=rows(E/f'derived_baseline_2048/{arm}_TAU.csv');ceil=rows(E/f'derived_baseline_2048/{arm}_CEILING.csv')
        keys={(int(x['r']),x['file'],int(x['t'])) for x in tau}
        assert len(keys)==79872
        c={(int(x['r']),x['file']):int(x['BP_possible']) for x in ceil}
        data[arm]=(metric([math.inf if x['tau']=='INF' else int(x['tau']) for x in tau],c),c)
    failure={(21,'TCG'),(49,'GAG')}
    check=gates(data['RB1_B'][0],[data['RSD_B'][0]],failure,failure,data['RB1_B'][1],[data['RSD_B'][1]])
    assert data['RB1_B'][0]['E_R_H090']==8603.878705929488
    assert data['RB1_B'][0]['H090']==7000
    assert check['gates']==dict.fromkeys('ABCD','PASS')
    for arm,(m,c) in data.items():
        for k in ['E_R_H090','H090','P15000','ceiling']:assert m[k]==derived['arms'][arm][k]
    put('ANALYSIS_CORE_VALIDATION.json',{'status':'PASS','scope':'Metrics/Gates only; full T4 analysis not yet frozen','code_sha256':sha(P/'analysis_core.py'),'derived_record_sha256':sha(E/'DERIVED_BASELINE_2048.json'),'validated_expected_RB1_G0':{'E_R_H090':8603.878705929488,'H090':7000,'gates':check['gates']},'baseline_curves':{k:v[0] for k,v in data.items()}})
    with (P/'ATTEMPT_LOG.csv').open('a',encoding='utf8',newline='') as f:
        w=csv.writer(f);w.writerow(['stage','attempt','status','code_sha256']);w.writerow(['T2_ANALYSIS_CORE',1,'PASS',sha(P/'analysis_core.py')])
    print('ANALYSIS_CORE_VALIDATION PASS; scientific analysis NOT_STARTED')
if __name__=='__main__':main()
