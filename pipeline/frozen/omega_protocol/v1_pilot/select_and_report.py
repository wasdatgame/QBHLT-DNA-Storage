from wrapper.pipeline import *
def mdtable(data,keys):
    return ['| '+' | '.join(keys)+' |','| '+' | '.join('---' for _ in keys)+' |']+['| '+' | '.join(str(x[k]) for k in keys)+' |' for x in data]
def select_sealed_grid(path):
    # This routine takes exactly one decision input: the sealed feasible grid.
    grid=rows(path)
    feasible=[x for x in grid if x['feasible']=='True']
    require(feasible,'STOP_BUDGET_INSUFFICIENT')
    minimum=min(float(x['SE']) for x in feasible)
    eligible=[x for x in feasible if float(x['SE'])<=1.05*minimum]
    selected=max(eligible,key=lambda x:(int(x['S']),int(x['T'])))
    selected_grid=[dict(**x,within_1p05_SEmin=x['feasible']=='True' and float(x['SE'])<=1.05*minimum,selected=x is selected) for x in grid]
    return selected,minimum,len(feasible),selected_grid
def main():
    manifest=P/'ST_SELECTION_INPUT_HASHES.csv';mh=sha(manifest)
    require(mh==(P/'ST_SELECTION_INPUT_HASHES.sha256').read_text(),'STOP_SELECTION_INPUT_CHANGED')
    sealed=rows(manifest)
    require(all(sha(x['path'])==x['sha256'] and Path(x['path']).stat().st_size==int(x['bytes']) for x in sealed),'STOP_SELECTION_INPUT_CHANGED')
    dump(P/'selection_started.json',dict(at=utc(),selection_input_sha256=mh))
    selected,minimum,count,output=select_sealed_grid(P/'ST_FEASIBLE_GRID.csv')
    table(P/'ST_SELECTION_GRID.csv',output)
    c={x['component']:x for x in rows(P/'PILOT_VARIANCE_COMPONENTS.csv')}
    timing=rows(P/'PILOT_COST_SUMMARY.csv');a,b=timing
    se=float(selected['SE']);ss=int(selected['S']);tt=int(selected['T'])
    st=dict(S_final=ss,T_final=tt,SE_min=minimum,SE_selected=se,SE_selected_over_SE_min=se/minimum if minimum else None,
       combined_fixed_Ahat=float(c['Ahat']['truncated']),sigma_g2=float(c['sigma_g2']['truncated']),sigma_t2=float(c['sigma_t2']['truncated']),
       E_A_seconds_per_family=float(a['E_seconds_per_family']),E_B_seconds_per_family=float(b['E_seconds_per_family']),
       D_A_seconds_per_family_trial=float(a['D_seconds_per_family_trial']),D_B_seconds_per_family_trial=float(b['D_seconds_per_family_trial']),
       Cost_A_selected_seconds=float(selected['Cost_A_seconds']),Cost_B_selected_seconds=float(selected['Cost_B_seconds']),max_cost_selected_seconds=float(selected['max_cost_seconds']),
       budget_seconds=21600,feasible_pair_count=count,selection_rule='Among feasible pairs with SE<=1.05*SE_min, maximize S then maximize T.',variance_method='PREFIX_SCALE_NESTED_ANOVA_EXACT_FORMULA',negative_components_truncated=[k for k,x in c.items() if x['was_negative']=='True'],ST_selection_input_hashes_sha256=mh,pilot_family_count=3,pilot_trial_count=3,H_max=15000)
    dump(P/'ST_SELECTION.json',st)
    audit=load(P/'planning_audit.json');wrapper=load(P/'wrapper_record.json')
    rec=dict(protocol_md_sha256=sha(F/'input/Omega_Baseline_Evaluation_Protocol_v1.md'),seed_manifest_sha256=sha(F/'seed_manifest.csv'),freeze_record_sha256=sha(F/'freeze_record.json'),diagnostic_record_sha256=sha(D/'diagnostic_record.json'),wrapper_record_sha256=sha(P/'wrapper_record.json'),interpretation_notes_sha256=sha(P/'PROTOCOL_INTERPRETATION_NOTES_PILOT.md'),scheduler_spec_sha256=sha(P/'scheduler_spec.json'),ST_selection_input_hashes_sha256=mh,wrapper_validation_pass=True,pilot_complete=True,CRN_status=audit['CRN_status'],monotonicity_reversal_count=audit['monotonicity_reversal_count'],prefix_scale_variance_components=list(c.values()),timing_summary=timing,S_final=ss,T_final=tt,ST_selection_sha256=sha(P/'ST_SELECTION.json'),pilot_executed=True,ST_selected=True,main_measurement_executed=False,tuning_seed_used=False,heldout_seed_used=False,omega_candidate_generated=False,custom_pmf_implemented=False,canonical_batch_interruptions=len(list((P/'INCOMPLETE').glob('*'))),created_at_kst=utc())
    dump(P/'pilot_record.json',rec);prhash=sha(P/'pilot_record.json');(P/'pilot_record.sha256').write_text(prhash,encoding='ascii')
    report=['# Ω Wrapper 검증, PILOT 및 표본 배분','', '## A. Input Gates','', 'P0, P1 및 코드 해시 검증 통과. 32개 prefix의 1-based 인덱스를 historical 인코더 로그의 local/global seed와 대조했다.','']
    report+=mdtable([{'file':k,'SHA-256':rec[k]} for k in ('protocol_md_sha256','seed_manifest_sha256','freeze_record_sha256','diagnostic_record_sha256')],['file','SHA-256'])
    report+=['','## B. Interpretation notes','',(P/'PROTOCOL_INTERPRETATION_NOTES_PILOT.md').read_text(encoding='utf-8'),'','## C. Wrapper','',
      'W1-a에서 historical CLI(3 trials, H=5000)의 A/B local 및 fallback scientific CSV를 byte 단위로 확인했다. Local CSV의 경로 필드까지 비교하기 위해 재생성된 CRC consensus를 전수 byte 대조한 뒤 동일한 historical 입력 경로로 local stage를 실행했다.',
      'W1-b에서는 internal trial=1로 실행했다. Local은 barcode, fallback은 (barcode,folder_rsn)을 key로 사용했다. Local input_file은 경로 metadata로 분리했고 나머지 scientific field를 exact 비교했다. W1-b schema는 비교 전에 저장했다.',
      'W1의 historical seed 및 PILOT의 manifest uint32 전달을 확인했다. Wrapper에는 RNG 생성·소비나 seed 재변환이 없다. 동일한 W1 operational A 단위의 canonical scientific hash도 일치했다.',
      'PILOT decoding은 --trials 1, --bias-seed 20260819, primary σ 모수 1.05/0.15/[0.80,1.30], multiplier/weight mean=1, IDS 0.00595/0.0011/0.00025, L=5000, s=1000, H_max=15000을 사용했다. CLI와 native effective-config 출력은 PILOT_EFFECTIVE_CONFIG.csv에 기록했다.',
      '','## D. PILOT execution','',
      'RSD+A와 RSD+B 각각 3 families × 3 external trials × 32 prefixes × A/T/C를 완료했다. 각 arm의 고유 단위는 864개다. Encoder 한도는 1000 graphs/seed, 최대 5 seeds였다.',
      f'CRN 결과 {rec["CRN_status"]}. 같은 family/prefix에서 입력 source, global H 및 oligo 바이트를 확인했다. 실제 seed, local/folder abundance 및 local 관측 stream 요약을 대조했다. 개별 read별 RNG 상태의 근거는 동결된 D1 contract이며 PILOT decoder에는 별도 계측을 추가하지 않았다.',
      'Canonical 실행의 모든 자식 프로세스가 정상 종료했다. 단위별 cap 도달 여부는 PILOT_RAW.csv에 보존했다. 외부 trial 번호와 내부 trial=1을 구별했다. A/r1/ACAA/t1 결정론 재실행은 네 배치 종료 후 수행했고 timing과 표본에서 제외했다.',
      '', '## E. Monotonicity sanity','']
    report+=mdtable(rows(P/'PILOT_MONOTONICITY_SANITY.csv'),['arm','transitions','affected_units','first_examples'])
    report+=['','## F. Exact prefix-scale ANOVA','', '계획 변수는 A−B capped 첫 성공 비용이다. 각 prefix 안의 A/T/C 세 파일을 평균한 288개 Y를 사용했다.']
    report+=['']+mdtable(rows(P/'PILOT_ANOVA_PREFIX_SCALE.csv'),['source','SS','df','MS'])
    report+=['']+mdtable(list(c.values()),['component','raw','truncated','was_negative'])
    report+=['',f'SS 합 검산 절대 오차 {audit["absolute_SS_identity_error"]:.12g}.','', '## G. File-level descriptive analysis','',
      'PILOT_FILE_LEVEL_ANOVA_DESCRIPTIVE.csv에 prefix, file|prefix, graph|file, trial|graph 분해를 별도 기록했다. 이 분해는 기술 통계 전용이며 S,T 선택에 사용하지 않았다.',
      '', '## H. Timing / Cost','', '4개 worker, worker당 1 thread. A encoding → B encoding → A decoding → B decoding 순서로 arm/stage별 독립 실행했다. E는 canonical 인코딩 배치 벽시계 시간/3, D는 canonical 복호 배치 벽시계 시간/9이다. Cost_a(S,T)=S·E_a+S·T·D_a. 두 arm의 비용 중 큰 값이 21600초 이하인 경우만 feasible로 분류했다.','']
    report+=mdtable(timing,['arm','T_enc_batch_seconds','T_dec_batch_seconds','E_seconds_per_family','D_seconds_per_family_trial'])
    report+=['','## I. S,T','',f'ST-selection 입력 SHA-256 {mh}',f'Feasible {count}쌍. SE_min={minimum:.12g}, 1.05 기준={1.05*minimum:.12g}. 선택 S={ss}, T={tt}, SE={se:.12g}. A 비용={st["Cost_A_selected_seconds"]:.9f}초, B 비용={st["Cost_B_selected_seconds"]:.9f}초.',
      '선택은 고정한 ST_FEASIBLE_GRID.csv를 읽어 한 번만 수행했다.','', '## J. Limitations','',
      '결과는 고정된 bias seed의 한 abundance realization에 조건부다. HELDOUT에서도 abundance는 동일하고 graph, read sampling 및 channel error가 새로 독립화된다. Historical ceiling 1.0은 이후 실제 TUNING graph와 고정 abundance에서 구할 current-realization ceiling을 대신할 수 없다. PILOT은 main inference에 사용하지 않는다.',
      '', '## K. 상태','', 'wrapper frozen: YES','PILOT complete: YES','S,T selected: YES','main baseline: NOT STARTED','TUNING used: NO','HELDOUT used: NO','Ω candidate generated: NO','custom PMF: NO']
    (P/'PILOT_REPORT_KO.md').write_text('\n'.join(report)+'\n',encoding='utf-8')
    # Canonical scientific files were sealed per batch. Bind those manifests into the final inventory.
    files=[p for p in P.rglob('*') if p.is_file() and ('batches' not in p.relative_to(P).parts or p.name in ('complete.json','output_hashes.csv')) and p.name!='PILOT_HASHES.csv']
    table(P/'PILOT_HASHES.csv',[dict(role='batch_manifest_or_record' if 'batches' in p.relative_to(P).parts else 'pilot_artifact',path=str(p),sha256=sha(p),bytes=p.stat().st_size) for p in sorted(files)])
    require(all(sha(x['path'])==x['sha256'] for x in sealed) and sha(manifest)==mh and sha(P/'pilot_record.json')==prhash,'Final integrity error')
    print(json.dumps({**st,'pilot_record_sha256':prhash,'wrapper_record_sha256':rec['wrapper_record_sha256'],'CRN_status':rec['CRN_status'],'reversals':rec['monotonicity_reversal_count']},indent=2))
if __name__=='__main__':
    try:main()
    except Exception as e:
        dump(P/'selection_STOP.json',dict(reason=str(e),at=utc()));raise
