"""Lossless reviewer ZIP parts from the exact bound encoding assets."""
from prelaunch_common import *
import io,zipfile,sys
from concurrent.futures import ThreadPoolExecutor

OUT_PACK=OUT/'review_upload'

def member(z,name,binding):
    path=Path(binding['path'])
    check(path.is_file(),'missing source '+str(path))
    z.write(path,name)
    return name,binding['bytes'],binding['sha256'],str(path)

def save_part(r,pack,receipts,failed):
    target=OUT_PACK/f'ENC_{r:02d}.zip'
    entries=[]
    with zipfile.ZipFile(target,'x',zipfile.ZIP_DEFLATED,compresslevel=3) as z:
        for arm in ('G0','G2a'):
            for prefix in pack[f'{arm}/{r}']['encoding_files']:
                p=prefix['prefix']
                b=f'encoding/r{r:02d}/{p}'
                for f in prefix['files'][:2]:
                    entries.append(member(z,b+'/'+arm+'/'+Path(f['path']).name,f))
                if arm=='G0':
                    for f in prefix['files'][2:]:
                        entries.append(member(z,b+'/source/'+Path(f['path']).name,f))
                else:
                    entries.append(member(z,b+'/verification/COMPLETE.json',receipts[r,p]))
        for f in failed.get(r,[]):
            root=f"encoding/r{r:02d}/{f['prefix']}/failed"
            for ev in f['temporary_native_outputs']:
                entries.append(member(z,root+'/G2a/'+Path(ev['path']).name,ev))
            for ev in f['independent_review_raw_g0_incomplete'].values():
                entries.append(member(z,root+'/G0/'+Path(ev['path']).name,ev))
        out=io.StringIO(newline='')
        csv_out=csv.writer(out,lineterminator='\n')
        csv_out.writerow(['member','bytes','sha256','bound_disk_path'])
        csv_out.writerows(entries)
        z.writestr('FILE_MANIFEST.csv',out.getvalue().encode())
    review=info(target)
    check(review['bytes']<25_000_000,'STOP_UPLOAD_PART_SIZE '+str(target))
    with zipfile.ZipFile(target) as z:
        check(len(z.namelist())==len(entries)+1 and len(z.namelist())==len(set(z.namelist())),'STOP_ZIP_MEMBER_COVERAGE')
        for n,size,dig,_ in entries:
            check(z.getinfo(n).file_size==size,'STOP_ZIP_MEMBER_SIZE '+n)
            with z.open(n) as fp:
                check(hashlib.file_digest(fp,'sha256').hexdigest()==dig,'STOP_ZIP_MEMBER_HASH '+n)
    return dict(family=r,members=len(entries),zip=review)

def main():
    OUT_PACK.mkdir(exist_ok=True)
    bind=read(OUT/'COMMAND_AND_INPUT_FREEZE.json')
    poolfile=info(OUT/'POOL_BINDINGS_128.json',bind['pools']['sha256'])
    pools=read(poolfile['path'])['pool_records']
    enc=read(OUT/'G2A_ENCODING_INDEX.json')
    failure=read(OUT/'REVALIDATED_KNOWN_FAILURES.json')
    idx={}
    for r in enc['receipts']:
        p=Path(r['path'])
        f,prefix=p.parent.name.split('_')
        idx[int(f[1:]),prefix]=r
    check(len(idx)==2046 and len(failure['records'])==2,'STOP_PACKAGE_COVERAGE')
    fx={x['r']:[x] for x in failure['records']}
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs=[pool.submit(save_part,r,pools,idx,fx) for r in range(1,65)]
        archive=[]
        for job in jobs:
            archive.append(job.result())
            if len(archive)%8==0:print('verified reviewer encoding parts',len(archive),'/ 64',flush=True)
    put(OUT/'ENCODING_REVIEW_PARTS_MANIFEST.json',dict(status='PASS',archives=archive,
        members_verified=sum(x['members'] for x in archive),bytes=sum(x['zip']['bytes'] for x in archive),
        extraction='Extract all ZIPs into a common empty folder. Every encoding member path is family-scoped; FILE_MANIFEST.csv is scoped to each individual ZIP.',
        source_shared_once_per_G0_G2a_pair=True, raw_originals_altered=False, old_heldout_accessed=False))
if __name__=='__main__':
    main()
