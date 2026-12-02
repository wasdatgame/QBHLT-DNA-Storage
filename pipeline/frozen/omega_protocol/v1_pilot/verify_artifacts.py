from wrapper.pipeline import *
def main():
    records=[]
    reference=load(F/'reference_machine.json')
    probe=subprocess.run(['powershell.exe','-NoProfile','-Command',
        '$cpu=Get-CimInstance Win32_Processor; $os=Get-CimInstance Win32_OperatingSystem; $sys=Get-CimInstance Win32_ComputerSystem; [pscustomobject]@{model=$cpu.Name.Trim(); cores=$cpu.NumberOfCores; threads=$cpu.NumberOfLogicalProcessors; ram=$sys.TotalPhysicalMemory; os=$os.Version} | ConvertTo-Json -Compress'],
        check=True,capture_output=True,text=True)
    actual=json.loads(probe.stdout)
    expected=dict(model=reference['cpu'][0]['model'],cores=reference['physical_cores'],threads=reference['logical_threads'],ram=reference['RAM']['OS_visible_bytes'],os=reference['OS']['Version'])
    require(actual==expected,'STOP_FREEZE_GATE_MISMATCH reference machine')
    dump(P/'reference_machine_check.json',dict(actual=actual,expected=expected,exact=True,reference_sha256=sha(F/'reference_machine.json')))
    for a in 'AB':
        for sub in ('samples','fallback'):
            rel=sub+'/oligo_abundance_profile.csv'
            native=N/f'decoder/{a}'/('file_samples' if sub=='samples' else sub)/'oligo_abundance_profile.csv'
            current=P/f'validation/w1a/{a}'/rel
            require(sha(native)==sha(current),'STOP_WRAPPER_REPRODUCTION_MISMATCH '+str(current))
    for rel in ['samples/file_bias_summary.csv','samples/oligo_abundance_profile.csv','fallback/oligo_abundance_profile.csv','fallback/folder_bias_summary.csv','local/success_rate_by_barcode_depth.csv','local/success_rate_by_depth.csv','fallback/fallback_decoding_results.csv','fallback/fallback_per_trial.csv']:
        require(sha(P/'validation/w1b/A'/rel)==sha(P/'validation/w1_replay/A'/rel),'STOP_WRAPPER_NONDETERMINISTIC '+rel)
    for k in ['encode_A','encode_B','decode_A','decode_B']:
        batch=P/'batches'/k;d=load(batch/'complete.json');x=rows(batch/'output_hashes.csv')
        require(sha(batch/'output_hashes.csv')==d['hash_manifest'] and all(sha(batch/r['file'])==r['sha256'] for r in x),'STOP_PILOT_INCOMPLETE '+k)
        records.append(dict(check=k,files=len(x),hash_manifest=d['hash_manifest'],exact=True))
    for p in HASHES:verify(p)
    fr=load(F/'freeze_record.json')
    require(all(sha(x['path'])==x['sha256'] for x in fr['files']+fr['supplemental_records']),'STOP_FREEZE_GATE_MISMATCH')
    require(sha(D/'diagnostic_record.json')=='1d28c4d256de33fe9fe531b1859e10849228d5bb0c06f31be0591fd6000b0e7a','STOP_DIAGNOSTIC_GATE_MISMATCH')
    table(P/'preservation_checks.csv',records)
    print('Saved canonical batch manifests and parent integrity PASS')
if __name__=='__main__':main()
