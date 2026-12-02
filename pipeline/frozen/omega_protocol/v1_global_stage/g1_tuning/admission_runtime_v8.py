"""Versioned operational indexing and FIFO. No scientific configuration."""
from pathlib import Path
from contextlib import contextmanager
import os,json,hashlib,sqlite3,threading,time,collections,weakref,uuid
_replace=os.replace
_states={};_guard=threading.Lock();_boot={};_counter_boot={}

def fail(code):raise RuntimeError(code)
def _json(path):
    with Path(path).open(encoding='utf-8-sig') as f:return json.load(f)
def _write(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_name('x'+uuid.uuid4().hex[:16]+'.tmp')
    payload=(json.dumps(data,ensure_ascii=False,sort_keys=True)+'\n').encode('utf8')
    with temp.open('xb') as f:f.write(payload);f.flush();os.fsync(f.fileno())
    _replace(temp,path)
    if path.read_bytes()!=payload:fail('STOP_INDEX_COMMIT_VERIFY_FAILED')

def reserve(ops,directory,purpose):
    directory=ops.mkdir(directory);key=hashlib.sha256(str(directory).casefold().encode('utf8')).hexdigest()
    with ops.raw_lock(ops.state_lock_path(directory/'reservation')):
        store=ops.mkdir(ops.OPS/'n'/key);idx=ops.check_path(ops.OPS/'i'/(key+'.json'),True)
        current=_json(idx) if idx.exists() else None;cachekey=(os.getpid(),str(idx))
        signature=store.stat().st_mtime_ns
        if current is not None:
            if current.get('directory')!=str(directory) or current.get('schema')!=7:fail('STOP_COUNTER_INDEX_MISMATCH')
            if current['store_mtime_ns']!=signature:fail('STOP_COUNTER_REUSE_OR_GAP')
            last=current['last'];tail=store/f'n{last:016x}.id'
            if last and (not tail.is_file() or ops.digest(tail)!=current['last_sha256']):fail('STOP_COUNTER_REUSE_OR_GAP')
        else:last=0
        if cachekey not in _counter_boot:
            records=sorted(store.glob('n*.id'));previous=None
            for i,p in enumerate(records,1):
                if p.name!=f'n{i:016x}.id':fail('STOP_COUNTER_REUSE_OR_GAP')
                d=_json(p)
                if d.get('number')!=i or d.get('directory')!=str(directory):fail('STOP_COUNTER_UNVERIFIED')
                if 'previous_reservation_sha256' in d and d['previous_reservation_sha256']!=previous:fail('STOP_COUNTER_CHAIN_MISMATCH')
                previous=ops.digest(p)
            if current is not None and len(records)!=last:fail('STOP_COUNTER_REUSE_OR_GAP')
            if current is None:last=len(records)
            for p in list(directory.glob('t*.tmp'))+list((directory/'h').glob('*.json')):
                stem=p.stem[1:] if p.name.startswith('t') else p.stem
                if len(stem)!=16 or int(stem,16)>last:fail('STOP_COUNTER_REUSE_OR_GAP')
            _counter_boot[cachekey]=True
        number=last+1
        if number>0xffffffffffffffff:fail('STOP_COUNTER_EXHAUSTED')
        if (directory/f't{number:016x}.tmp').exists() or (directory/'h'/f'{number:016x}.json').exists():fail('STOP_COUNTER_REUSE_OR_GAP')
        previous=ops.digest(store/f'n{last:016x}.id') if last else None
        p=ops.check_path(store/f'n{number:016x}.id',True)
        data={'number':number,'directory':str(directory),'purpose':purpose,'at':ops.now(),'previous_reservation_sha256':previous}
        with p.open('x',encoding='utf8',newline='\n') as f:json.dump(data,f,ensure_ascii=False,allow_nan=False);f.flush();os.fsync(f.fileno())
        _write(idx,{'schema':7,'directory':str(directory),'last':number,'last_sha256':ops.digest(p),'store_mtime_ns':store.stat().st_mtime_ns})
        return number

def _child(root,path):
    try:parts=Path(path).relative_to(Path(root)/'.ops/j').parts
    except ValueError:return False
    return len(parts)==4 and len(parts[0])==64 and parts[1]=='c' and len(parts[2])==16 and parts[3]=='s.json'

def root_for_child(path):
    p=Path(path)
    for ancestor in p.parents:
        if ancestor.name=='.ops' and _child(ancestor.parent,p):return ancestor.parent
    return None

@contextmanager
def database(ops,root):
    base=ops.mkdir(Path(root)/'.ops');path=ops.check_path(base/'i.db',True)
    with ops.raw_lock(base/'i.lock'):
        db=sqlite3.connect(path,timeout=30,isolation_level=None)
        try:
            db.execute('PRAGMA synchronous=FULL')
            db.execute('CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY,value TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS child (path TEXT PRIMARY KEY,active INTEGER NOT NULL CHECK(active IN(0,1)),sha TEXT)')
            db.execute('CREATE INDEX IF NOT EXISTS active_child ON child(active)')
            db.execute('INSERT OR IGNORE INTO meta VALUES (?,?)',('schema','7'))
            db.execute('INSERT OR IGNORE INTO meta VALUES (?,?)',('root',str(Path(root).resolve())))
            db.execute('INSERT OR IGNORE INTO meta VALUES (?,?)',('active_count','0'))
            db.execute('INSERT OR IGNORE INTO meta VALUES (?,?)',('bootstrapped','0'))
            if dict(db.execute('SELECT key,value FROM meta')).get('root')!=str(Path(root).resolve()):fail('STOP_REGISTRY_ROOT_MISMATCH')
            if db.execute("SELECT value FROM meta WHERE key='schema'").fetchone()[0]!='7':fail('STOP_REGISTRY_SCHEMA_MISMATCH')
            expected=int(db.execute("SELECT value FROM meta WHERE key='active_count'").fetchone()[0])
            if db.execute('SELECT count(*) FROM child WHERE active=1').fetchone()[0]!=expected:fail('STOP_REGISTRY_COUNT_MISMATCH')
            db.execute('BEGIN IMMEDIATE')
            try:yield db;db.execute('COMMIT')
            except BaseException:db.execute('ROLLBACK');raise
        finally:db.close()

def register(ops,path):
    root=root_for_child(path)
    if root is None:return
    key=Path(path).relative_to(root).as_posix()
    with database(ops,root) as db:
        row=db.execute('SELECT active,sha FROM child WHERE path=?',(key,)).fetchone()
        if row and row[0]==0:fail('STOP_TERMINAL_CHILD_IMMUTABLE')
        if row is None:
            db.execute('INSERT INTO child VALUES (?,1,NULL)',(key,))
            db.execute("UPDATE meta SET value=CAST(value AS INTEGER)+1 WHERE key='active_count'")

def _terminal(d):return d.get('status')=='EXITED' and d.get('tree',{}).get('active_processes')==0 and d.get('termination',{}).get('state')=='TERMINATED'

def _retire(db,key,h):
    row=db.execute('SELECT active,sha FROM child WHERE path=?',(key,)).fetchone()
    if row is None:fail('STOP_REGISTRY_ENTRY_MISSING')
    if row[0]==0:
        if row[1]!=h:fail('STOP_TERMINAL_CHILD_HASH_MISMATCH')
    else:
        db.execute('UPDATE child SET active=0,sha=? WHERE path=?',(h,key))
        db.execute("UPDATE meta SET value=CAST(value AS INTEGER)-1 WHERE key='active_count'")

def reconcile(ops,root):
    """One complete validation per process/root; no admission lifetime scan."""
    root=Path(root);cachekey=(os.getpid(),str(root.resolve()))
    if cachekey in _boot:return 0
    ops.inspect_legacy(root)
    paths=list((root/'.ops/j').glob('*/c/*/s.json'))
    with database(ops,root) as db:
        if db.execute('PRAGMA quick_check').fetchone()[0]!='ok':fail('STOP_REGISTRY_CORRUPT')
        prior=dict((p,(a,h)) for p,a,h in db.execute('SELECT path,active,sha FROM child'))
        initialized=db.execute("SELECT value FROM meta WHERE key='bootstrapped'").fetchone()[0]=='1'
    actual={p.relative_to(root).as_posix():p for p in paths}
    if set(prior)-set(actual):fail('STOP_CHILD_STATE_UNVERIFIED')
    if initialized and set(actual)!=set(prior):fail('STOP_REGISTRY_MEMBERSHIP_MISMATCH')
    for key,path in actual.items():
        with ops.state_access(path):
            d=_json(path);h=ops.digest(path)
            with database(ops,root) as db:
                if key not in prior:
                    if initialized:fail('STOP_REGISTRY_MEMBERSHIP_MISMATCH')
                    db.execute('INSERT INTO child VALUES (?,1,NULL)',(key,));db.execute("UPDATE meta SET value=CAST(value AS INTEGER)+1 WHERE key='active_count'")
                if key in prior and prior[key][0]==0:
                    if not _terminal(d) or prior[key][1]!=h:fail('STOP_TERMINAL_CHILD_HASH_MISMATCH')
                if _terminal(d):_retire(db,key,h)
    with database(ops,root) as db:db.execute("UPDATE meta SET value='1' WHERE key='bootstrapped'")
    _boot[cachekey]=True
    return len(paths)

def active_guard(ops,root):
    root=Path(root);startup=reconcile(ops,root)
    ops.inspect_legacy(root)
    with database(ops,root) as db:active=[x[0] for x in db.execute('SELECT path FROM child WHERE active=1 ORDER BY path')]
    for key in active:
        path=root/key
        with ops.state_access(path):
            if not path.is_file():fail('STOP_CHILD_STATE_UNVERIFIED')
            d=_json(path)
            if _terminal(d):
                with database(ops,root) as db:_retire(db,key,ops.digest(path))
                continue
        # A closed/reused direct PID cannot erase identity-linked, recorded
        # termination evidence while descendant-tree termination is pending.
        if d.get('status')=='TREE_PENDING':
            identity=d.get('child_identity');termination=d.get('termination')
            if not isinstance(identity,dict) or not isinstance(termination,dict):fail('STOP_CHILD_STATE_UNVERIFIED')
            observation=termination.get('observation')
            verified=(identity.get('query_status')=='OBSERVED' and type(identity.get('pid')) is int and identity['pid']>0 and type(identity.get('creation_filetime')) is int and identity['creation_filetime']>0 and termination.get('state')=='TERMINATED' and termination.get('identity')==identity and isinstance(observation,dict) and observation.get('query_status')=='OBSERVED' and observation.get('pid')==identity['pid'] and observation.get('creation_filetime')==identity['creation_filetime'] and observation.get('wait_code')==0)
            if not verified:fail('STOP_CHILD_STATE_UNVERIFIED')
            fail('STOP_CHILD_TREE_UNVERIFIED')
        statepath=path.parents[2]/'s.json';state=ops.read_json(statepath) if statepath.exists() else {}
        slot=state.get('slot',{}).get('path')
        healthy=ops.process_state(d.get('parent_identity'))['state']=='ALIVE' and state.get('status')=='RUNNING' and slot and Path(slot).is_relative_to(root/'locks') and ops._held(slot)
        # Missing PID / uncommitted registration is never considered safe.
        if d.get('status')=='ACTIVE' and d.get('registered_before_resume') and healthy and ops.process_state(d.get('child_identity'))['state'] in ('ALIVE','TERMINATED'):continue
        if ops.process_state(d.get('child_identity'))['state']=='ALIVE':fail('STOP_ACTIVE_CHILD_PROCESS')
        if ops.process_state(d.get('child_identity'))['state']!='TERMINATED':fail('STOP_CHILD_STATE_UNVERIFIED')
        fail('STOP_CHILD_TREE_UNVERIFIED')
    return {'startup_scanned':startup,'active_rows_read':len(active),'terminal_rows_read_in_steady_state':0}

def _queue(root):
    key=(os.getpid(),str(Path(root).resolve()))
    with _guard:
        if key not in _states:_states[key]={'condition':threading.Condition(),'queue':collections.deque(),'owner':None,'seq':0}
        return _states[key]

def telemetry(ops,root,event):
    directory=ops.mkdir(Path(root)/'.ops/e');name=f'{os.getpid()}_{threading.get_ident()}.jsonl';path=ops.check_path(directory/name,True)
    with path.open('a',encoding='utf8',newline='\n') as f:json.dump(event,f,ensure_ascii=False);f.write('\n');f.flush();os.fsync(f.fileno())

@contextmanager
def admission(ops,root,cancel=None,phase='admission'):
    q=_queue(root);cond=q['condition'];thread=threading.current_thread();tid=threading.get_ident();start=time.monotonic();deadline=start+30;owned=False;acquired=None;error=None;metrics={}
    with cond:
        if q['owner']==tid:fail('STOP_ADMISSION_NESTED')
        q['seq']+=1;ticket=q['seq'];token={'ticket':ticket,'thread':weakref.ref(thread)};q['queue'].append(token)
    base={'pid':os.getpid(),'process':ops.process_identity(),'thread':tid,'ticket':ticket,'phase':phase}
    try:
        telemetry(ops,root,{**base,'event':'REQUEST','at':ops.now()})
        with cond:
            while True:
                if cancel is not None and cancel.is_set():fail('STOP_ADMISSION_CANCELLED')
                if time.monotonic()>=deadline:fail('STOP_STATE_ACCESS_LOCK_TIMEOUT')
                head=q['queue'][0]['thread']()
                if head is None or not head.is_alive():fail('STOP_ADMISSION_WAITER_UNVERIFIED')
                if q['queue'][0] is token and q['owner'] is None:q['owner']=tid;owned=True;break
                cond.wait(min(.02,max(0,deadline-time.monotonic())))
        with ops.raw_lock(Path(root)/'.ops/a.lock',deadline=deadline):
            acquired=time.monotonic();telemetry(ops,root,{**base,'event':'ACQUIRE','at':ops.now(),'wait_seconds':acquired-start})
            metrics=active_guard(ops,root)
            yield
    except BaseException as exc:error=str(exc);raise
    finally:
        ended=time.monotonic()
        with cond:
            if owned:q['owner']=None
            if token in q['queue']:q['queue'].remove(token)
            cond.notify_all()
        telemetry(ops,root,{**base,'event':'TIMEOUT' if error=='STOP_STATE_ACCESS_LOCK_TIMEOUT' else 'ERROR' if error else 'RELEASE','at':ops.now(),'wait_seconds':(acquired if acquired is not None else ended)-start,'hold_seconds':ended-acquired if acquired is not None else 0,'error':error,**metrics})
