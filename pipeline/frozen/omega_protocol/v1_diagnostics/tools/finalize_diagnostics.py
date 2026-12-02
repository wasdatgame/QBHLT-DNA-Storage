from common import *
import hashlib
NOTE='PROTOCOL_INTERPRETATION_NOTE_01: 최종 Cost(S, T)는 §7 본문에 따라 pilot에서 측정한 값을 사용한다. D5는 timing methodology를 검증하고 planning용 사전 runtime estimate를 제공한다.'
def table(rows,keys):
 return ['| '+' | '.join(keys)+' |','| '+' | '.join('---' for _ in keys)+' |']+['| '+' | '.join(str(r[k]).replace('|','/') for k in keys)+' |' for r in rows]
def main():
 guard(not (D/'STOP.json').exists(),'Prior STOP exists')
 for n in ('execution_D1_D2_complete.json','execution_D3_D4_complete.json','execution_D5_complete.json'):guard((D/n).is_file(),'Diagnostic execution incomplete')
 d1=load(D/'D1_rng_contract.json');d2=load(D/'D2_nested_extension.json');d3=read(D/'D3_summary.csv');d4=read(D/'D4_DEGREE_DIAGNOSTIC.csv');d5=read(D/'D5_summary.csv')
 # Supplement native timing details directly from saved raw manifests; no workload reruns.
 details=[]
 for arm in 'AB':
  for p in PREFIXES:
   root=D/f'runs/cost/decoder/{arm}/{p}'
   samples={(r['barcode'],r['trial']):r for r in read(root/'samples/manifest_all.csv')}
   fall={(r['barcode'],r['trial'],int(r['folder_rsn'])):r for r in read(root/'fallback/fallback_per_trial.csv')}
   for local in read(root/'local/decode_results_all.csv'):
    key=local['barcode'],local['trial'];islocal=local['success']=='1';last=None if islocal else fall[*key,d2['effective_h_max']]
    details.append(dict(arm=arm,prefix=p,file=key[0],trial=int(key[1]),H_max=d2['effective_h_max'],
      sampling_wall_seconds=float(samples[key]['elapsed_seconds']),remaining_stage_wall_seconds='NA_SHARED_PREFIX_BATCH_SEE_D5_COST',CPU_seconds='NOT_COLLECTED',
      processed_reads=5000+(0 if islocal else d2['effective_h_max']),checkpoint_count=1+(0 if islocal else d2['effective_h_max']//1000),
      success_failure='BP_SUCCESS' if islocal or last['fallback_success']=='1' else 'BP_FAILURE',
      pipeline_execution_status='SUCCESS',timing_scope='sampling per file/trial; cluster/local/fallback native process wall measured only at prefix batch scope'))
 write('D5_decoder_unit_details.csv',details)
 # Native abundance profiles and the C++ keyed construction establish within-condition arm CRN.
 crn=[]
 for condition in ('primary','sensitivity'):
  profiles=[load(D/f'runs/ceiling/{condition}/{a}/local_positive/abundance.json') for a in 'ABC']
  equal=profiles[0]['weights']==profiles[1]['weights']==profiles[2]['weights']
  guard(equal,'STOP_INSTRUMENTATION_INTERFERENCE D3 arm abundance')
  crn.append(dict(condition=condition,local_abundance_A_B_C_exact=equal,
   folder_abundance_A_B_C_rule='same frozen mt19937_64/stable_text_seed implementation, bias_seed, barcode, distribution parameters, per-barcode strand count/order; weights do not depend on sequence contents',
   trial_scope='fixed across historical trials1..3; one unique realization',
   local_weight_sha256=hashlib.sha256(json.dumps(profiles[0]['weights'],sort_keys=True,separators=(',',':')).encode()).hexdigest()))
 write('evidence/D3_abundance_crn.csv',crn)
 # Preserve frozen protocol/code and every historical graph/oligo read by the diagnostics.
 checks=[]
 fr=load(F/'freeze_record.json')
 for r in fr['files']+fr['supplemental_records']:
  actual=sha(r['path']);checks.append(dict(role='freeze',path=r['path'],expected_sha256=r['sha256'],actual_sha256=actual,exact=actual==r['sha256']))
 for r in read(F/'code_hash_list.csv')+read(F/'source_hash_list.csv')+read(D/'evidence/historical_artifact_hashes.csv'):
  actual=sha(r['path']);checks.append(dict(role='code_source_historical_artifact',path=r['path'],expected_sha256=r['sha256'],actual_sha256=actual,exact=actual==r['sha256']))
 write('evidence/frozen_preservation_check.csv',checks)
 guard(all(r['exact'] for r in checks),'STOP_FREEZE_GATE_MISMATCH final preservation')
 guard(sha(F/'freeze_record.json')=='74bb80b5afbf6ef20d53ac84fc40a9116c7cb853ce30c1d20cee2524ed3982d6','STOP_FREEZE_GATE_MISMATCH')
 guard(len(read(D/'D3_STRUCTURAL_CEILING.csv'))==576 and len(read(D/'D4_d1_by_block.csv'))==288,'Incomplete D3/D4')
 guard(NOTE in (D/'PROTOCOL_INTERPRETATION_NOTES.md').read_text(encoding='utf-8'),'Missing interpretation note')
 record=dict(protocol_md_sha256=sha(F/'input/Omega_Baseline_Evaluation_Protocol_v1.md'),seed_manifest_sha256=sha(F/'seed_manifest.csv'),
  freeze_record_sha256=sha(F/'freeze_record.json'),frozen_code_hash_reference=dict(path=str(F/'code_hash_list.csv'),sha256=sha(F/'code_hash_list.csv')),
  D1_status=d1['status'],D1_inference_structure=d1['inference_structure'],D1_crn_status=d1['crn_status'],D1_paired_correlation=d1['paired_correlation'],
  D1_sampling_seed_mapping=d1['sampling_seed_mapping'],protocol_interpretation_notes=[NOTE],D5_effective_h_max=d2['effective_h_max'],
  U4_status=d1['U4']['status'],exact_sensitivity_sigma=d1['U4'],D2_status=d2['status'],D3_primary_complete=True,D3_sensitivity_complete=True,
  D4_complete=True,D5_complete=True,pilot_executed=False,S_T_selected=False,main_measurement_executed=False,omega_candidate_generated=False,
  frozen_machine_reference=dict(path=str(F/'reference_machine.json'),sha256=sha(F/'reference_machine.json')),
  timing_granularity='D5 native process wall times are prefix×3files×3trials batches; per-file/trial sampling elapsed time also retained. No fabricated per-unit cluster/BP/fallback wall time. Seed/trial equivalents are explicitly diagnostic extrapolations from first4 prefixes.',
  historical_abundance_scope='one fixed per-barcode realization per stage/condition across trials1..3, per D1 contract',
  interpretation_boundaries='Diagnostic facts and mechanically determined fields only; no pilot readiness judgment, optimizer, hypothesis test or bootstrap.',
  created_at_kst=now())
 dump('diagnostic_record.json',record)
 dh=sha(D/'diagnostic_record.json');(D/'diagnostic_record.sha256').write_text(dh,encoding='ascii')
 report=['# Ω Baseline Evaluation Protocol v1 — D1–D5 진단 보고서','',
  '## A. Frozen Gate','',f'- Protocol MD: `{record["protocol_md_sha256"]}`',f'- Seed manifest: `{record["seed_manifest_sha256"]}`',f'- Freeze record: `{record["freeze_record_sha256"]}`',
  f'- D0 PASS. 종료 시 frozen/code/source/historical artifact 참조 {len(checks)}건의 해시 일치. 기존 파일 변경 없음.',
  '- 원본 대신 D/instrumentation 계측 사본을 사용했고 parent hash·diff·사본 hash와 원본 결과 동일성 Gate를 기록했다. 첫 decoder 단위 및 D5 encoder 재실행 결정론 Gate PASS.','',
  '## B. D1 RNG contract','',f'- Contract: {d1["status"]}; CRN status: CRN_{d1["crn_status"]} (고정 4 prefix × A/T/C × 3 trials의 A/B 관찰 범위).',
  f'- Note02 기존 A/B paired capped read cost Pearson correlation: {d1["paired_correlation"]:.12g}; n=288, historical H cap=5000. 기술 통계이며 검정 없음.',
  '- Prefix 사이 공유 evolving RNG state/stream: NO. Trial 사이 공유 abundance realization: YES. Read/error RNG는 barcode×trial마다 재초기화.',
  '- Local abundance와 folder abundance는 같은 분포 모수를 사용해도 서로 다른 Python/C++ RNG realization이다. 각각의 단계 안에서는 arm 사이 abundance 및 고정 subset의 read-index/RNG-state가 일치했다.',
  '- INFERENCE_STRUCTURE: PREFIX_CLUSTER_ONLY. SAMPLING_SEED_MAPPING: WRAPPER_ONLY.',
  '- Manifest의 (r,t) uint32를 해당 외부 단위의 local/fallback --seed에 넣는다. Wrapper는 --trials 1로 실행하여 내부 trial=1을 유지하고 외부 r,t는 경로/metadata로 구분한다. --bias-seed는 별도이며 historical20260819의 고정-per-file scope를 유지한다. Manifest seed는 abundance를 정하지 않는다.',
  '- U4 RESOLVED: TruncNormal(mean=0.645, SD=0.10, lower=0.58, upper=0.90), multiplier=1; w=max(0,N(1,σ²)). 동결된 Python/C++ 기본값이 일치한다. Historical Note02의 실제 config는 primary1.05/.15/[.8,1.3] override이며 별도 조건이다. 프로젝트 문서·메모·코드·config 검색 증빙은 evidence/U4_search.json에 있다. PDF/DOCX는 발견되지 않았다.','']
 report+=table(d1['static_trace'],['component','RNG_source','seed_input','initialization_location','scope','prefix_shared','file_shared','graph_family_shared','trial_shared','arm_shared','H_max_consumption'])
 report+=['','## C. D2 nested extension','',f'- {d2["status"]}',f'- 108개 단위 × 15 checkpoints; {d2["field_comparisons"]}개 field 비교, 불일치 {d2["mismatches"]}개.',
  '- Read index/order, RNG checkpoint state, equation/CRC count, 전체 recovered symbol/value state, recovered count, first-success checkpoint 및 status를 exact 비교했다. Local 성공 경로는 동일한 historical local 결과를 재사용하며 추가 read가 없다.',
  '- Native fallback은 성공 이후에도 요청된 모든 checkpoint를 계산한다. 이 사실을 기록했으며 조기 종료 동작으로 수정하지 않았다.',
  '', '## D. D3 ceiling','', '다음 값은 현재 graph와 stage별 abundance에 대한 **current-realization ceiling**이다. 모든 양의 abundance strand를 오류 없이 제공하고 원본 CRC/matching/BP 함수를 사용했다.','']
 report+=table(d3,['sigma_condition','arm','blocks','BP_possible','current_realization_ceiling'])
 report+=['','- D1 contract상 abundance가 trial1..3에서 고정이므로 condition별 한 개의 고유 realization을 평가했다. 독립 realization 3개로 세지 않았다.',
  '- Target local 단계의 양의 strand와 prefix folder 단계 A/T/C/G의 양의 strand를 원래 stage별 realization대로 제공했다. Primary local weights는 저장된 Note02 profile과 전수 동일성을 확인했다.',
  '', '## E. D4 degree','']
 report+=table(d4,['arm','local_droplets','realized_P_d1','realized_P_d2','realized_mean_degree','nominal_mean_degree','selected_d1_rows','d1_unique_source_symbols','structural_redundancy','payload_eligible_symbols','selected_d1_payload_eligible_fraction','payload_eligible_coverage'])
 report+=['','- Degree1..288 nominal/realized histogram은 D4_degree_histogram.csv, prefix/file별 값은 D4_d1_by_block.csv에 보존했다. Note03 payload-eligible 및 structural redundancy 정의를 사용했다.','']
 report+=table(read(D/'D4_global_sanity.csv'),['arm','global_rows','global_P_d1','global_mean_degree'])
 report+=['','- A/B/C global graph 및 oligo hash 동일성: '+('PASS' if all(r['exact']=='True' for r in read(D/'D4_global_identity.csv')) else 'MISMATCH'),
  '', '## F. D5 runtime','',f'- Effective H_max={d2["effective_h_max"]}; worker4 × single-thread, concurrent processes4; CPU affinity 변경 없음.',
  '- Native 각 process의 wall time을 perf_counter로 측정했다. 시작 비용과 I/O를 포함한다. CPU time은 수집하지 않았다.','']
 report+=table(d5,['arm','encoder_process_seconds_per_32prefix_seed_equivalent','decoder_process_seconds_per_32prefix_trial_equivalent','encoder_worker4_wall_equivalent','decoder_worker4_wall_equivalent','effective_H_max'])
 report+=['','- 위 equivalent는 first4 prefix에서 구한 diagnostic 환산치다. 실제 full32 family batch 시간으로 주장하지 않는다. 실제 batch throughput과 raw process timing은 별도로 기록했다.',
  '- 복호 native process wall time은 prefix의 3 files×3 trials batch 범위다. 개별 sampling의 내부 elapsed time 및 file/trial별 read·checkpoint·status도 D5_decoder_unit_details.csv에 보존했다. Clustering/BP/fallback의 개별 단위 시간은 추정하여 채우지 않았다.',
  '- Native fallback의 전체 checkpoint 계산 비용을 포함한다. Frozen protocol의 조기 종료 동작이 구현되었다고 주장하지 않는다.',
  '',NOTE,'', '## G. Deviations','',
  '- Protocol 및 frozen 파일 변경 없음. D3는 명시된 D1 scope 예외를 적용해 trial별 새 abundance를 만들지 않았다.',
  '- D5 timing granularity: native 전체 pipeline의 process wall time은 prefix×3files×3trials batch로 계측했고 per-file/trial sampling timing만 별도로 존재한다. 이 범위를 raw CSV 및 환산치에 명시했다.',
  '- 기존 코드가 local와 folder에 서로 다른 abundance realization을 생성하고 fallback 성공 후에도 checkpoint 계산을 계속한다는 사실을 기록했다. 알고리즘을 변경하지 않았고 pilot 진행 가능 여부를 판단하지 않았다.',
  '', '## H. 다음 단계 상태','', '- pilot executed: NO','- S,T selected: NO','- main baseline executed: NO','- Ω candidate generated: NO','',f'diagnostic_record SHA-256: `{dh}`']
 (D/'DIAGNOSTIC_REPORT_KO.md').write_text('\n'.join(report)+'\n',encoding='utf-8')
 manifest=[]
 for p in sorted(D.rglob('*')):
  if not p.is_file() or p.name=='DIAGNOSTIC_HASHES.csv':continue
  rel=p.relative_to(D)
  manifest.append(dict(role=rel.parts[0] if len(rel.parts)>1 else 'diagnostic_record_or_report',path=str(p),sha256=sha(p),bytes=p.stat().st_size))
 write('DIAGNOSTIC_HASHES.csv',manifest)
 guard(sha(D/'diagnostic_record.json')==dh,'diagnostic_record hash changed')
 print('OMEGA DIAGNOSTICS D1-D5 COMPLETE')
 print('freeze_record SHA-256: '+record['freeze_record_sha256'])
 print('D1 RNG contract: '+d1['status'])
 print('CRN status: CRN_'+d1['crn_status'])
 print('paired correlation (Note 02 A/B): '+str(d1['paired_correlation']))
 print('inference structure: '+d1['inference_structure'])
 print('sampling seed mapping: '+d1['sampling_seed_mapping']['interface'])
 print('U4 sensitivity sigma: '+d1['U4']['status'])
 print('D2 nested extension: '+d2['status'])
 print('D3 primary ceiling: COMPLETE\nD3 sensitivity ceiling: COMPLETE\nD4 degree diagnostic: COMPLETE\nD5 cost diagnostic: COMPLETE')
 print('diagnostic_record SHA-256: '+dh)
 print('pilot executed: NO\nS,T selected: NO\nmain measurement executed: NO\nOmega candidate generated: NO')
if __name__=='__main__':main()
