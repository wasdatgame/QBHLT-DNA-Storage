"""Runs the frozen command objects via the Windows Job Object and live disk guard."""
from frozen_inputs import *
from capacity import *
from threading import Event,Thread,RLock
from concurrent.futures import ThreadPoolExecutor,as_completed
import os,msvcrt,time,tarfile,hashlib
from datetime import datetime,timezone
from readiness_controller import run_child
from replay_readiness import host_env,ceiling_inputs
import windows_process_tree_v8 as windows_tree

def immutable(p,value):
    p.parent.mkdir(parents=True,exist_ok=True)
    need(not p.exists(),'STOP_IMMUTABLE_RECEIPT_COLLISION',p)
    tmp=p.with_name(p.name+'.pending')
    with tmp.open('x',encoding='utf8',newline='\n') as f:
        json.dump(value,f,ensure_ascii=False,sort_keys=True);f.write('\n');f.flush();os.fsync(f.fileno())
    os.rename(tmp,p)
    return p
def freeze_id(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def files_in(guard,path):
    return {name:digest(path/name) for name in guard.areas(path,stable=True)}
def isolation_helper(path):
    path=Path(path)
    need(path==path.resolve() and not path.is_symlink(),'STOP_PATH_REPARSE',path)

class Scheduler:
    def __init__(self,state,out,*,seam=None,backend=None):
        self.state=Path(state)
        self.out=Path(out)
        need(self.state.drive.upper()==self.out.drive.upper()=='C:','STOP_WRONG_VOLUME')
        self.state.mkdir(parents=True,exist_ok=True)
        need(self.state.resolve()==self.state and self.out.resolve()==self.out,'STOP_OUTPUT_REPARSE')
        self.mutex=RLock()
        self.cancel=Event()
        self.healthy=True
        self.result={}
        self.issue=[]
        self.backend=backend or run_child
        self.guard=Guard(self.state,self.event,**(seam or {}))
    def event(self,kind,body):
        with self.mutex:
            with (self.state/'events.jsonl').open('a',encoding='utf8',newline='\n') as f:
                f.write(json.dumps(dict(at=datetime.now(timezone.utc).isoformat(),kind=kind,**body),
                    ensure_ascii=False,separators=(',',':'))+'\n')

    def locked(self,callback):
        with (self.state/'controller.lock').open('a+b') as f:
            f.seek(0)
            try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            except OSError as e:raise RuntimeError('STOP_DUPLICATE_CONTROLLER') from e
            try:return callback()
            finally:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)

    def outputs(self,cell,h):
        return self.out/f'H{h}'/cell['key']
    def owner(self,cell,h):
        return self.state/'tasks'/f'H{h}'/cell['key']
    def closure(self,cell,h):
        return self.state/'anchors'/f'H{h}'/(cell['key'].replace('/','_')+'.json')

    def restore(self,plan):
        """One cryptographic restore pass per controller startup, including retained partials."""
        known={cell['key']:cell for cell in plan}
        selected=set()
        for h in (15,20):
            owners=self.state/'tasks'/f'H{h}'
            if not owners.exists():continue
            for role in owners.iterdir():
                for task in role.iterdir():
                    if not task.is_dir():continue
                    key=role.name+'/'+task.name
                    need(key in known,'STOP_FOREIGN_TASK_NAMESPACE',key)
                    cell=known[key]
                    root=self.outputs(cell,h)
                    seal=self.closure(cell,h)
                    for attempt in sorted(task.glob('a*')):
                        no_reparse(attempt)
                        done=attempt/'COMMITTED.json'
                        fail=attempt/'ABORTED.json'
                        moved=attempt/'PRESERVED.json'
                        intent=attempt/'PRESERVE_INTENT.json'
                        need((done.is_file() ^ fail.is_file()),'STOP_UNVERIFIED_PREVIOUS_CHILD',attempt)
                        cert=read(done if done.is_file() else fail)
                        need(cert['key']==key and cert['h']==h and cert['command_id']==freeze_id(cell) and cert['empty'] is True,
                             'STOP_RESUME_COMMAND_OR_TREE',attempt)
                        for name,hsh in cert['journal'].items():
                            need(Path(name).name==name,'STOP_JOURNAL_PATH')
                            bind(attempt/name,hsh)
                        if done.is_file():
                            need(seal.is_file() and read(seal)['sha256']==digest(done),'STOP_INDEPENDENT_RECEIPT_HASH',done)
                            self.guard.recorded((h,key),root,cert['files'],(*attempt.glob('*.json'),seal))
                            self.result[h,key]=cert
                            selected.add(seal)
                        else:
                            dest=attempt/'payload'
                            if moved.exists():
                                meta=read(moved)
                                need(meta['sha256']==freeze_id(cert['files']),'STOP_PARTIAL_RECEIPT_HASH')
                                self.guard.recorded((h,key,attempt.name),dest,cert['files'],attempt.glob('*.json'),partial=True)
                            else:
                                # Recover a crash between same-volume rename and its receipt using both file inventories.
                                if intent.exists():
                                    need(read(intent)['inventory']==freeze_id(cert['files']),'STOP_PARTIAL_INTENT_HASH')
                                    need(root.exists()!=dest.exists(),'STOP_PARTIAL_MOVE_AMBIGUOUS')
                                place=dest if dest.exists() else root
                                self.guard.recorded((h,key,attempt.name),place,cert['files'],attempt.glob('*.json'),partial=True)
                                if not intent.exists():immutable(intent,{'inventory':freeze_id(cert['files'])})
                                if not dest.exists():
                                    isolation_helper(root)
                                    isolation_helper(dest)
                                    os.rename(root,dest)
                                need(files_in(self.guard,dest)==cert['files'],'STOP_PARTIAL_MOVE_HASH')
                                immutable(moved,{'sha256':freeze_id(cert['files'])})
        anchor_root=self.state/'anchors'
        if anchor_root.exists():
            need(set(x for x in anchor_root.rglob('*') if x.is_file())==selected,'STOP_MISSING_COMPLETION_RECEIPT')
        if self.out.exists():
            for path in self.out.glob('H*/*/*'):
                if path.is_dir():
                    scope=int(path.parents[1].name[1:]),path.parent.name+'/'+path.name
                    need(scope in self.result,'STOP_UNRECEIPTED_OUTPUT_ROOT',path)

    def monitor(self,done):
        while not done.wait(.20):
            if (self.state/'REQUEST_STOP').is_file():self.cancel.set()
            if self.cancel.is_set():break
            try:self.guard.tick()
            except BaseException as exc:
                self.issue.append(str(exc));self.cancel.set()
                self.event('MONITOR_STOP',{'reason':str(exc)})
                break

    def _prepare_call(self,cell,name,root):
        c=cell['calls'][name]
        need(Path(c['cwd'])==root,'STOP_FROZEN_WORKING_DIRECTORY')
        argv=c['argv']
        for flag in ('--output-root','--output-dir'):
            if flag in argv:
                dst=cygpath(argv[argv.index(flag)+1])
                need(dst.parent==root and not dst.exists() and dst.name not in ('tmp','controller_logs','review'),
                     'STOP_OUTPUT_NAMESPACE_COLLISION',dst)
        tmp=Path(c['controlled_environment']['TMP'])
        need(tmp.is_relative_to(root/'tmp') and tmp!=root/'tmp','STOP_TMP_NAMESPACE')
        tmp.mkdir(parents=True,exist_ok=True)
        no_reparse(tmp)
        return c

    def native(self,cell,h,name,root,journal,tree_empty):
        c=self._prepare_call(cell,name,root)
        identity=freeze_id(c)
        immutable(journal/(name+'_START.json'),dict(command=identity,cwd=c['cwd']))
        log=root/'controller_logs';log.mkdir(exist_ok=True)
        tree_empty[0]=False
        with (log/(name+'.stdout')).open('xb') as stdout,(log/(name+'.stderr')).open('xb') as stderr:
            r=self.backend(windows_tree,c['command'],Path(c['cwd']),host_env(c['controlled_environment'],c['command'][0]),
                           stdout,stderr,c['timeout_seconds'],self.cancel)
        tree_empty[0]=r['tree']['active_processes']==0
        immutable(journal/(name+'_EXIT.json'),dict(**r,command=identity))
        need(tree_empty[0],'STOP_PROCESS_TREE_PENDING',cell['key'])
        need(r['returncode']==0 and r['reason'] is None,'STOP_NATIVE_'+name.upper(),r['reason'])

    def adopt(self,cell,root,journal):
        reuse=cell['reuse']
        evidence=reuse['proof_of_previous_18_cell_byte_replay']
        bind(evidence['path'],evidence['sha256'])
        origin=Path(reuse['reference'])
        for relative,h in reuse['expected_output_hashes'].items():
            allowed=Path(relative)
            need(not allowed.is_absolute() and '..' not in allowed.parts,'STOP_ARCHIVE_PATH',relative)
            source=bind(origin/allowed,h)
            target=root/allowed
            target.parent.mkdir(parents=True,exist_ok=True)
            with source.open('rb') as s,target.open('xb') as f:
                import shutil
                shutil.copyfileobj(s,f,1024*1024)
            bind(target,h)
            need(not self.cancel.is_set(),'STOP_ARCHIVE_ADOPTION_INTERRUPTED')
        immutable(journal/'ADOPTED.json',dict(source=str(origin),input_pool=cell['pool_sha256'],original_hashes_verified=True))

    def _one(self,cell,h,*,reuse=True,pack=True):
        key=h,cell['key']
        if key in self.result:
            self.event('REUSED_COMPLETE',{'key':key})
            return self.result[key]
        root=self.outputs(cell,h)
        journal=self.owner(cell,h)
        need(not root.exists(),'STOP_UNRECEIPTED_OUTPUT_ROOT',root)
        prev=list(journal.glob('a*'))
        attempt=journal/f'a{len(prev)+1:04d}';attempt.mkdir(parents=True)
        isolation_helper(root)
        root.mkdir(parents=True)
        isolation_helper(root)
        empty=[True]
        allocated=False
        stamp=self.closure(cell,h)
        staged=stamp.with_name(stamp.name+'.staged')
        def receipts():
            return (*attempt.glob('*.json'),*(p for p in (staged,stamp) if p.exists()))
        try:
            self.guard.reserve(key,root,receipts,
                idle=lambda:self.healthy,publications=(('review/RESTORE_SHA256.json.pending','review/RESTORE_SHA256.json'),*
                    tuple(tuple(x) for x in cell.get('publications',()))))
            allocated=True
            immutable(attempt/'INTENT.json',dict(key=key,command_id=freeze_id(cell)))
            if h==15 and reuse and cell.get('reuse'):
                self.adopt(cell,root,attempt)
            else:
                stages=('sample','cluster','local','trace') if h==15 else ('extend_trace',)
                if h==15 and cell['trial']==1:stages+=('ceiling',)
                for name in stages:
                    need(not self.cancel.is_set(),'STOP_CONTROLLED_BEFORE_STAGE',name)
                    if name=='ceiling':ceiling_inputs(root)
                    self.native(cell,h,name,root,attempt,empty)
            need(not self.cancel.is_set(),'STOP_CONTROLLED_BEFORE_COMMIT',cell['key'])
            if pack:archive(root,self.cancel)
            owned=files_in(self.guard,root)
            finished=dict(key=cell['key'],h=h,empty=True,command_id=freeze_id(cell),
                files=owned,attempt=str(attempt),journal={p.name:digest(p) for p in attempt.glob('*.json')})
            done=immutable(attempt/'COMMITTED.json',finished)
            immutable(staged,dict(sha256=digest(done)))
            self.guard.close(key,tree_empty=empty[0],partial=False)
            allocated=False
            os.rename(staged,stamp)
            self.result[key]=finished
            return finished
        except BaseException as exc:
            self.cancel.set()
            if not empty[0]:
                self.healthy=False
                self.event('UNVERIFIED_CHILD',{'key':key,'reason':str(exc)})
            elif not (attempt/'COMMITTED.json').exists():
                immutable(attempt/'ABORTED.json',dict(key=cell['key'],h=h,empty=True,
                          command_id=freeze_id(cell),files=files_in(self.guard,root),reason=str(exc),
                          journal={p.name:digest(p) for p in attempt.glob('*.json')}))
                if allocated:self.guard.close(key,tree_empty=True,partial=True)
            raise

    def run_phase(self,cells,h,*,workers=4,reuse=True,pack=True):
        need(1<=workers<=4,'STOP_WORKER_CAP')
        need(len({x['key'] for x in cells})==len(cells),'STOP_DUPLICATE_TASK')
        unique=Event()
        mgr=Thread(target=self.monitor,args=(unique,))
        mgr.start()
        try:
            with ThreadPoolExecutor(max_workers=workers) as slots:
                for index in range(0,len(cells),workers):
                    need(not self.cancel.is_set(),'STOP_ADMISSION_CLOSED')
                    queued=[slots.submit(self._one,x,h,reuse=reuse,pack=pack) for x in cells[index:index+workers]]
                    errors=[]
                    for f in as_completed(queued):
                        try:f.result()
                        except BaseException as e:errors.append(e);self.cancel.set()
                    if errors:raise RuntimeError(self.issue[0]) if self.issue else errors[0]
            done=[self.result[h,x['key']] for x in cells]
            return done
        finally:unique.set();mgr.join()

def archive(root,cancel):
    folder=root/'review';folder.mkdir()
    target=folder/'raw.tar.xz'
    expected={}
    with tarfile.open(target,'x:xz',preset=3) as z:
        for p in sorted(root.rglob('*')):
            need(not cancel.is_set(),'STOP_ARCHIVE_INTERRUPTED')
            no_reparse(p)
            if not p.is_file() or p.is_relative_to(folder):continue
            key=p.relative_to(root).as_posix()
            expected[key]=digest(p)
            z.add(p,arcname=key,recursive=False)
    seen={}
    with tarfile.open(target,'r|xz') as z:
        for e in z:
            need(e.isfile() and e.name not in seen,'STOP_ARCHIVE_MEMBER',e.name)
            with z.extractfile(e) as f:seen[e.name]=hashlib.file_digest(f,'sha256').hexdigest()
    need(expected==seen,'STOP_ARCHIVE_RESTORE_HASH')
    immutable(folder/'RESTORE_SHA256.json',dict(archive=digest(target),contents=seen))
