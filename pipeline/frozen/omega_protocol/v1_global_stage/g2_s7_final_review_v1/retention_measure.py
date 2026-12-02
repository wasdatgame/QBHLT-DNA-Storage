"""Historical H15 receipts, observed H20 increment and lossless project-local archives."""
from scope import *
from collections import defaultdict
from statistics import median
import tarfile,math,ctypes
from ctypes import wintypes as W

CATEGORIES=('stage1_raw_reads','stage1_consensus_cluster','stage2_instrumentation','final_tables','ceiling_support',
            'sampler_and_abundance','logs_receipts','temporary')
def bucket(path):
    parts=Path(path).parts
    name=parts[-1]
    if 'tmp' in parts:return 'temporary'
    if parts[0]=='samples' and name.startswith('sample_') and name.endswith('.txt'):return 'stage1_raw_reads'
    if parts[0]=='clustered':return 'stage1_consensus_cluster'
    if len(parts)==1 and name=='r02_t01.csv':return 'stage2_instrumentation'
    if len(parts)==1 and name.startswith('r') and name.endswith('_t01.csv'):return 'stage2_instrumentation'
    if parts[0]=='ceiling' and name!='ceiling.csv':return 'ceiling_support'
    if name in ('fallback_per_trial.csv','fallback_decoding_results.csv','decode_results_all.csv','ceiling.csv'):
        return 'final_tables'
    if parts[0] in ('samples','fallback'):return 'sampler_and_abundance'
    return 'logs_receipts'

def ntfs():
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    fun=k.GetDiskFreeSpaceW
    fun.argtypes=(W.LPCWSTR,*[ctypes.POINTER(W.DWORD)]*4)
    fun.restype=W.BOOL
    a,b,c,d=(W.DWORD() for _ in range(4))
    stop(fun(OUT.anchor,ctypes.byref(a),ctypes.byref(b),ctypes.byref(c),ctypes.byref(d))!=0,'STOP_NTFS_CLUSTER_PROBE')
    return a.value*b.value

def allocate(path,cluster):
    if not Path(path).stat().st_size:return 0
    f=ctypes.WinDLL('kernel32',use_last_error=True).GetCompressedFileSizeW
    f.argtypes=(W.LPCWSTR,ctypes.POINTER(W.DWORD))
    f.restype=W.DWORD
    high=W.DWORD()
    ctypes.set_last_error(0)
    a=f(str(path),ctypes.byref(high))
    if a==0xffffffff and ctypes.get_last_error():raise ctypes.WinError(ctypes.get_last_error())
    return math.ceil(((high.value<<32)|a)/cluster)*cluster

def archive_one(phase,items,root,archives):
    bundles=[]
    for category,files in sorted(items.items()):
        target=archives/(phase+'_'+category+'.tar.xz')
        verified={}
        with tarfile.open(target,'x:xz',preset=3) as out:
            for item in files:
                p=Path(item['path'])
                rel=p.relative_to(root).as_posix()
                verified[rel]=item
                metadata=tarfile.TarInfo(rel);metadata.size=item['bytes'];metadata.mode=0o444
                with p.open('rb') as content:out.addfile(metadata,content)
        restored=[]
        with tarfile.open(target,'r|xz') as inp:
            for f in inp:
                assert f.isfile()
                expected=verified[f.name]
                with inp.extractfile(f) as stream:
                    h=hashlib.file_digest(stream,'sha256').hexdigest()
                stop(f.size==expected['bytes'] and h==expected['sha256'],'STOP_RESTORE_SHA256 '+f.name)
                restored.append(dict(path=f.name,size=f.size,original_sha256=expected['sha256'],restored_sha256=h))
        stop(set(verified)=={x['path'] for x in restored} and len(verified)==len(restored),'STOP_ARCHIVE_FILE_COVERAGE')
        raw=sum(x['bytes'] for x in files)
        b=info(target)
        bundles.append(dict(phase=phase,category=category,archive=b,input_bytes=raw,restored_items=restored,
                           reduction_bytes=raw-b['bytes'],compression_ratio=(b['bytes']/raw if raw else None)))
    return bundles

def scan_fixture(phase,cluster):
    root=OUT/'native'/phase
    groups=defaultdict(list)
    for path in sorted(root.rglob('*')):
        if path.is_file():
            entry=info(path)
            entry['rounded_ntfs_alloc_bytes']=allocate(path,cluster)
            groups[bucket(path.relative_to(root))].append(entry)
    return root,groups

def historical():
    file=R/'CONTROLLER_REPLAY_AUDIT.json'
    w=jd(info(file,'40dd3ab6350d6a1c483fa34377dab30e05a45f7e307e5f4aeea79e35b3e750a3')['path'])
    result=[]
    for item in w['checks']:
        inv=R/'trial1_replay'/item['key']/'COMPLETE.json'
        proof=info(inv,item['receipt_sha256'])
        data=jd(inv)
        phase_root=inv.parent/data['attempt']/'payload'
        labels=defaultdict(int);ceil=0
        for path,x in data['payload'].items():
            # Only sizes are read from prior pinned receipt metadata. No old HELDOUT or full G2 results.
            labels[bucket(path)]+=x['bytes']
            if Path(path).parts[0]=='ceiling':ceil+=x['bytes']
        result.append(dict(cell=item['key'],receipt=proof,source=str(phase_root),by_category=labels,total=sum(labels.values()),
                           ceiling_subtotal=ceil,non_ceiling=sum(labels.values())-ceil))
    stop(len(result)==18,'STOP_HISTORICAL_CAPACITY_CELLS')
    return result

def main():
    cluster=ntfs()
    past=historical()
    bundles=[]
    allocated={}
    archives=test_root(OUT/'measured_xz')
    for phase in ('H15','H20'):
        root,items=scan_fixture(phase,cluster)
        allocated[phase]={k:dict(files=len(v),logical_bytes=sum(x['bytes'] for x in v),
                                 rounded_ntfs_alloc_bytes=sum(x['rounded_ntfs_alloc_bytes'] for x in v))
                          for k,v in sorted(items.items())}
        bundles.extend(archive_one(phase,items,root,archives))
    with (OUT/'CELL_STORAGE_MEASUREMENTS.csv').open('x',encoding='utf8',newline='') as f:
        wr=csv.writer(f,lineterminator='\n')
        wr.writerow(['cell','origin','retained_logical_bytes',*CATEGORIES,'ceiling_subtotal_bytes'])
        for cell in past:
            wr.writerow([cell['cell'],'archived H15 receipt',cell['total'],*[cell['by_category'].get(k,0) for k in CATEGORIES],cell['ceiling_subtotal']])
        for phase,d in allocated.items():
            wr.writerow(['G0/r02_t01',phase+' Windows isolated measurement',sum(v['logical_bytes'] for v in d.values()),
                *[d[k]['logical_bytes'] if k in d else 0 for k in CATEGORIES],d.get('ceiling_support',{}).get('logical_bytes',0)])
    with (OUT/'COMPRESSION_MEASUREMENTS.csv').open('x',encoding='utf8',newline='') as f:
        wr=csv.writer(f,lineterminator='\n');wr.writerow(['phase','category','original_bytes','tar_xz_bytes',
               'bytes_saved','files_restored_hash_matched','archive_sha256'])
        for bundle in bundles:
            b=bundle['archive']
            wr.writerow([bundle['phase'],bundle['category'],bundle['input_bytes'],b['bytes'],bundle['reduction_bytes'],
                         len(bundle['restored_items']),b['sha256']])
    record('RETENTION_MEASUREMENTS.json',dict(status='PASS',at_kst=kt(),ntfs_cluster=cluster,prior_h15_cells=past,
           completed_native_allocation=allocated,compressions=bundles,total_restore_sha256_matches=sum(len(x['restored_items']) for x in bundles),
           historical_h15_non_ceiling_median=int(median(x['non_ceiling'] for x in past)),
           historical_h15_non_ceiling_max=max(x['non_ceiling'] for x in past),
           historical_ceiling_cell_max=max(x['ceiling_subtotal'] for x in past),
           native_stage2_raw_read_recorded_in_frozen_pipeline=False,
           written_originals_preserved=True,working_tree_peak_note='Worker monitor reports sampled logical high-water and actual host free bytes; NTFS allocation listed here is final per-file rounded estimate, excluding directory metadata.',
           benchmark_scope='Preexisting Windows H15 18 historical receipts plus one public G0 r02/t01 H15 and H20'))
if __name__=='__main__':
    main()
