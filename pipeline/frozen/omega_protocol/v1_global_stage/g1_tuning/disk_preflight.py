from preflight import P,E,put,sha
import json,math,shutil
def main():
    d=json.loads((P/'DISK_SIZE_MEASUREMENTS.json').read_text(encoding='utf-8-sig'))
    folders=d['folders'];enc=sum(x['total_bytes'] for x in folders[:2])*2048/2046
    # RSD B has the verified historical cleanup policy applied. RB1 retained its
    # reads, so the measured difference provides a full-pass temporary estimate.
    baseline=folders[2];rb1=folders[3]
    science=2*baseline['total_bytes']*2048/2046
    maxjob=max(rb1['units'].values())
    scratch=104*maxjob # entire two-arm logical batch, exceeding four live workers
    categories={'encoding':math.ceil(enc),'decode_scientific_outputs':math.ceil(science),
      'D_eff_masks':2*2048*3*13*32768,
      'native_ON_OFF_36_keys_per_arm':2*folders[5]['total_bytes'],
      'first_batch_deterministic_replay':2*folders[4]['total_bytes'],
      'logs_manifests_and_new_diagnostic_tables':8*1024**3,
      'peak_logical_batch_temporary_files':scratch,
      'preserved_audit_family_trials':6*maxjob}
    policy={'scope':str(P),'frozen_before_scientific_execution':True,
      'permanent':['All original/read-only folders','All local/global H, droplet, oligo','All scientific CSV/tau/checkpoint/ceiling','All D_eff masks','All logs, manifests, invocation/config/hash/attempt/STOP records','All CRN/ON-OFF evidence: r1 first four prefixes t1..3, both arms, plus complete supporting r1/t1..3 family contexts','All first-batch deterministic replay files','All read-order evidence','All final diagnostic inputs and outputs'],
      'only_eligible_paths':'Outside evidence scope, measurement/H15000/<role>/rXX_tYY/{samples,clustered}/<barcode>/sampling_5000/*.txt, after consumed by pipeline and not retained as any diagnostic record input',
      'cleanup_barrier':['Required unit scientific outputs written','All file hashes recorded in batch manifest','Both-arm batch completeness PASS','Persistent output hash verification PASS'],
      'journal':'G1_CLEANUP_LOG.csv; path/category/count/bytes/hash/time/batch manifest binding before deletion',
      'source_policy_paths':[str(E.parent/'v1_baseline/runner/main_measure.py'),str(E.parent/'v1_baseline/runner/resume.py')],
      'source_policy_hashes':{n:sha(E.parent/'v1_baseline/runner'/n) for n in ['main_measure.py','resume.py']},
      'change_from_B1':'Delay deletion until whole batch verified; retain all new evidence contexts. RB1 historical run did not clean its read files.',
      'interruption':'Hash/inventory partial batch to ATTEMPT_LOG; quarantine only within this directory; re-evaluate disk before identical-seed whole-batch restart',
      'outside_deletion_allowed':False}
    put('G1_RETENTION_POLICY.json',policy)
    peak=sum(categories.values());free=shutil.disk_usage(P).free
    rec={'status':'PASS' if free>=1.5*peak else 'STOP_G1_DISK_INSUFFICIENT','measurement_sha256':sha(P/'DISK_SIZE_MEASUREMENTS.json'),
      'retention_policy_sha256':sha(P/'G1_RETENTION_POLICY.json'),'estimate_components_bytes':categories,
      'estimation_basis':'Metadata census of existing RSD B and RB1 B. Scale 2046 to 2048 pairs. Persistent measurement allowance twice cleaned RSD B including abundance/CSV/logs. Reserve entire 104-job batch at largest measured uncleaned RB1 family-trial size, not only four live workers. Masks reserved at 32 KiB per local graph/trial. Diagnostic/log allowance 8 GiB.',
      'expected_peak_bytes':peak,'required_free_bytes_1_5x':math.ceil(1.5*peak),'free_bytes':free,'concurrent_workers':4,'internal_workers':1,
      'batch_max_bytes':scratch,'batch_free_threshold_2x_bytes':2*scratch,'H_final':15000,'scientific_processes_started':0}
    put('G1_DISK_PREFLIGHT.json',rec)
    print(json.dumps({k:rec[k] for k in ['status','expected_peak_bytes','required_free_bytes_1_5x','free_bytes']}))
    if rec['status']!='PASS':raise RuntimeError(rec['status'])
if __name__=='__main__':main()
