"""Metadata-only preservation of failed batch01. No experiment or code repair."""
from pathlib import Path
import hashlib,json,csv,datetime,os
P=Path(__file__).resolve().parent
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def write(p,x):
    with p.open('x',encoding='utf8',newline='\n') as f:json.dump(x,f,ensure_ascii=False,indent=2);f.write('\n')
def main():
    now=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat()
    stop=P/'STOP_1794237564566321600.json';evidence=json.loads(stop.read_text('utf8'))
    assert 'PermissionError' in evidence['traceback'] and 'f.read(1)' in evidence['traceback']
    source=(P/'encoding').resolve();destination=(P/'INCOMPLETE/attempt01/encoding').resolve()
    assert source.is_relative_to(P.resolve()) and destination.is_relative_to(P.resolve())
    assert source!=P.resolve() and source.is_dir() and not destination.exists()
    inventory=[]
    for p in source.rglob('*'):
        if p.is_file():inventory.append({'original_path':str(p),'archive_path':str(destination/p.relative_to(source)),'bytes':p.stat().st_size,'sha256':sha(p),'mtime_ns':p.stat().st_mtime_ns})
    archive=destination.parent;archive.mkdir(parents=True,exist_ok=False)
    manifest=archive/'PARTIAL_BATCH_INVENTORY.csv'
    with manifest.open('x',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=['original_path','archive_path','bytes','sha256','mtime_ns'],lineterminator='\n');w.writeheader();w.writerows(inventory)
    # The complete immutable inventory is hash-linked from the append-only log.
    with (P/'ATTEMPT_LOG.csv').open('a',encoding='utf8',newline='') as f:
        csv.writer(f).writerow(['T3_BATCH01_STOP;inventory=INCOMPLETE/attempt01/PARTIAL_BATCH_INVENTORY.csv;files='+str(len(inventory))+';bytes='+str(sum(x['bytes'] for x in inventory)),1,'STOP_G1_RUNNER_LOCK_ERROR',sha(manifest)]);f.flush();os.fsync(f.fileno())
    source.rename(destination)
    assert all(sha(x['archive_path'])==x['sha256'] for x in inventory)
    approved={P.parent/'Global_Stage_PreRules_v1_FROZEN.md':'4f9a9d786ac6fa5cd1533c34ab4c139b587bf57899407570781a41b2d8c67ec2',P.parent/'PHASE_B_COMPLETION_RECORD.json':'414ba5abcbf715bd0004ea13f434a5ef1ed22d09895deef4649f04d884046aa9',P.parent/'g1_freeze/CANDIDATE_G1_PMF_BINARY64.csv':'092bd3941384ee7b90790527726cf082b0b74873c73395ac613cfd0c0c1e4805',P.parent/'HELDOUT_ACCESS_LOG.json':'ded3e27336a9c3ecb48556f6f469004d5bdf6f4bf3938ab8d7539ca67fe38b4c'}
    assert all(sha(p)==h for p,h in approved.items())
    record={'status':'STOP_G1_RUNNER_LOCK_ERROR','code_origin':'Operational stop label for wrapper exception, not a scientific Gate or feasibility outcome','at':now,'original_stop_record':str(stop),'original_stop_sha256':sha(stop),'root_cause':'Windows byte-range lock denies f.read(1) on a slot held by another worker. Slot initialization/read precedes the handled lock-acquisition try/except.','completed_prefix_encodings':2,'completed_keys':[{'role':'RSD_G1_B','r':1,'prefix':g} for g in ['AGA','AGC']],'decoding_started':False,'single_final_analysis_started':False,'scientific_metrics_computed':False,'feasibility_failure_recorded_for_exception':False,'analysis_code_modified_after_start':False,'original_sources_modified':False,'old_gate_reruns':False,'heldout_access':'Existing access-log hash only, unchanged','partial_inventory_path':str(manifest),'partial_inventory_sha256':sha(manifest),'preserved_files':len(inventory),'preserved_bytes':sum(x['bytes'] for x in inventory),'archive_integrity':'PASS','approved_artifacts_unchanged':{str(p):h for p,h in approved.items()},'required_next_repair':'Repair only worker-slot initialization/acquisition (initialize once before concurrent workers; acquire byte lock before any access to a possibly locked byte); immediately cancel new dispatch upon worker error. Preserve analysis freeze and all seed/science rules. Run isolated lock concurrency regression, then resume full interrupted batch with identical seeds after explicit stop review.','automatic_restart':False}
    report=P/'G1_STOP_RECOVERY_RECORD.json';write(report,record)
    old=P/'G1_TUNING_STATUS.json';snapshot=archive/'G1_TUNING_STATUS_at_exception.json';snapshot.write_bytes(old.read_bytes())
    tmp=P/'G1_TUNING_STATUS.stop.tmp'
    tmp.write_text(json.dumps({'status':record['status'],'at':now,'T0':'PASS','T1':'PASS','T2_decoder':'PASS','T2_analysis':'FROZEN','T2_disk':'PASS','scientific_encoding_started':True,'completed_prefix_encodings':2,'completed_batches':0,'decoding_started':False,'analysis_started':False,'heldout_started':False,'stop_recovery_record_sha256':sha(report),'previous_status_archive_sha256':sha(snapshot)},ensure_ascii=False,indent=2)+'\n',encoding='utf8');os.replace(tmp,old)
    (P/'G1_TUNING_STATUS.sha256').write_text(sha(old)+'\n',encoding='ascii')
    print(json.dumps({'status':record['status'],'preserved_files':len(inventory),'completed_encodings':2,'decoding_started':False,'analysis_started':False,'stop_record_sha256':sha(report),'status_sha256':sha(old)},ensure_ascii=True))
if __name__=='__main__':main()
