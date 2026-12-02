"""Windows delta test of production.run_science with synthetic results and existing public G0."""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
from unittest.mock import patch
import csv
import hashlib
import json
import subprocess
import sys

import production as p
import paired_audit as pair

B = 'ACAA'
FIRST = 'r01_t01'
U = ('barcode','prefix','sampling_number','trial','success','input_file')
CLUSTER = ('barcode','sampling_number','trial','total_reads','input_file','crc_pass_consensus_file','clusters_file')
TR = ('barcode','trial','folder_rsn','file_rows','folder_rows','equation_order','equations_used','fallback_success')
CP = ('barcode','trial','folder_rsn','file_rsn','folder_reads_used','total_rsn','file_success','fallback_attempted')
G0, G2 = ('G0/' + FIRST, 'G2a/' + FIRST)
HISTORICAL = {(21,'TCG'),(49,'GAG')}


def blob(header, rows):
    stream = StringIO()
    w = csv.writer(stream, lineterminator='\n')
    w.writerow(header)
    w.writerows(rows)
    return stream.getvalue().encode()


def file_hash(data):
    return hashlib.sha256(data).hexdigest()


def create_phase(root, cell, h):
    uid = cell['key'].rsplit('/',1)[1]
    tags = cell['barcode_order']
    fallback = cell['family']==1 and cell['trial']==1
    grid = range(1000,1000*h+1,1000)
    files = {
        uid+'.csv': blob(TR,[(B,1,n,'1','1297','1 1297',2,1) for n in grid] if fallback else []),
        'fallback/fallback_per_trial.csv': blob(CP,[(B,1,n,5000,n,5000+n,0,1) for n in grid] if fallback else []),
    }
    hashes = {}
    if h==15:
        files.update({
            'local/decode_results_all.csv': blob(U,[(b,b[:3],5000,1,0 if fallback and b==B else 1,
                                                       f'{cell["key"]}/consensus/{b}') for b in tags]),
            'clustered/summary_all.csv': blob(CLUSTER,[(b,5000,1,5000,*(f'{cell["key"]}/{b}/{i}' for i in range(3)))
                                                            for b in tags]),
        })
        for b in tags:
            tag=f'{b}/sampling_5000/sample_001'
            # These stand in for hashes already verified by Scheduler. Public G0 below uses real receipts.
            hashes[f'samples/{tag}.txt']=file_hash(f'raw-{b}'.encode())
            hashes[f'clustered/{tag}_crc_passed_consensus.txt']=file_hash(f'consensus-{b}'.encode())
        if cell['trial']==1:
            files['ceiling/ceiling.csv']=blob(
                ('file','prefix','BP_possible','target_count','recovered_count','inconsistent','value_mismatch'),
                [(b,b[:3],1,288,288,0,0) for b in tags])
    for name, data in files.items():
        target=root/name
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(data)
        hashes[name]=file_hash(data)
    return {'files':hashes,'synthetic':True}


class Prepared:
    def __init__(self, base, state, all_cells, receipts, mutation=None):
        self.out=base
        self.state=state
        self.cells=all_cells
        self.shared=receipts
        self.mutation=mutation
        self.guard=SimpleNamespace(retained_total=0,retained={},check_volume=lambda **kw:500_000_000_000)
        self.result={}
        self.override={}
        self.phases=[]

    def outputs(self, cell, h):
        key=h,cell['key']
        return self.override.get(key,self.out/f'H{h}'/cell['key'])

    def restore(self, rows):
        p.need(rows==self.cells,'STOP_SYNTHETIC_SCOPE')

    def run_phase(self, cells, h, **opts):
        self.phases.append((h,cells[0]['arm'],len(cells)))
        records=[]
        for cell in cells:
            key=h,cell['key']
            r=self.shared[key]
            if self.mutation and key==self.mutation[:2]:
                r=self.mutate(cell,h,r,*self.mutation[2:])
                if r is None:
                    # Return a valid-looking phase row while withholding the authenticated selected work.
                    records.append(self.shared[key])
                    continue
            self.result[key]=r
            records.append(r)
        return records

    def mutate(self, cell, h, record, relative, old, new):
        if relative=='missing':
            return None
        changes=deepcopy(record)
        if relative.endswith('.txt'):
            changes['files'][relative]='9'*64
            return changes
        from shutil import copytree
        oldroot=self.outputs(cell,h)
        root=self.state/'modified'/f'H{h}'/cell['key']
        if not root.exists():
            copytree(oldroot,root)
            target=root/relative
            data=target.read_bytes()
            p.need(data.count(old)==1,'STOP_TEST_MUTATION_CARDINALITY',(relative,old))
            target.write_bytes(data.replace(old,new,1))
        changes['files'][relative]=p.digest(root/relative)
        self.override[h,cell['key']]=root
        return changes


def scope(cases, name, engine, corpus, counts, expected=None, *, extension=False):
    begin=len(counts)
    try:
        if extension:
            with patch.object(p,'extend_needed',return_value=True):
                result=p.run_science(engine,corpus,pack=False)
        else:
            result=p.run_science(engine,corpus,pack=False)
    except pair.PairMismatch as error:
        evidence=error.evidence
        p.need(expected==evidence['reason'],'STOP_TEST_EXPECTED_PAIR_FAILURE',(name,expected,evidence))
        found=list((engine.state/'phase').glob('PAIRING_FAILURE*.json'))
        p.need(len(found)==1 and p.read(found[0])['key']==json.loads(json.dumps(evidence['key'])),
               'STOP_TEST_MISSING_PAIR_FAILURE_RECEIPT',name)
        p.need(len(counts)==begin and not (engine.state/'ANALYSIS_INTENT.json').exists()
               and not (engine.state/'ANALYSIS.json').exists(),'STOP_TEST_ANALYSIS_CALLED_ON_FAILURE',name)
        cases[name]={'status':'PASS','fault':evidence,'failure_receipt_sha256':p.digest(found[0]),
                     'analysis_calls':0,'analysis_intent':False,'analysis_result':False}
        return
    p.need(expected is None,'STOP_TEST_EXPECTED_FAILURE',name)
    receipt=p.read(engine.state/'phase'/'PAIRING_H15.json')
    p.need(len(counts)==begin+1 and counts[-1] is True and len(receipt['pairs'])==832
           and receipt['stage1_units_per_arm']==79794 and result['analysis_once'],'STOP_TEST_SUCCESS_BINDING',name)
    latch=p.read(engine.state/'ANALYSIS_INTENT.json')
    p.need(latch['paired_audit']['15']==p.digest(engine.state/'phase'/'PAIRING_H15.json'),
           'STOP_TEST_PAIR_PROOF_LATCH')
    cases[name]={'status':'PASS','analysis_calls':1,'passed_argument':counts[-1],
                 'pairs':len(receipt['pairs']),'stage1_physical_per_arm':receipt['stage1_units_per_arm'],
                 'logical_units_per_arm': receipt['logical_units_per_arm'],
                 'global_differences':receipt['global_row_difference_count'],
                 'proof_sha256':latch['paired_audit']['15']}


def public_receipts(c):
    v1=p.G/'g2_s7_production_v1'
    board=v1/'fixtures/native'
    scope_to_receipt={}
    paired={}
    row=next(x for x in c.rows if x['key']=='G0/r02_t01')
    for h in (15,20):
        root=board/'out'/f'H{h}'/'G0/r02_t01'
        at=board/'control/tasks'/f'H{h}'/'G0/r02_t01/a0001/COMMITTED.json'
        anchor=board/'control/anchors'/f'H{h}'/'G0_r02_t01.json'
        rc=p.read(p.bind(at,p.read(anchor)['sha256']))
        scope_to_receipt[h]=root,rc
    r,rc=scope_to_receipt[15]
    s=pair.stage1([r,r],[rc,rc],row['barcode_order'],(2,1))
    for h,(root,proof) in scope_to_receipt.items():
        count,delta,local_delta=pair.checkpoints([root,root],[proof,proof],s,row,h,(2,1))
        p.need(not delta and local_delta==0 and count>0,'STOP_PUBLIC_CHECKPOINT_PROJECTION')
        paired[str(h)]={'paired_self_control':count,'source_anchor':p.digest(
            board/'control/anchors'/f'H{h}'/'G0_r02_t01.json')}
    return paired


def boot_and_import(root,c):
    meta=p.read(p.bind(p.P/'TUNING_BOOTSTRAP_INDICES.json',p.BOOT_META_SHA))
    assert p.bootstrap_order(meta,c.rows)==c.key_order
    wrong=deepcopy(meta)
    wrong['prefix_order'][0],wrong['prefix_order'][1]=wrong['prefix_order'][1],wrong['prefix_order'][0]
    bad=root/'modified_bootstrap.json';bad.write_text(json.dumps(wrong),encoding='utf8')
    for action,expected in ((lambda:p.bootstrap_order(wrong,c.rows),'STOP_BOOTSTRAP_PREFIX_ORDER'),
                            (lambda:p.bind(bad,p.BOOT_META_SHA),'STOP_FROZEN_INPUT_HASH')):
        try:action()
        except RuntimeError as e:p.need(str(e).startswith(expected),'STOP_TEST_BOOTSTRAP_FAULT',e)
        else:raise RuntimeError('STOP_TEST_BOOTSTRAP_ACCEPTED')
    # A same-name file earlier on sys.path is never executed. A preloaded shadow is explicitly rejected.
    fake=root/'shadow';fake.mkdir()
    (fake/'h20_common.py').write_text("raise SystemExit('WRONG_MODULE_EXECUTED')",encoding='utf8')
    script="import sys; sys.path.insert(0,sys.argv[1]); import production; print(production.VERIFIED_IMPORTS['h20_common'][0].__file__)"
    result=subprocess.run([sys.executable,'-B','-X','utf8','-c',script,str(fake)],cwd=p.HERE,capture_output=True,text=True,encoding='utf8')
    p.need(result.returncode==0 and Path(result.stdout.strip())==p.FINAL/'h20_common.py','STOP_TEST_WRONG_IMPORT',result.stderr)
    impostor=ModuleType('h20_common');impostor.__file__=str(fake/'h20_common.py')
    with patch.dict(sys.modules,{'h20_common':impostor}):
        try:p.runtime_dependencies()
        except RuntimeError as e:
            p.need(str(e).startswith('STOP_IMPORT_PATH'),'STOP_TEST_SHADOW_REJECTION',e)
            rejected=str(e)
        else:raise RuntimeError('STOP_TEST_SHADOW_ACCEPTED')
    return {'bootstrap':{'status':'PASS','metadata_sha256':p.digest(p.P/'TUNING_BOOTSTRAP_INDICES.json'),
                         'index_sha256':meta['sha256'],'matched_command_prefix_orders':1664,
                         'metadata_hash_mutation_blocked':True,'prefix_reorder_blocked':True},
            'imports':{'status':'PASS','shadow_file_not_executed':True,'preloaded_path_rejection':rejected,
                       'modules':{name:{'path':m.__file__,'sha256':sha} for name,(m,sha) in p.VERIFIED_IMPORTS.items()}}}


def main():
    c=p.production_inputs(full_hash=False)
    rows=sorted(c.rows,key=lambda x:(x['arm'],x['family'],x['trial']))
    final=p.HERE/'PAIRING_DELTA_REGRESSION.json'
    with TemporaryDirectory(prefix='pair_delta_',dir=p.HERE) as temp:
        root=Path(temp)
        base=root/'paper'
        shared={(15,cell['key']):create_phase(base/'H15'/cell['key'],cell,15) for cell in rows}
        shared.update({(20,cell['key']):create_phase(base/'H20'/cell['key'],cell,20) for cell in rows})
        baseline=root/'synthetic_g0_tau.csv'
        baseline.write_bytes(blob(('r','prefix','file','t','H_final','candidate','arm','tau'),
            [(r,prefix,b,t,15000,'RB1','B',int(r==1 and b==B and t==1))
             for r,prefix,b,t in p.roster(c.key_order) if (r,prefix) not in HISTORICAL]))
        c=replace(c,historical_tau=baseline,output=base)
        count=[]
        original=p.load_analysis
        def counter(corpus):
            actual=original(corpus)
            def analyze(*args):
                count.append(args[7])
                return actual.analyze(*args)
            return SimpleNamespace(analyze=analyze)
        cases={}
        with patch.object(p,'load_analysis',counter):
            def go(name,mut=None,expected=None,ext=False):
                make=Prepared(base,root/name,rows,shared,mut)
                scope(cases,name,make,c,count,expected,extension=ext)
            go('all_pairs_and_allowed_path_columns')
            go('stage1_one_unit',(15,G2,'local/decode_results_all.csv',b'ACAA,ACA,5000,1,0,',b'ACAA,ACA,5000,1,1,'),'STAGE1_FIELD')
            tag=B+'/sampling_5000/sample_001'
            go('raw_read_hash',(15,G2,'samples/'+tag+'.txt',None,None),'RAW_READ_HASH')
            go('crc_consensus_hash',(15,G2,'clustered/'+tag+'_crc_passed_consensus.txt',None,None),'CONSENSUS_HASH')
            go('stage1_adopted_rows',(15,G2,FIRST+'.csv',
                b'ACAA,1,1000,1,1297,1 1297,2,1',b'ACAA,1,1000,2,1297,2 1297,2,1'),'CHECKPOINT_STAGE1_ROWS')
            go('actual_read_count',(15,G2,'fallback/fallback_per_trial.csv',
                b'ACAA,1,1000,5000,1000,6000,0,1',b'ACAA,1,1000,5000,999,5999,0,1'),'CHECKPOINT_READ_COUNT')
            go('missing_pair_receipt',(15,G2,'missing',None,None),'RECEIPT_COVERAGE')
            a=b'ACAA,5000,1,5000,G2a/r01_t01/ACAA/0,G2a/r01_t01/ACAA/1,G2a/r01_t01/ACAA/2\n'
            go('duplicate_paired_unit',(15,G2,'clustered/summary_all.csv',a,a+a),'DUPLICATE_KEY')
            go('global_adopted_rows_only',(15,G2,FIRST+'.csv',
                b'ACAA,1,1000,1,1297,1 1297,2,1',b'ACAA,1,1000,1,1298,1 1298,2,1'))
            p.need(cases['global_adopted_rows_only']['global_differences']==1,'STOP_TEST_GLOBAL_DIAGNOSTIC')
            go('h20_required_pairing',(20,G2,'fallback/fallback_per_trial.csv',
                b'ACAA,1,16000,5000,16000,21000,0,1',b'ACAA,1,16000,5000,15999,20999,0,1'),
                'CHECKPOINT_READ_COUNT',ext=True)
        # Duplicated cell definition is checked by the same required gate before any analysis can start.
        duplicated=rows.copy();duplicated[-1]=rows[-2]
        try:pair.audit(Prepared(base,root/'duplicate-cell',rows,shared),c,duplicated,15)
        except pair.PairMismatch as e:p.need(e.evidence['reason']=='DUPLICATE_KEY','STOP_TEST_DUPLICATE_CELL')
        else:raise RuntimeError('STOP_TEST_DUPLICATE_CELL_ACCEPTED')
        checks=boot_and_import(root,c)
        report={'status':'PASS','scope':'Windows production run_science + synthetic verified-receipt seam, no native full TUNING or HELDOUT',
                'cases':cases,'checks':checks,'public_G0_same_arm_positive_control':public_receipts(c),
                'duplicate_cell_binding_rejected':True,'documents_fail_78_INF_checked_in_both_arms':True,
                'h20_test':'Expansion decision forced in fixture; real H20 gate rejects mutated 16,000 Read counter. Existing public H20 covers actual table schema.'}
        p.immutable(final,report)
    print(final)


if __name__=='__main__':
    main()

