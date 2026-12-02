"""Operational audit Controller with independent receipt anchors. Fixtures only."""
from controller import *

class AnchoredController(AuditController):
    def __init__(self,base,settings,*,signals=None):
        super().__init__(base,settings,signals=signals)
        self.seals=self.base/'receipt_anchors'
        self.seals.mkdir(exist_ok=True)
        verify_path(self.base,self.seals)

    def run(self,jobs,operation,*,workers=4,phase_minimum=0):
        # Durable contracts are JSON, so normalize tuple/list representation before any comparison or receipt creation.
        stable=json.loads(json.dumps(jobs,allow_nan=False))
        return super().run(stable,operation,workers=workers,phase_minimum=phase_minimum)

    def _anchor(self,p):
        return self.seals/(sha_key(p.relative_to(self.base).as_posix())+'.json')

    def _write_anchor(self,p,contract):
        target=self._anchor(p)
        if not target.exists():
            receipt(target,dict(relative_path=p.relative_to(self.base).as_posix(),receipt_sha256=sha(p),contract=contract))
        return target

    def _restore(self,planned):
        contracts={j['key']:j for j in planned}
        table={}
        for a in self.seals.iterdir():
            verify(a.suffix=='.json','STOP_UNCERTAIN_RECEIPT_BINDING',a)
            verify_path(self.base,a)
            r=read(a)
            p=self.base/r['relative_path']
            verify(p.is_file(),'STOP_DISK_DURABLE_WORK_FILE_MISSING',p)
            verify_path(self.base,p)
            verify(a==self._anchor(p) and sha(p)==r['receipt_sha256'],'STOP_DURABLE_RECEIPT_HASH_MISMATCH',p)
            verify(read(p)['contract']==r['contract'],'STOP_DURABLE_RECEIPT_CONTRACT',p)
            key=r['contract']['key']
            verify(key not in contracts or contracts[key]==r['contract'],'STOP_RESUME_SEED_OR_INPUT_MISMATCH',key)
            contracts[key]=r['contract']
            table[p]=a
        observed=[]
        for p in self.base.iterdir():
            if p.is_dir() and p!=self.seals:
                verify_path(self.base,p)
                verify(p.name in contracts,'STOP_UNREGISTERED_JOB_DIRECTORY',p)
                if (p/'COMPLETE.json').exists():observed.append(p/'COMPLETE.json')
                for a in p.iterdir():
                    if a.name.startswith('a_'):
                        verify_path(self.base,a)
                        if (a/'ABORTED.json').exists():observed.append(a/'ABORTED.json')
        verify(set(observed)==set(table),'STOP_UNCERTAIN_RECEIPT_BINDING')
        super()._restore(list(contracts.values()))
        for p,a in table.items():
            token=p.parent.name if p.name=='COMPLETE.json' else p.parent.parent.name+'#'+p.parent.name
            self.guard.closed[token]['journal_bytes']+=self.guard.probe(a)

    def _one(self,j,operation,minimum):
        key=j['key']
        try:
            result=super()._one(j,operation,minimum)
        except Exception:
            target=self.base/key
            if target.is_dir():
                for p in target.glob('a_*/ABORTED.json'):
                    self._write_anchor(p,j)
            raise
        if result['disposition']=='EXECUTED':
            a=self._write_anchor(self.base/key/'COMPLETE.json',j)
            with self.guard.lock:
                ledger=self.guard.closed[key]
                ledger['journal_bytes']+=self.guard.probe(a)
                verify(sum(ledger['files'].values())+ledger['journal_bytes']<=self.guard.task_limit,
                       'STOP_DISK_JOB_TOTAL_ALLOCATION_EXCEEDED',key)
                self.guard._capacity()
        return result

def sha_key(text):
    import hashlib
    return hashlib.sha256(text.encode('utf8')).hexdigest()[:32]
