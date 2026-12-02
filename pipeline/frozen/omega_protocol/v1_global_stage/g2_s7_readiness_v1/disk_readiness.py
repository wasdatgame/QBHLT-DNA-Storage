import csv, ctypes, json, math, os, shutil
from ctypes import wintypes
from datetime import datetime, timedelta, timezone
from pathlib import Path

OUT=Path(__file__).resolve().parent
PRIOR=OUT.parent/'g2_tuning_section7_prep_v1'/'TUNING_DISK_PLAN.json'
from readiness_controller import sha, record

def extent(path):
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    f=k.GetCompressedFileSizeW
    f.argtypes=(wintypes.LPCWSTR,ctypes.POINTER(wintypes.DWORD))
    f.restype=wintypes.DWORD
    high=wintypes.DWORD()
    ctypes.set_last_error(0)
    low=f(str(path),ctypes.byref(high))
    if low==0xffffffff and ctypes.get_last_error():
        raise ctypes.WinError(ctypes.get_last_error())
    return (high.value<<32)|low

def cluster_bytes():
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    f=k.GetDiskFreeSpaceW
    f.argtypes=(wintypes.LPCWSTR,*[ctypes.POINTER(wintypes.DWORD)]*4)
    f.restype=wintypes.BOOL
    sectors, bytes_, free, total=(wintypes.DWORD() for _ in range(4))
    if not f(OUT.anchor,ctypes.byref(sectors),ctypes.byref(bytes_),ctypes.byref(free),ctypes.byref(total)):
        raise ctypes.WinError(ctypes.get_last_error())
    return sectors.value*bytes_.value

def inventory(root, size):
    total=0
    estimate=0
    n=0
    for current, ds, fs in os.walk(root):
        for name in fs:
            path=Path(current)/name
            total+=path.stat().st_size
            e=extent(path)
            estimate+=math.ceil(e/size)*size
            n+=1
    return dict(files=n,logical_bytes=total,rounded_disk_bytes_estimate=estimate)

def main():
    original=json.loads(PRIOR.read_bytes())
    h15=original['retained_no_cleanup_h15_estimate_bytes']
    h20=original['estimated_h20_second_full_pass_additional_bytes']
    combined=original['estimated_combined_h15_h20_bytes']
    budget=original['estimated_combined_h15_h20_plus_25pct_illustrative_reserve_bytes']
    assert h15+h20==combined==605250506561
    assert budget==756563133202 and OUT.drive.upper()=='C:'
    size=cluster_bytes()
    root=OUT/'trial1_replay'
    bycell={p.name:inventory(p,size) for p in sorted(root.iterdir()) if p.is_dir() and (p/'COMPLETE.json').is_file()}
    terminal={name:inventory(OUT/name,size) for name in ('trial1_replay','partial_fixture','control_fixture') if (OUT/name).exists()}
    volume_shots=OUT/'WINDOWS_VOLUME_OBSERVATIONS.csv'
    with volume_shots.open(newline='',encoding='utf8') as stream:
        obs=list(csv.DictReader(stream))
    free=shutil.disk_usage(OUT).free
    record(OUT/'DISK_RETENTION_SAFETY.json',dict(
        status='NOT_VERIFIED_PRODUCTION_PEAK', measured_kst=datetime.now(timezone(timedelta(hours=9))).isoformat(timespec='seconds'),
        measured_volume=OUT.anchor, measurement_location=str(OUT), current_free_bytes=free, ntfs_cluster_size_bytes=size,
        previous_disk_plan=dict(path=str(PRIOR),sha256=sha(PRIOR)),
        historical_free_bytes=original['free_bytes'],
        prior_logical_estimates=dict(H15_retained=h15,H20_full_second_pass_increment=h20,combined=combined,
            example_combined_with_25pct=budget,headroom_to_H15=free-h15,headroom_to_unpadded_combined=free-combined,
            missing_for_25pct_example=max(0,budget-free)),
        windows_terminal_readiness_inventory=terminal,windows_completed_trial_replay_cells=bycell,
        max_completed_fixture_disk_bytes_estimate=max((v['rounded_disk_bytes_estimate'] for v in bycell.values()), default=None),
        fixture_volume_sample=dict(sha256=sha(volume_shots),samples=len(obs),
            min_free_bytes=min(int(r['volume_free_bytes']) for r in obs),
            first=obs[0],last=obs[-1],
            limitation='Only sampled whole-volume free bytes for part of the two-pair Windows fixture. Includes unrelated Windows writes; not an attributable or continuous peak.'),
        production_full_h20_allocated_peak='NOT_VERIFIED', continuous_job_transient_and_failure_peak='NOT_VERIFIED',
        H20_common_H15_checkpoints_byte_equivalence='REQUIRED_BEFORE_H20_COMMIT; NOT_RUN',
        estimate_limits='Rounded GetCompressedFileSizeW estimates exclude directory/NTFS metadata and transient writes; no artificial H20 4/3 bound. Aggregate predictions reuse six archived cells only. No deletion credit or unproven deduplication.',
        retention_policy=dict(
            keep=['original H and oligo, source bindings, successful and failed attempts, checkpoints',
                  'Stage1 reads, Stage1 CRC consensus, Stage2 trace including adopted rows, ceilings, TAU, paired audit, and seeds',
                  'H15 evidence and complete H20 receipts until certified common-prefix equality, Bootstrap 10000 rows, analysis and review evidence'],
            operational_plan=['Reserve per active worker by phase before dispatch and monitor actual allocation and free bytes. Stop new admissions on insufficiency, keep all receipts.',
                              'File sizes observed for trial-1 replay and prior runs are planning inputs. Windows production peak, failed attempt allowance and nested spool overlap remain open.',
                              'Reserve or record additional capacity for review archives before creation. Do not build a duplicate uncompressed staging copy on the same volume.',
                              'Alternative only with team approval: separate volume or hash-verified streaming ZIP parts, ordered chunk list and byte-exact reassembly SHA-256.'],
            no_cleanup_performed=True, no_raw_omission_authorized=True),
        production_started=False))
if __name__=='__main__':
    main()

