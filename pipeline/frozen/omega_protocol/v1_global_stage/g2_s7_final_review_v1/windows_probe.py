"""Run pinned published G0 r02/t01 in isolated paths. No scope beyond that cell."""
from scope import *
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Event,Thread
import ctypes as C
from ctypes import wintypes as W
import time, traceback

sys.path.insert(0,str(R))
from readiness_controller import run_child
from replay_readiness import tree_module, host_env, ceiling_inputs

K=C.WinDLL('kernel32',use_last_error=True)
PS=C.WinDLL('psapi',use_last_error=True)
class MEM(C.Structure):
    _fields_=[('dwLength',W.DWORD),('dwMemoryLoad',W.DWORD)]+[(x,C.c_ulonglong) for x in
        ('total_phys','available_phys','total_page','available_page','total_virtual','available_virtual','extended_virtual')]
class PROC(C.Structure):
    _fields_=[('size',W.DWORD),('usage',W.DWORD),('pid',W.DWORD),('heap',C.c_size_t),('mod',W.DWORD),
              ('threads',W.DWORD),('ppid',W.DWORD),('prio',W.LONG),('flags',W.DWORD),('name',W.WCHAR*260)]
class WS(C.Structure):
    _fields_=[('size',W.DWORD),('faults',W.DWORD)]+[(k,C.c_size_t) for k in
        ('peak','working','qpp','qp','qpn','qn','page','peakpage','private')]
class IO(C.Structure):
    _fields_=[(k,C.c_ulonglong) for k in ('rop','wop','oop','read','written','other')]
K.CreateToolhelp32Snapshot.argtypes=(W.DWORD,W.DWORD)
K.CreateToolhelp32Snapshot.restype=W.HANDLE
K.Process32FirstW.argtypes=(W.HANDLE,C.POINTER(PROC))
K.Process32NextW.argtypes=K.Process32FirstW.argtypes
K.OpenProcess.argtypes=(W.DWORD,W.BOOL,W.DWORD)
K.OpenProcess.restype=W.HANDLE
K.CloseHandle.argtypes=(W.HANDLE,)
K.GetProcessIoCounters.argtypes=(W.HANDLE,C.POINTER(IO))
PS.GetProcessMemoryInfo.argtypes=(W.HANDLE,C.POINTER(WS),W.DWORD)

def process_sample():
    snap=K.CreateToolhelp32Snapshot(2,0)
    mapping={}
    if snap not in (None,C.c_void_p(-1).value):
        try:
            x=PROC();x.size=C.sizeof(x)
            ok=K.Process32FirstW(snap,C.byref(x))
            while ok:
                mapping[x.pid]=x.ppid
                ok=K.Process32NextW(snap,C.byref(x))
        finally:K.CloseHandle(snap)
    joined={os.getpid()}
    while any(pid not in joined and parent in joined for pid,parent in mapping.items()):
        joined.update(pid for pid,parent in mapping.items() if parent in joined)
    ws=comm=read=write=n=0
    for pid in joined-{os.getpid()}:
        h=K.OpenProcess(0x1000|0x0010,False,pid)
        if not h:continue
        try:
            x=WS();x.size=C.sizeof(x)
            i=IO()
            if PS.GetProcessMemoryInfo(h,C.byref(x),x.size):
                ws+=x.working;comm+=x.private;n+=1
            if K.GetProcessIoCounters(h,C.byref(i)):
                read+=i.read;write+=i.written
        finally:K.CloseHandle(h)
    return n,ws,comm,read,write

def host_sample():
    m=MEM();m.dwLength=C.sizeof(m)
    idle,kernel,user=(W.FILETIME() for _ in range(3))
    stop(bool(K.GlobalMemoryStatusEx(C.byref(m))) and bool(K.GetSystemTimes(C.byref(idle),C.byref(kernel),C.byref(user))),
         'STOP_RESOURCE_TELEMETRY')
    def sq(x):return (x.dwHighDateTime<<32)|x.dwLowDateTime
    return m.available_phys,sq(idle),sq(kernel)+sq(user)

def sizes(root):
    complete=temp=0
    for p,d,files in os.walk(root):
        under_temp='tmp' in Path(p).relative_to(root).parts
        for n in files:
            try:length=(Path(p)/n).stat().st_size
            except FileNotFoundError:continue
            complete+=length
            if under_temp:temp+=length
    return complete,temp

def monitor(root,done,request):
    fields=['elapsed_s','free_disk_bytes','available_mem_bytes','host_cpu_pct','active_descendants','descendant_ws_bytes',
        'descendant_commit_bytes','active_read_bytes','active_write_bytes','tree_logical_bytes','tmp_logical_bytes']
    start=time.monotonic()
    with (root/'RESOURCES.csv').open('x',encoding='utf8',newline='') as f:
        w=csv.writer(f,lineterminator='\n');w.writerow(fields)
        _,baseidle,baseall=host_sample()
        while True:
            avail,idle,total=host_sample()
            cap=shutil.disk_usage(root).free
            cpu=100*(1-(idle-baseidle)/(total-baseall)) if total>baseall else 0
            w.writerow([round(time.monotonic()-start,3),cap,avail,round(cpu,3),*process_sample(),*sizes(root)])
            f.flush()
            baseidle,baseall=idle,total
            if cap<20_000_000_000 or avail<3_000_000_000:request.set()
            if done.wait(1.0):break

def chosen_ready():
    pins()
    x=choose()
    pool=nt(x['calls'][0]['argv'][x['calls'][0]['argv'].index('--input-file')+1])
    index=PRE/'POOL_BINDINGS_128.json'
    pre=jd(PRE/'COMMAND_AND_INPUT_FREEZE.json')
    bound=jd(info(index,pre['pools']['sha256'])['path'])['pool_records']['G0/2']
    info(pool,bound['pool']['sha256'])
    for group in bound['encoding_files']:
        for f in group['files']:
            entry=f['source']
            old=pool.parent/group['prefix']/Path(entry['path']).name
            if not old.exists() and Path(entry['path']).name.startswith('encoded_oligos_'):
                old=old.with_name('encoded_oligos.txt')
            info(old,entry['sha256'])
    return x,bound

def run_stage(tree,cell,stage,root,request, *, h15=None, h=15, observer=None):
    if h==20 or observer is not None:
        stop(stage=='trace' and h15 is not None,'STOP_EXTENSION_BINDING')
    entry=next(x for x in cell['calls'] if x['stage']==stage)
    orig=Path(cell['reference'])
    temp=root/'tmp'/stage
    temp.mkdir(parents=True)
    logs=root/'logs'
    logs.mkdir(exist_ok=True)
    def remap(s):
        if s.startswith(pos(orig)+'/'):
            tail=s[len(pos(orig))+1:]
            chosen=h15 if h15 is not None and tail.split('/')[0] in ('samples','clustered','local') else root
            return pos(chosen)+'/'+tail
        if s.startswith(str(orig)+'\\'):
            return str(root)+s[len(str(orig)):]
        return s
    argv=[remap(a) for a in entry['argv']]
    env={k:remap(v) for k,v in entry['controlled_environment'].items()}
    env.update(TEMP=str(temp),TMP=str(temp),TMPDIR=pos(temp),MAX_FOLDER_RSN=str(h*1000),OMEGA_MAX_FOLDER_RSN=str(h*1000))
    if h==20:
        point=argv.index('15000')
        stop(argv[point-1]=='14000','STOP_FROZEN_H15_ARG_HORIZON')
        argv[point+1:point+1]=[str(n) for n in range(16000,20001,1000)]
    if observer is not None:
        argv[0]=pos(observer)
        d=root/'observer_reads'
        d.mkdir()
        env['QBHLT_AUDIT_READ_DIR']=pos(d)
    command=[*entry['command'][:4],'exec '+shlex.join(argv)]
    record(logs/(stage+'_COMMAND.json'),dict(argv=argv,environment=env,cwd=str(root),command=command))
    with (logs/(stage+'.stdout')).open('xb') as out,(logs/(stage+'.stderr')).open('xb') as err:
        result=run_child(tree,command,root,host_env(env,command[0]),out,err,entry['timeout'],request)
    record(logs/(stage+'_EXIT.json'),result)
    stop(result['returncode']==0 and result['reason'] is None and result['tree']['active_processes']==0,
         'STOP_PUBLIC_CELL_NATIVE_'+stage+' '+str(root))

def standard(tree,cell,root,request):
    root=test_root(root)
    for stage in ('sample','cluster','local','trace','ceiling'):
        if stage=='ceiling':ceiling_inputs(root)
        run_stage(tree,cell,stage,root,request)
    original=Path(cell['reference'])
    hashes=cell['comparison_hashes']
    # Paths in CSV metadata can be different. Verify all original frozen scientific content matched previously.
    wanted=[name for name in hashes if name.endswith(('/sample_001.txt','_crc_passed_consensus.txt')) or name in
        ('r02_t01.csv','fallback/fallback_per_trial.csv','ceiling/ceiling.csv','samples/oligo_abundance_profile.csv',
         'fallback/oligo_abundance_profile.csv','fallback/folder_bias_summary.csv','fallback/fallback_decoding_results.csv')]
    for name in wanted:
        info(original/name,hashes[name])
        info(root/name,hashes[name])
    return dict(root=str(root),scientific_hashes_verified=len(wanted),payload_bytes=sizes(root)[0])

def run_reference(tree,cell):
    target=test_root(OUT/'native')
    request=Event();done=Event()
    met=Thread(target=monitor,args=(target,done,request))
    met.start()
    try:
        fifteen=target/'H15'
        result15=standard(tree,cell,fifteen,request)
        twenty=test_root(target/'H20')
        run_stage(tree,cell,'trace',twenty,request,h15=fifteen,h=20)
        record(target/'NATIVE_REF.json',dict(H15=result15,H20_root=str(twenty),scope='public G0 r02 trial 1',
           window_source='frozen Windows binaries; Stage 1 H15 outputs reused verbatim by H20'))
    finally:
        done.set();met.join()

def run_bench(tree,cell,workers):
    target=test_root(OUT/'bench'/str(workers))
    request=Event();done=Event()
    stamp=time.monotonic()
    met=Thread(target=monitor,args=(target,done,request))
    met.start()
    try:
        with ThreadPoolExecutor(max_workers=workers) as ex:
            todo=[ex.submit(standard,tree,cell,target/f'{i+1:02d}',request) for i in range(8)]
            results=[]
            for f in as_completed(todo):
                try:results.append(f.result())
                except Exception:
                    request.set()
                    raise
        elapsed=time.monotonic()-stamp
        record(target/'RESULT.json',dict(status='PASS',workers=workers,finite_same_cell_copies=8,
            elapsed_seconds=elapsed,cells_per_minute=480/elapsed,results=results,
            identical_immutable_production_binaries=True,all_native_internal_workers=1))
        print('PASS worker bench',workers,round(480/elapsed,3),flush=True)
    finally:
        done.set();met.join()

if __name__=='__main__':
    try:
        cell,inputs=chosen_ready()
        tree=tree_module()
        # Saturation probes use a single approved public logical cell in independent roots.
        if sys.argv[1]=='reference':
            run_reference(tree,cell)
            print('PASS native H15 and H20 fixture creation',flush=True)
        elif sys.argv[1]=='benchmark':
            for count in (4,6,8):run_bench(tree,cell,count)
        else:raise ValueError('STOP_PROBE_SCOPE')
    except Exception as exc:
        record('PROBE_STOP_'+sys.argv[1]+'.json',dict(status='STOP_WINDOWS_PUBLIC_G0_FIXTURE',reason=str(exc),trace=traceback.format_exc()))
        raise
