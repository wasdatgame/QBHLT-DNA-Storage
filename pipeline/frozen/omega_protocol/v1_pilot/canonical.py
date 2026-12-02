from wrapper.pipeline import *
import shutil,threading,msvcrt
from concurrent.futures import ThreadPoolExecutor
G=load(ROOT/'note03_freeze/cond2/cond2_config.json')['groups']
SOURCES={Path(x['path']):x['sha256'] for x in rows(F/'source_hash_list.csv')}
def encode_one(arm,r,g,encoded,logroot):
    group=encoded/g;group.mkdir(parents=True,exist_ok=False)
    parent=N/f'encoder/{arm}/QBLT_encoding_96.exe'
    template=D/f'logs/cost_encoder_{arm}_{G[0]}.command.json'
    args=load(template)['args'].copy()
    i=G.index(g)+1
    local=poolseed('PILOT','LOCAL',r);glob=poolseed('PILOT','GLOBAL',r)
    master=(int(local)+1009*i)%2**32;gseed=(int(glob)+1009*i)%2**32
    for j,suf in enumerate('ATC',1):
        src=artifact('A')/g/f'source_{g}{suf}.txt'
        require(sha(src)==SOURCES[src],'STOP_CODE_HASH_MISMATCH source')
        shutil.copyfile(src,group/src.name)
        setflag(args,f'--input{j}',pos(group/src.name));setflag(args,f'--barcode{j}',g+suf)
    for k,v in [('--global-barcode',g+'G'),('--seed',master),('--gseed',gseed)]:setflag(args,k,v)
    expected={'-K':288,'-N':432,'--N-global':204,'--local-c':.025,'--local-delta':.1,'--global-c':.01,'--global-delta':.001,'--graphs-per-enc-seed':1000,'--max-enc-seed-attempts':5}
    require(args[0]==pos(parent) and all(float(flag(args,k))==v for k,v in expected.items()) and flag(args,'--global-low-mode')==flag(args,'--global-high-mode')=='random','STOP_CODE_HASH_MISMATCH encoder config')
    meta=dict(area='PILOT',arm=arm,r=r,t=None,prefix=g,manifest_local_base=local,manifest_global_base=glob,master_seed=master,gseed=gseed)
    rec=invoke(logroot/f'r{r:02d}'/g,'encoder',args,parent,meta,group)
    src=group/'encoded_oligos.txt';require(sum(1 for _ in src.open('rb'))==1500,'STOP_PILOT_INCOMPLETE oligo count')
    src.rename(group/f'encoded_oligos_{g}.txt')
    require(len(list(group.glob('H_*.txt')))==1,'STOP_PILOT_INCOMPLETE H')
    return rec
def run_batch(stage,arm):
    parent=(P/'batches').resolve();parent.mkdir(exist_ok=True)
    batch=(parent/(stage+'_'+arm)).resolve()
    require(batch.parent==parent and parent.parent==P.resolve(),'Unsafe batch path')
    done=batch/'complete.json'
    if done.is_file():
        saved=load(done)
        require(all(sha(batch/x['file'])==x['sha256'] for x in rows(batch/'output_hashes.csv')) and sha(batch/'output_hashes.csv')==saved['hash_manifest'],'STOP_PILOT_INCOMPLETE completed batch integrity')
        return
    if batch.exists():
        # Reached only on a tool interruption, after acquiring the process lock.
        incomplete=(P/'INCOMPLETE').resolve();incomplete.mkdir(exist_ok=True)
        target=(incomplete/(batch.name+'_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))).resolve()
        require(target.parent==incomplete and incomplete.parent==P.resolve(),'Unsafe recovery path')
        batch.rename(target)
    batch.mkdir()
    jobs=[(r,g) for r in (1,2,3) for g in G] if stage=='encode' else [(r,t) for r in (1,2,3) for t in (1,2,3)]
    dump(batch/'start.json',dict(stage=stage,arm=arm,time=utc(),jobs=jobs))
    def execute(j):
        r,key=j
        if stage=='encode':
            return [encode_one(arm,r,key,batch/f'artifact/r{r:02d}',batch/'logs')]
        return decode('pilot',arm,r,key,P/f'batches/encode_{arm}/artifact/r{r:02d}',batch/f'science/r{r:02d}_t{key:02d}',batch/f'logs/r{r:02d}_t{key:02d}')
    start=time.perf_counter_ns()
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures=[executor.submit(execute,j) for j in jobs]
        try:
            records=[]
            for j,fut in enumerate(futures,1):
                records.extend(fut.result())
                if (stage=='encode' and j%32==0) or stage=='decode':print(stage,arm,j,'/',len(jobs),'complete',flush=True)
        except BaseException:
            for f in futures:f.cancel()
            raise
    last=max(rec['end_ns'] for rec in records)
    if stage=='encode':
        for r in (1,2,3):
            root=batch/f'artifact/r{r:02d}'
            with (root/'encoded_oligos_all_32_groups.txt').open('xb') as f:
                for g in G:
                    with (root/g/f'encoded_oligos_{g}.txt').open('rb') as src:shutil.copyfileobj(src,f)
    # Seal outputs so resume can skip an already completed scientific batch.
    table(batch/'output_hashes.csv',[dict(file=str(f.relative_to(batch)),sha256=sha(f)) for f in batch.rglob('*') if f.is_file()])
    dump(done,dict(stage=stage,arm=arm,jobs=len(jobs),child_processes=len(records),start_ns=start,last_child_end_ns=last,wall_seconds=(last-start)/1e9,hash_manifest=sha(batch/'output_hashes.csv'),finished=utc()))
def main():
    require(not (P/'STOP.json').exists() and load(P/'P2.json')['wrapper']=='PASS','P2 prerequisite')
    for p in [P/'scheduler_spec.json',P/'wrapper_record.json',P/'PROTOCOL_INTERPRETATION_NOTES_PILOT.md']:
        require(sha(p)==p.with_suffix('.sha256').read_text(),'P2 seal mismatch')
    require(sha(P/'wrapper/pipeline.py')==load(P/'wrapper_record.json')['wrapper_source_sha256'],'STOP_CODE_HASH_MISMATCH wrapper')
    lock=(P/'canonical.lock').open('a+b');lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    try:
        for stage,arm in [('encode','A'),('encode','B'),('decode','A'),('decode','B')]:run_batch(stage,arm)
        print('Canonical batches complete',flush=True)
    finally:
        lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1);lock.close()
if __name__=='__main__':
    try:main()
    except Exception as e:
        dump(P/'STOP.json',dict(at=utc(),reason=str(e)));raise
