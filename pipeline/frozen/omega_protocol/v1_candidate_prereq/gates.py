from invocation import *
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
def refdir(a,r,g):return B/f'units/encode/{a}/r{r:02}/{g}'
def paths(w,g,historical=False):
    h,=w.glob('H_*.txt')
    return [h,w/'droplets.txt',w/(f'encoded_oligos_{g}.txt' if historical else 'encoded_oligos.txt')]
def canonical(files,g):
    h,dr,ol=(p.read_bytes() for p in files); cut=h.index(b'\n1297 ')+1
    require(h.endswith(b'\n') and b'\r' not in h,'H line convention')
    gl=[h[cut:]];lc=[h[:cut]]
    for data in (dr,ol):
        lines=data.splitlines(keepends=True)
        require(len(lines)==1500 and b'\r' not in data and data.endswith(b'\n'),'droplet rows')
        lc.append(b''.join(lines[:1296]));gl.append(b''.join(lines[1296:]))
    require(all(x.startswith((g+'G').encode()) for x in gl[2].splitlines()),'global order')
    return [digest(x) for x in lc],[digest(x) for x in gl]
def recorded(w,files):
    rec=obj(w/'COMPLETE.json');m={p['path']:p['sha256'] for p in rec['persistent']}
    return [m[p.name] for p in files]
def single(kind,r,g,pmf):
    w=Q/'runs'/kind/f'r{r:02}'/g;cfg=profile(kind,'B',r,g,1,pmf)
    require(encode(cfg,w)==0,'encoder failure '+str(w));return w
def per_pair(job):
    r,g=job;a=refdir('B',r,g);old=paths(a,g,True);history=recorded(a,old)
    require(history==[sha(p) for p in old],'B-1 reference changed')
    n=single('NATIVE_RSD_GATE',r,g,'NATIVE_RSD');native=paths(n,g)
    c=single('CUSTOM_RSD_GATE',r,g,Q/'native_rsd.pmf');custom=paths(c,g)
    require(history==[sha(p) for p in native]==[sha(p) for p in custom] and native[0].name==custom[0].name==old[0].name,'STOP_CUSTOM_PMF_ENCODER_MISMATCH')
    lc,gl=canonical(native,g)
    return dict(r=r,prefix=g,historical_hash_available=True,H=history[0],droplet=history[1],oligo=history[2],native_local_H=lc[0],native_local_droplet=lc[1],native_local_oligo=lc[2],native_global_H=gl[0],native_global_droplet=gl[1],native_global_oligo=gl[2],global_reference_source='NATIVE_REPLAY',status='PASS')
def inst(job):
    r,g=job;off=Q/'runs/CUSTOM_RSD_GATE'/f'r{r:02}'/g
    on=single('RSD_B_REFERENCE_DIAG',r,g,Q/'native_rsd.pmf')
    a=paths(off,g);b=paths(on,g);v=[sha(p) for p in a];require(v==[sha(p) for p in b] and a[0].name==b[0].name,'STOP_INSTRUMENTATION_ALTERS_OUTPUT')
    return dict(r=r,prefix=g,H=v[0],droplet=v[1],oligo=v[2],diag_sha256=sha(on/'diagnostic.csv'),status='BYTE_IDENTICAL')
def all_pairs(func,name):
    keys=sorted(available);assert len(keys)==2046
    with ThreadPoolExecutor(4) as pool:
        with (Q/name).open('x',newline='',encoding='utf8') as f:
            w=None
            for i,x in enumerate(pool.map(func,keys),1):
                if w is None:w=csv.DictWriter(f,fieldnames=list(x),lineterminator='\n');w.writeheader()
                w.writerow(x)
                if i%32==0:f.flush();print(name,i,flush=True)
def gate3():
    lines=read(Q/'native_rsd.pmf').splitlines();p=[x.split()[1] for x in lines];p[1],p[2]=p[2],p[1]
    path=Q/'canary.pmf';path.write_bytes(''.join(f'{i} {v}\n' for i,v in enumerate(p,1)).encode())
    run=subprocess.run([str(Q/'probe.exe'),path.name],cwd=Q,env=env,capture_output=True)
    require(run.returncode==0,'Canary normalization failed')
    rr=[]
    for r,g in sorted(available)[:4]:
        n=Q/'runs/NATIVE_RSD_GATE'/f'r{r:02}'/g
        w=single('CANARY_GATE',r,g,path)
        local,glob=canonical(paths(n,g),g);alt,altglob=canonical(paths(w,g),g)
        require(all(x!=y for x,y in zip(local,alt)),'STOP_CUSTOM_PMF_PATH_INACTIVE')
        require(glob==altglob,'STOP_CANDIDATE_GLOBAL_DRIFT')
        rr.append(dict(r=r,prefix=g,native_local=local,canary_local=alt,native_global=glob,canary_global=altglob))
    put(Q/'GATE3.json',dict(status='PASS',canary_sha256=sha(path),scope='encoding-only, no diagnostics',pairs=rr))
if __name__=='__main__':
    for gate,action,output in [('Gate2',lambda:all_pairs(per_pair,'GATE2.csv'),'GATE2.csv'),('Gate3',gate3,'GATE3.json'),('Instrumentation',lambda:all_pairs(inst,'INSTRUMENTATION.csv'),'INSTRUMENTATION.csv')]:
        try:
            action();log(gate,'no change','planned validation','PASS',{'evidence':sha(Q/output)})
        except BaseException as exc:
            log(gate,'no change',str(exc),'FAILED',{'source':sha(Q/'candidate_encoder_B.c')});raise

