"""Observed storage and dispatcher reserve proposal, not a guaranteed scientific size bound."""
from scope import *
import math
from statistics import median

GB=1_000_000_000
CELL_COUNT=1664
CEIL_COUNT=128
PRODUCTION_WORKERS=4

def ceil_gb(n):return math.ceil(n/GB)*GB
def file_manifest_stats():
    root=OUT/'bench'
    result=[]
    for workers in (4,6,8):
        folder=root/str(workers)
        official=jd(folder/'RESULT.json')
        q=csvr(folder/'RESOURCES.csv')
        def hi(name,func=int):return max(func(s[name]) for s in q)
        def lo(name,func=int):return min(func(s[name]) for s in q)
        result.append(dict(workers=workers,status='PASS',logical_cell_scope='published G0 r02/t01 repeated in new folders',
          matched_files_total=sum(x['scientific_hashes_verified'] for x in official['results']),
          throughput_cell_minute=official['cells_per_minute'],wall_seconds=official['elapsed_seconds'],
          actual_logical_peak_with_8_retained=max(hi('tree_logical_bytes'),sum(x['payload_bytes'] for x in official['results'])),
          sampled_tmp_logical_peak=hi('tmp_logical_bytes'),
          max_single_finished_cell=max(x['payload_bytes'] for x in official['results']),
          min_host_available_ram=lo('available_mem_bytes'),max_host_cpu_pct=hi('host_cpu_pct',float),
          peak_native_descendant_ws_bytes=hi('descendant_ws_bytes'),
          peak_native_descendant_commit_bytes=hi('descendant_commit_bytes'),
          active_descendants_max=hi('active_descendants'),min_volume_free=lo('free_disk_bytes'),
          samples=len(q),resources=info(folder/'RESOURCES.csv'),receipt=info(folder/'RESULT.json')))
    return result
def main():
    m=jd(OUT/'RETENTION_MEASUREMENTS.json')
    bm=file_manifest_stats()
    native=m['completed_native_allocation']
    add20= sum(x['rounded_ntfs_alloc_bytes'] for x in native['H20'].values())
    overhead15=sum(x['rounded_ntfs_alloc_bytes']-x['logical_bytes'] for x in native['H15'].values())
    # Allocate for every logical H15 cell even though 18 current cells are eligible to reuse.
    # Separate the 128 family-level ceiling outputs from the 1,664 non-ceiling envelopes.
    base15=CELL_COUNT*(m['historical_h15_non_ceiling_max']+overhead15)+CEIL_COUNT*m['historical_ceiling_cell_max']
    addon20=CELL_COUNT*add20
    c={}
    for phase in ('H15','H20'):
        records=[a for a in m['compressions'] if a['phase']==phase]
        before=sum(a['input_bytes'] for a in records)
        after=sum(a['archive']['bytes'] for a in records)
        c[phase]=dict(source_bytes=before,archive_bytes=after,reduction_bytes=before-after,
            factor=after/before,projected_archive_bytes_if_all_1664_archived_even_if_ceiling_only_128=after*CELL_COUNT)
    # A sample-based estimate is never a cap. Reserve per running task from the measured
    # maximum, doubled to allow a partial plus current attempt, and stop on live pressure.
    obs_worker=max(x['max_single_finished_cell'] for x in bm)
    per_slot=math.ceil(max(obs_worker,add20)*2/100_000_000)*100_000_000
    inflight=PRODUCTION_WORKERS*per_slot
    archive_buffers=ceil_gb(max(c[x]['source_bytes']+c[x]['archive_bytes'] for x in ('H15','H20')))
    cushion=20*GB
    scientific_tables_additional=1*GB
    h15=ceil_gb(base15+c['H15']['projected_archive_bytes_if_all_1664_archived_even_if_ceiling_only_128']
        +inflight+archive_buffers+cushion+scientific_tables_additional)
    expanded=ceil_gb(base15+addon20+sum(v['projected_archive_bytes_if_all_1664_archived_even_if_ceiling_only_128'] for v in c.values())
        +inflight+archive_buffers+cushion+scientific_tables_additional)
    free=shutil.disk_usage(OUT).free
    status='MEASURED_PLAN_FITS_CURRENT_VOLUME' if free>=expanded else 'STOP_SECTION7_STORAGE_RECOMMENDED_HEADROOM'
    record('DISK_AND_WORKER_FINAL_REVIEW.json',dict(at_kst=kt(),status=status,hosting_volume=OUT.anchor,
      current_free_bytes=free,observed_sample_sizes={'archived_H15_non_ceiling_max':m['historical_h15_non_ceiling_max'],
        'archived_H15_non_ceiling_median':m['historical_h15_non_ceiling_median'],'historical_ceiling_cell_max':m['historical_ceiling_cell_max'],
        'observed_H15_ntfs_overhead_allowance':overhead15,'observed_H20_additional_per_cell':add20},
      storage_estimate=dict(H15_retained_orig_bytes=base15,H20_further_retained_orig_bytes=addon20,
        H15_plus_conditional_H20_orig_bytes=base15+addon20,compressed=c,
        H15_minimum_recommended_start_free_bytes=h15,
        H15_plus_H20_minimum_recommended_start_free_bytes=expanded,
        free_above_full_recommended_bytes=free-expanded,common_H15_original_data_not_duplicated_by_H20=True,
        original_plus_review_archives_counted_separately=True,placed_original_pools_already_reflected_in_current_free=True),
      resources=bm,recommended_worker_cap=4,force_production_worker_change=False,
      reason='Frozen controller preparation binds four workers max. 6 and 8 were diagnostic only, repeated one workload. Archived results unaffected.',
      operational_proposal=dict(per_worker_reservation_bytes=per_slot,active_four_worker_reserve_bytes=inflight,
        archive_assembly_buffer_bytes=archive_buffers,additional_final_tables_envelope_bytes=scientific_tables_additional,
        active_work_dynamic_stop_floor_bytes=cushion+inflight+archive_buffers,
        persistent_emergency_free_space_target_bytes=cushion,
        stop=['Before H15 or a conditionally triggered H20, recompute conservative remaining footprint and fail closed if available space is below it.',
              'Sample authoritative C: free bytes during workers, stop admissions when free falls below emergency target plus active reservations and archive buffer.',
              'Stop and contain the active native process tree on reserve overrun, 20 GB emergency target crossing, unverified telemetry, output/receipt mismatch or overrun trend that can eat the buffer.',
              'Retain partial and committed outputs. Journal a receipt and release only the reservation. Do not credit theoretical compression or remove raw files without approval.',
              'Resume only after re-measurement, no live worker, valid hashes and enough capacity for the remaining phase. Reassess H20 with additional output only.'],
        measurement_notes=['One-second samples are directional. Per-cell peak remains an estimate for untested G2 and volume load.',
                           'No production-level hard maximum was proven. This plan is not an absolute guarantee that STOP can preserve its full margin.',
                           'If H20 emits no original Stage2 read deck in the frozen tool, keep window fingerprint, observed public fixture, checkpoints, trace, args, seed, pool and binary hashes.',
                           'Raw H15 files stay local; lossless review archives are optional additional bytes in the estimate, not permission to delete or move originals.'],
        monitoring_policy_activated_for_production=False)))
if __name__=='__main__':
    main()
