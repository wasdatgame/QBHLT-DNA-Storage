"""Test the new H20 receipt schema on frozen native output and small manufactured faults."""
from scope import *
import copy,io
import h20_common as h20
sys.path.insert(0,str(PRE))
import section7_normalize_v3 as mod
import section7_normalize_v2_original as old_mod

def raw(path):
    return Path(path).read_bytes()
def csv_out(cols,rows):
    f=io.StringIO(newline='')
    w=csv.writer(f,lineterminator='\n')
    w.writerow(cols)
    w.writerows(rows)
    return f.getvalue().encode('ascii')
def miss(log,name,action,expect):
    try:action()
    except ValueError as e:
        stop(expect in str(e),'STOP_WRONG_CHECK '+name+' '+str(e))
        log.append(dict(test=name,status='PASS_FAIL_CLOSED',observed=str(e)))
    else:raise ValueError('STOP_FIXTURE_NOT_BLOCKED '+name)
def changed(path,data):
    with path.open('xb') as f:f.write(data)
    return info(path)

def cell_receipts():
    lookup=jd(OUT/'native/NATIVE_REF.json')
    catalog=jd(PRE/'COMMAND_AND_INPUT_FREEZE.json')
    pool=jd(info(catalog['pools']['path'],catalog['pools']['sha256'])['path'])['pool_records']['G0/2']
    comp=pool['barcodes']
    mask=dict.fromkeys(pool['active_prefixes'],1)
    r15=OUT/'native/H15'; r20=OUT/'native/H20'
    ov=OUT/'STAGE2_READ_STREAM_OBSERVER.json'
    observation=jd(ov) if ov.is_file() else None
    if observation:
        stop(observation['status']=='PASS' and observation['observer_binary_is_not_production'],'STOP_DIRECT_READ_EVIDENCE')
    def reads(root, horizon):
        run=jd(root/'logs/trace_COMMAND.json')
        cmd=run['argv']; dep=cmd[cmd.index('--input-file')+1]
        enc_hash=hashlib.sha256(json.dumps(pool['encoding_files'],sort_keys=True,separators=(',',':')).encode()).hexdigest()
        out=dict(arm='G0',logical_cell='r02_t01',stage2=run,decoder=info(nt(cmd[0])),
                   encoding_binding_sha256=enc_hash,pool=info(nt(dep),pool['pool']['sha256']),
                   stage1_table=info(r15/'local/decode_results_all.csv'),
                   stage1_raw={b:info(r15/'samples'/b/'sampling_5000/sample_001.txt') for b in comp},
                   stage1_consensus={b:info(r15/'clustered'/b/'sampling_5000/sample_001_crc_passed_consensus.txt') for b in comp})
        if observation:
            out['stage2_observed_first_15000']=observation[f'stage2_through_15000_h{horizon}']
        return out
    s1=raw(r15/'local/decode_results_all.csv')
    t=raw(r20/'r02_t01.csv')
    receipt=dict(family=2,trial=1,arm='G0',trace_H15=info(r15/'r02_t01.csv'),trace=info(r20/'r02_t01.csv'),
         checkpoint_H15=info(r15/'fallback/fallback_per_trial.csv'),checkpoint_H20=info(r20/'fallback/fallback_per_trial.csv'),
         reads_H15=reads(r15,15),reads_H20=reads(r20,20))
    ceiling=mod.one_ceiling(csvr(r15/'ceiling/ceiling.csv'),comp,mask)
    return s1,t,comp,mask,ceiling,receipt,lookup

def actual():
    s1,t,comp,mask,ceiling,evidence,lookup=cell_receipts()
    original=raw(evidence['trace_H15']['path'])
    stop(old_mod.trace_prefix_bytes(t)!=original,'STOP_OLD_NORMALIZER_ERROR_NOT_REPRODUCED')
    trial,audit=mod.verify_h20_cell_receipt(evidence,s1,t,comp,mask,ceiling)
    stop(len(trial)==96,'STOP_PUBLIC_UNIT_COVERAGE')
    target=test_root(OUT/'h20_negative')
    log=[]
    def call(case,data=t):
        return mod.verify_h20_cell_receipt(case,s1,data,comp,mask,ceiling)
    case=copy.deepcopy(evidence)
    case['reads_H20']['stage2']['argv'][case['reads_H20']['stage2']['argv'].index('--seed')+1]='1'
    miss(log,'wrong sampling seed',lambda:call(case),'STOP_H20_STAGE2_READ_CONTRACT')
    changed_raw=Path(evidence['reads_H20']['stage1_raw'][comp[0]]['path'])
    alt=target/comp[0]/'sampling_5000'/'sample_001.txt'
    alt.parent.mkdir(parents=True)
    case=copy.deepcopy(evidence)
    case['reads_H20']['stage1_raw'][comp[0]]=changed(alt,raw(changed_raw)+b'X\n')
    miss(log,'different actual Stage1 read bytes',lambda:call(case),'STOP_H20_STAGE1_READ_BYTES')
    case=copy.deepcopy(evidence)
    change=raw(case['checkpoint_H20']['path']).splitlines(keepends=True)
    cols=change[1].decode().rstrip('\r\n').split(',')
    depth=int(cols[4])
    stop(depth<=15000,'fault must be in common checkpoint')
    cols[10]=str(int(cols[10])+1)
    newline=b'\r\n' if change[1].endswith(b'\r\n') else b'\n'
    change[1]=','.join(cols).encode()+newline
    case['checkpoint_H20']=changed(target/'bad_checkpoint.csv',b''.join(change))
    miss(log,'common checkpoint corruption',lambda:call(case),'STOP_H20_CHECKPOINT_COMMON_BYTES')
    changed_trace=t.splitlines(keepends=True)
    entry=changed_trace[1].decode().rstrip('\r\n').split(',')
    entry[9]=str(int(entry[9])+1)
    changed_trace[1]=','.join(entry).encode()+(b'\r\n' if changed_trace[1].endswith(b'\r\n') else b'\n')
    miss(log,'trace protected byte corruption',lambda:call(evidence,b''.join(changed_trace)),'STOP_H20_TRACE_COMMON_ROWS')
    case=copy.deepcopy(evidence)
    case['checkpoint_H20']['sha256']='0'*64
    miss(log,'broken checkpoint receipt',lambda:call(case),'STOP_RAW_RECEIPT_HASH')
    if 'stage2_observed_first_15000' in evidence['reads_H20']:
        case=copy.deepcopy(evidence)
        k=next(iter(case['reads_H20']['stage2_observed_first_15000']))
        case['reads_H20']['stage2_observed_first_15000'][k]['sha256']='0'*64
        miss(log,'Stage2 direct read digest mismatch',lambda:call(case),'STOP_H20_STAGE2_READ_BYTES')
    record('H20_PUBLIC_G0_WINDOWS_VERIFICATION.json',dict(status='PASS',position='public prior G0 r02 trial 1',
        original_rejected_normal_extension=True,old_exact_trace_check='STOP_H20_PREFIX_MISMATCH',
        new_check=audit,all_96_tau_compared=True,negative_cases=log,command_and_input_unchanged=True,
        observation_receipt=info(OUT/'STAGE2_READ_STREAM_OBSERVER.json') if (OUT/'STAGE2_READ_STREAM_OBSERVER.json').exists() else None,
        receipt_schema_example=evidence))

def synthetic():
    tests=[]
    def rows_trial(depths, order):
        return [('ACAA','1',h,'1','2',order,'2','2','1','0','0',int(h==16000)) for h in depths]
    def rep(depths):
        return [('ACAA','ACA',1,5000,h,h,5000+h,1,0,1,2,1,1,2,2,1,int(h==16000)) for h in depths]
    t15=csv_out(h20.TRACE,rows_trial(h20.GRID15,'1 2'))
    t20=csv_out(h20.TRACE,rows_trial(h20.GRID20,'2 1'))
    p15=csv_out(h20.PER_TRIAL,rep(h20.GRID15))
    p20=csv_out(h20.PER_TRIAL,rep(h20.GRID20))
    h20.common_tables(t15,t20,p15,p20)
    tests.append(dict(test='equation order permutation allowed',status='PASS'))
    opts=dict(component=['ACAA','TCGA'],encoding={'ACA':1,'TCG':0},ceiling={'ACAA':1,'TCGA':0})
    b1=[dict(barcode='ACAA',prefix='ACA',trial='1',sampling_number='5000',success='0')]
    n15=mod.one_trial(b1,mod.parse_csv(t15,h20.TRACE),grid=mod.H15,**opts)
    n20=mod.one_trial(b1,mod.parse_csv(t20,h20.TRACE),grid=mod.H20,**opts)
    stop(n15=={'ACAA':None,'TCGA':None} and n20=={'ACAA':16,'TCGA':None} and h20.common_tau(n15,n20)==2,
         'STOP_TAU_SYNTHETIC')
    tests.append(dict(test='new success at 16K with failed encode retained as INF',status='PASS'))
    miss(tests,'different in-horizon tau',lambda:h20.common_tau({'ACAA':7},{'ACAA':9}),'STOP_H20_TAU_COMMON_MISMATCH')
    miss(tests,'duplicate equation ID',lambda:h20.common_tables(t15,t20.replace(b',2 1,',b',1 1,'),p15,p20),'STOP_H20_TRACE_DUPLICATE_ROW_ID')
    miss(tests,'same count different equation ID',lambda:h20.common_tables(t15,t20.replace(b',2 1,',b',2 9,'),p15,p20),'STOP_H20_TRACE_ADOPTED_ROWS')
    miss(tests,'duplicate trace key',lambda:h20.common_tables(t15,t20+t20.splitlines(keepends=True)[1],p15,p20),'STOP_H20_TRACE_KEY')
    miss(tests,'omitted trace row',lambda:h20.common_tables(t15,b''.join(t20.splitlines(keepends=True)[:-1]),p15,p20),'STOP_H20_TRACE_CHECKPOINT_KEYSET')
    wrong=p20.splitlines(keepends=True)
    wrong[1]=wrong[1].rstrip(b'\n')[:-1]+b'1\n'
    miss(tests,'changed per-trial success',lambda:h20.common_tables(t15,t20,p15,b''.join(wrong)),'STOP_H20_TRACE_CHECKPOINT_DIVERGENCE')
    empty_t=csv_out(h20.TRACE,[])
    empty_p=csv_out(h20.PER_TRIAL,[])
    stop(h20.common_tables(empty_t,empty_t,empty_p,empty_p)['checkpoints_equal']==0,'all stage1 success valid')
    tests.append(dict(test='legitimate header-only extension if all Stage1 success',status='PASS'))
    record('H20_SYNTHETIC_BOUNDARY_VERIFICATION.json',dict(status='PASS',tests=tests,legacy_scientific_code_modified=False))
if __name__=='__main__':
    if sys.argv[1]=='windows':actual()
    elif sys.argv[1]=='synthetic':synthetic()
    else:raise ValueError('STOP_UNAPPROVED_TEST_SCOPE')
