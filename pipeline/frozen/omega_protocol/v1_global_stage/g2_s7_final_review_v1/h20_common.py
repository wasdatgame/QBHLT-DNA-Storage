"""Verify the protected, common portion of H15/H20 before admitting extension data."""
from pathlib import Path
import csv,hashlib
from functools import lru_cache
import io

TRACE=('barcode','trial','folder_rsn','file_rows','folder_rows','equation_order','equations_used',
       'recovered_all_symbols','recovered_target_symbols','target_value_mismatches','inconsistent_equations','fallback_success')
PER_TRIAL=('barcode','prefix','local_block','file_rsn','folder_rsn','folder_reads_used','total_rsn','trial',
           'file_success','fallback_attempted','crc_pass_clusters','matched_file_rows','matched_folder_rows',
           'equations_used','recovered_all_symbols','recovered_target_symbols','fallback_success')
GRID15=tuple(range(1000,15001,1000))
GRID20=tuple(range(1000,20001,1000))

def require(ok,msg):
    if not ok:raise ValueError(msg)

def sha(data):return hashlib.sha256(data).hexdigest()

def bytes_from_receipt(item):
    data=Path(item['path']).read_bytes()
    require(sha(data)==item['sha256'],'STOP_H20_INPUT_HASH '+item['path'])
    return data

def hash_from_receipt(item):
    with Path(item['path']).open('rb') as f:
        actual=hashlib.file_digest(f,'sha256').hexdigest()
    require(actual==item['sha256'],'STOP_H20_READ_HASH '+item['path'])
    return actual

def hgrid(h):return GRID15 if h==15 else GRID20

def decode_table(blob, columns, h, suite):
    lines=blob.splitlines(keepends=True)
    require(lines and lines[0].rstrip(b'\r\n')==','.join(columns).encode('ascii'),'STOP_H20_'+suite+'_SCHEMA')
    reader=csv.reader(io.StringIO(blob.decode('ascii'),newline=''),strict=True)
    header=next(reader)
    require(tuple(header)==columns,'STOP_H20_'+suite+'_HEADER')
    indexed={}
    common=[]
    projected=[]
    if suite=='TRACE':
        omitted=columns.index('equation_order')
        indexes={x:i for i,x in enumerate(columns)}
    for i,row in enumerate(reader,1):
        key=(row[0],int(row[columns.index('trial')]),int(row[columns.index('folder_rsn')]))
        require(i==reader.line_num-1 and len(row)==len(columns) and key not in indexed and key[1]==1 and key[2] in hgrid(h),
                'STOP_H20_'+suite+'_KEY '+str(key))
        # These are frozen producer CSVs. Reject quoting/multiline rather than erasing raw-byte differences.
        physical=lines[i].rstrip(b'\r\n').split(b',')
        require(len(physical)==len(columns) and [part.decode('ascii') for part in physical]==row,
                'STOP_H20_'+suite+'_PHYSICAL_CSV '+str(key))
        if suite=='TRACE':
            order=ids(row[omitted],key)
            f_ids=ids(row[indexes['file_rows']],key)
            g_ids=ids(row[indexes['folder_rows']],key)
            require(not f_ids&g_ids and order==f_ids|g_ids and len(order)==int(row[indexes['equations_used']]),
                    'STOP_H20_TRACE_ADOPTED_ROWS '+str(key))
            if key[2]<=15000:
                ending=lines[i][len(lines[i].rstrip(b'\r\n')):]
                projected.append((key,b','.join(physical[:omitted]+physical[omitted+1:])+ending,order))
        else:
            if key[2]<=15000:common.append(lines[i])
        indexed[key]=row
    require(reader.line_num==len(lines),'STOP_H20_'+suite+'_RECORD_COUNT')
    return dict(records=indexed, common=lines[0]+b''.join(common), projected=projected)

@lru_cache(maxsize=24)
def _id_tuple(value):
    parts=value.split(' ') if value else []
    require(all(x.isascii() and x.isdecimal() and 1<=int(x)<=1500 for x in parts),'STOP_H20_TRACE_ROW_ID')
    return tuple(map(int,parts))

def ids(value,key):
    fields=_id_tuple(value)
    result=frozenset(fields)
    require(len(fields)==len(result),'STOP_H20_TRACE_DUPLICATE_ROW_ID '+str(key))
    return result

def execute_shape(invocation, h):
    argv=invocation['argv']
    require(isinstance(argv,list) and argv and Path(argv[0]).name=='qblt_fallback_stage2_trace.exe',
            'STOP_H20_DECODER_ID')
    grid=argv.index('--folder-rsns')
    target=list(map(str,hgrid(h)))
    require(argv[grid+1:grid+1+len(target)]==target,'STOP_H20_RUN_GRID')
    options=argv[:grid+1]+argv[grid+1+len(target):]
    for name in ('--input-file','--file-decode-results','--file-clustered-root','--encoded-root','--output-dir',
                 '--seed','--bias-seed','--sub-rate','--ins-rate','--del-rate'):
        require(options.count(name)==1,'STOP_H20_RUN_PARAMETER '+name)
    output=options.index('--output-dir')+1
    options=options[:output]+['<phase-output>']+options[output+1:]
    # Stage2 dependencies are the same physical files. The producer uses the ledger's frozen environment
    # and a fresh output path. Only max-horizon, trace location and temporary paths are operational deltas.
    env=dict(invocation['environment'])
    require(env.get('MAX_FOLDER_RSN')==str(h*1000) and env.get('OMEGA_MAX_FOLDER_RSN')==str(h*1000),
            'STOP_H20_RUN_ENV_HORIZON')
    for name in ('TEMP','TMP','TMPDIR','MAX_FOLDER_RSN','OMEGA_MAX_FOLDER_RSN','OMEGA_STAGE2_TRACE_PATH'):
        require(name in env,'STOP_H20_RUN_ENV_KEY '+name)
        del env[name]
    return options,env

def windows_path(value):
    if value.startswith('/cygdrive/'):
        return Path(value[10].upper()+':'+value[11:])
    return Path(value)


def verify_receipt_paths(reads, labels):
    argv=reads['stage2']['argv']
    def option(flag):
        return windows_path(argv[argv.index(flag)+1])
    require(windows_path(argv[0])==Path(reads['decoder']['path']) and
            option('--input-file')==Path(reads['pool']['path']) and
            option('--file-decode-results')==Path(reads['stage1_table']['path']),
            'STOP_H20_INVOCATION_INPUT_PATH')
    expected=option('--file-clustered-root')
    require(all(Path(reads['stage1_consensus'][b]['path'])==expected/b/'sampling_5000'/'sample_001_crc_passed_consensus.txt'
                for b in labels),'STOP_H20_CONSENSUS_PATH')
    require(all(Path(reads['stage1_raw'][b]['path']).parts[-3:]==(b,'sampling_5000','sample_001.txt')
                for b in labels),'STOP_H20_STAGE1_PATH')


def verify_reads(reads15,reads20,present,failures):
    require(reads15['arm']==reads20['arm'] and reads15['logical_cell']==reads20['logical_cell'],'STOP_H20_READ_CELL_ID')
    verified={}
    def bound(item):
        key=Path(item['path'])
        if key not in verified:
            verified[key]=hash_from_receipt(item)
        require(verified[key]==item['sha256'],'STOP_H20_REPEATED_RECEIPT_HASH')
        return verified[key]
    require(bound(reads15['decoder'])==bound(reads20['decoder']),'STOP_H20_DECODER_HASH')
    for field,label in (('stage1_raw','STAGE1_READ'),('stage1_consensus','STAGE1_CONSENSUS')):
        a,b=(r[field] for r in (reads15,reads20))
        require(set(a)==set(b)==set(present),'STOP_H20_'+label+'_COVERAGE')
        for k in present:
            require(bound(a[k])==bound(b[k]),'STOP_H20_'+label+'_BYTES '+k)
    a=reads15['stage2'];b=reads20['stage2']
    require(execute_shape(a,15)==execute_shape(b,20),'STOP_H20_STAGE2_READ_CONTRACT')
    require(reads15['encoding_binding_sha256']==reads20['encoding_binding_sha256'] and
            len(bytes.fromhex(reads15['encoding_binding_sha256']))==32,'STOP_H20_ENCODING_BINDING')
    for field in ('pool','stage1_table'):
        require(bound(reads15[field])==bound(reads20[field]),'STOP_H20_READ_INPUT_'+field)
    for item in (reads15,reads20):verify_receipt_paths(item,present)
    # Optional direct receipts come from the explicitly isolated Windows stream observer.
    # The frozen production binary does not serialize these intermediate strings.
    observed15=reads15.get('stage2_observed_first_15000')
    observed20=reads20.get('stage2_observed_first_15000')
    require((observed15 is None)==(observed20 is None),'STOP_H20_READ_OBSERVER_PARTIAL')
    if observed15 is not None:
        require(set(observed15)==set(observed20)==set(failures),'STOP_H20_READ_OBSERVER_COVERAGE')
        require(all(observed15[k]==observed20[k] and observed15[k]['read_count']==15000
                    and len(bytes.fromhex(observed15[k]['sha256']))==32 for k in failures),
                'STOP_H20_STAGE2_READ_BYTES')
    return dict(stage1_read_files=len(present),stage1_consensus_files=len(present),
                native_stage2_stream_serialized=False,
                stage2_read_identity=('ISOLATED_NATIVE_SOURCE_OBSERVER_BYTE_DIGEST'
                       if observed15 is not None else 'DETERMINISTIC_INPUT_AND_RNG_CONTRACT_PLUS_CHECKPOINTS'),
                stage2_direct_observed_file_count=0 if observed15 is None else len(observed15))

def cross_validate(trace,report):
    require(set(trace)==set(report),'STOP_H20_TRACE_CHECKPOINT_KEYSET')
    check_columns=('equations_used','recovered_all_symbols','recovered_target_symbols','fallback_success')
    a=[TRACE.index(k) for k in check_columns]
    b=[PER_TRIAL.index(k) for k in check_columns]
    for key in trace:
        require([trace[key][i] for i in a]==[report[key][i] for i in b],
                'STOP_H20_TRACE_CHECKPOINT_DIVERGENCE '+str(key))

def common_tables(trace15,trace20,check15,check20):
    old=decode_table(trace15,TRACE,15,'TRACE')
    new=decode_table(trace20,TRACE,20,'TRACE')
    co=decode_table(check15,PER_TRIAL,15,'CHECKPOINT')
    cn=decode_table(check20,PER_TRIAL,20,'CHECKPOINT')
    cross_validate(old['records'],co['records'])
    cross_validate(new['records'],cn['records'])
    require(co['common']==check15==cn['common'],'STOP_H20_CHECKPOINT_COMMON_BYTES')
    require(old['projected']==new['projected'],'STOP_H20_TRACE_COMMON_ROWS')
    require(trace15.splitlines(keepends=True)[0]==trace20.splitlines(keepends=True)[0],
            'STOP_H20_TRACE_HEADER_BYTES')
    return dict(checkpoints_equal=len(old['records']),protected_trace_rows_equal=len(old['projected']),
                strict_checkpoint_common_sha256=sha(check15),equation_order_normalization='Only permutation within identical unique equation ID set')

def common_tau(t15,t20):
    require(set(t15)==set(t20) and t15=={k:(v if v is not None and v<=15 else None) for k,v in t20.items()},
            'STOP_H20_TAU_COMMON_MISMATCH')
    return len(t15)
