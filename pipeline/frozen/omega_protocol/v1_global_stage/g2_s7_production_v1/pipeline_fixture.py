"""Full-size synthetic result receipt interface, same production orchestrator and G0 gate."""
from production import *
from io import StringIO

def table(header,rows):
    s=StringIO()
    w=csv.writer(s,lineterminator='\n');w.writerow(header);w.writerows(rows)
    return s.getvalue().encode()

class GuardSeam:
    retained_total=0
    retained={}
    def check_volume(self,*,new=False):return 500_000_000_000

class PreparedReceipts:
    """Only native results are synthesized. Production phase ordering/analysis are unmodified."""
    def __init__(self,root,definitions,fail_g0=False):
        self.state=root/'state'
        self.out=root/'out'
        self.cells=definitions
        self.fail_g0=fail_g0
        self.result={}
        self.guard=GuardSeam()
        self.phases=[]
    def outputs(self,c,h):return self.out/f'H{h}'/c['key']
    def restore(self,rows):need(rows==self.cells,'STOP_SYNTHETIC_SCOPE')
    def run_phase(self,cells,h,**opts):
        r=cells[0]['arm']
        self.phases.append((r,h,len(cells)))
        need(h==15,'STOP_UNEXPECTED_H20_FOR_SYNTHETIC')
        results=[]
        for cell in cells:
            key=cell['key']
            root=self.outputs(cell,h)
            if (h,key) not in self.result:
                root.mkdir(parents=True)
                bars=cell['barcode_order']
                stage=table(('barcode','prefix','sampling_number','trial','success'),[(b,b[:3],5000,1,1) for b in bars])
                ver=1 if self.fail_g0 and cell['arm']=='G0' and cell['key']=='G0/r01_t01' else 0
                if ver:
                    stage=stage.replace((bars[0]+','+bars[0][:3]+',5000,1,1').encode(),
                                        (bars[0]+','+bars[0][:3]+',5000,1,0').encode())
                trace=table(('barcode','trial','folder_rsn','fallback_success'),
                            [(bars[0],1,k,0) for k in range(1000,15001,1000)] if ver else [])
                art={'local/decode_results_all.csv':stage,key.rsplit('/',1)[1]+'.csv':trace}
                if cell['trial']==1:
                    art['ceiling/ceiling.csv']=table(('file','prefix','BP_possible','target_count','recovered_count','inconsistent','value_mismatch'),
                        [(b,b[:3],1,288,288,0,0) for b in bars])
                for n,data in art.items():
                    p=root/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
                self.result[h,key]={'files':{n:digest(root/n) for n in art},'synthetic':True}
            results.append(self.result[h,key])
        return results

def main():
    f=HERE/'fixtures/dag';f.mkdir(parents=True)
    c=production_inputs(full_hash=False)
    rows=sorted(c.rows,key=lambda q:(q['arm'],q['family'],q['trial']))
    keys=roster(c.key_order)
    incomplete={(21,'TCG'),(49,'GAG')}
    original=f/'synthetic_g0_tau.csv'
    original.write_bytes(table(('r','prefix','file','t','H_final','candidate','arm','tau'),
                       [(r,p,b,t,15000,'RB1','B',0) for r,p,b,t in keys if (r,p) not in incomplete]))
    model=Corpus(rows,c.pools,c.key_order,c.boot,c.analysis,c.plan,original,f/'out')
    sim=PreparedReceipts(f/'pass',rows)
    outcome=run_science(sim,model,pack=False)
    need(sim.phases==[('G0',15,832),('G2a',15,832)],'STOP_DAG_ORDER')
    receipt=sim.state/'ANALYSIS_COMPLETE.json'
    proof=digest(receipt);result=digest(sim.state/'ANALYSIS.json')
    repeated=run_science(sim,model,pack=False)
    need(repeated==outcome and proof==digest(receipt) and result==digest(sim.state/'ANALYSIS.json'),'STOP_ANALYSIS_RECOMMITTED')
    broken=PreparedReceipts(f/'fail',rows,fail_g0=True)
    try:run_science(broken,model,pack=False)
    except ValueError as e:
        need(str(e).startswith('STOP_SECTION7_G0_TAU_79872_MISMATCH'),'STOP_DAG_GATE_CAUSE',str(e))
        reason=str(e)
    else:raise RuntimeError('STOP_G0_GATE_DID_NOT_BLOCK')
    need(broken.phases==[('G0',15,832)] and not (broken.state/'ANALYSIS_INTENT.json').exists(),'STOP_STAGE_STARTED_BEFORE_GATE')
    need(extend_needed(({'G0':{1:None},'G2a':{1:0}},{'G0':{},'G2a':{}},{'G0':{1:1},'G2a':{1:1}},[1])),
         'STOP_FROZEN_H20_DECISION')
    immutable(HERE/'PRODUCTION_FULL_DAG_AUDIT.json',dict(status='PASS',mode='1,664 synthetic cells through actual production stage gates',
        positive_stages=[list(x) for x in sim.phases[:2]],g0_exact_guard_count=79872,
        bad_g0_reason=reason,negative_stages=[list(x) for x in broken.phases],g2_not_dispatched_on_mismatch=True,
        analysis_receipt_unchanged_on_repeat=proof,analysis_output_sha256_unchanged_on_repeat=result,
        h20_branch_condition_verified=True,h20_actual_common_receipt_test='PRODUCTION_PUBLIC_WINDOWS_AUDIT.json',
        synthetic_full_h20_raw_replay=False,no_full_science_started=True))
if __name__=='__main__':main()
