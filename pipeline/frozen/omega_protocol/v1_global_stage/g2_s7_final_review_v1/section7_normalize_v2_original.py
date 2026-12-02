"""Strict ingestion of frozen QBHLT receipt-bound tables. No decoder or CLI."""
from prelaunch_common import *
from collections import defaultdict
import io

ARMS=('G0','G2a')
H15=tuple(range(1000,15001,1000))
H20=tuple(range(1000,20001,1000))

def bit(row, name):
    value=row[name]
    check(value in ('0','1'),'STOP_INVALID_BINARY_FIELD '+name)
    return value=='1'

def roster(order):
    check(len(order)==len(set(order))==32,'STOP_BAD_PREFIX_ORDER')
    check(all(len(p)==3 and set(p)<=set('ACGT') for p in order),'STOP_BAD_PREFIX_TOKEN')
    return tuple((r,p,p+b,t) for r in range(1,65) for p in order for b in 'ATC' for t in range(1,14))

def input_csv(path,digest_expected):
    path=Path(path)
    with path.open('rb') as f:
        payload=f.read()
    check(hashlib.sha256(payload).hexdigest()==digest_expected,'STOP_RAW_RECEIPT_HASH '+str(path))
    return payload

def parse_csv(payload,required):
    stream=io.StringIO(payload.decode('utf-8-sig'),newline='')
    table=csv.DictReader(stream)
    check(table.fieldnames is not None and len(set(table.fieldnames))==len(table.fieldnames)
          and set(required)<=set(table.fieldnames),'STOP_SCHEMA '+str(required))
    for row in table:
        check(None not in row and all(x is not None for x in row.values()),'STOP_MALFORMED_CSV_ROW')
        yield row

def trace_prefix_bytes(data):
    """Compare original header and exact record bytes, preserving producer row order."""
    text=data.splitlines(keepends=True)
    check(len(text)>0,'STOP_NO_H20_TRACE_HEADER')
    all_rows=list(parse_csv(data,('folder_rsn',)))
    check(len(all_rows)==len(text)-1,'STOP_TRACE_MULTILINE_RECORD')
    return text[0]+b''.join(line for row,line in zip(all_rows,text[1:],strict=True) if int(row['folder_rsn'])<=15000)

def one_ceiling(records, component, encoding):
    result={}
    present={b for b in component if encoding[b[:3]]}
    for row in records:
        b=row['file']
        check(b in present and b not in result and row['prefix']==b[:3],'STOP_CEILING_KEY '+b)
        polar=bit(row,'BP_possible')
        check(row['target_count']=='288','STOP_CEILING_TARGET '+b)
        check(not polar or (row['recovered_count']=='288' and row['value_mismatch']=='0' and row['inconsistent']=='0'),
              'STOP_CEILING_EVIDENCE '+b)
        result[b]=int(polar)
    check(set(result)==present,'STOP_CEILING_COVERAGE')
    result.update({b:0 for b in component if not encoding[b[:3]]})
    return result

def one_trial(stage1, trace, component, encoding, ceiling, grid):
    present={b for b in component if encoding[b[:3]]}
    local={}
    for row in stage1:
        b=row['barcode']
        check(b in present and b not in local and row['prefix']==b[:3] and row['trial']=='1' and
              row['sampling_number']=='5000','STOP_STAGE1_KEY '+b)
        local[b]=bit(row,'success')
    check(set(local)==present,'STOP_STAGE1_COVERAGE')
    stage2={b:{} for b,value in local.items() if not value}
    for row in trace:
        b=row['barcode']; h=int(row['folder_rsn'])
        check(b in stage2 and row['trial']=='1' and h in grid and h not in stage2[b],
              'STOP_STAGE2_KEY_DUPLICATE_OR_WRONG_H '+str((b,h)))
        stage2[b][h]=bit(row,'fallback_success')
    for b,checkpoints in stage2.items():
        check(set(checkpoints)==set(grid),'STOP_STAGE2_CHECKPOINT_COVERAGE '+b)
    values={}
    for b in component:
        tau=None
        if local.get(b):
            tau=0
        elif b in stage2:
            tau=next((h//1000 for h in grid if stage2[b][h]),None)
        check(tau is None or ceiling[b]==1,'STOP_FINITE_TAU_ZERO_CEILING '+b)
        values[b]=tau
    return values

def ledger(entries, expected):
    expected=set(expected)
    out={}
    for k,tau in entries:
        check(k in expected and k not in out,'STOP_DUPLICATE_OR_FOREIGN_UNIT '+str(k))
        check(tau is None or (type(tau) is int and 0<=tau<=20),'STOP_INVALID_TAU '+str(k))
        out[k]=tau
    check(set(out)==set(expected),'STOP_FULL_UNIT_COVERAGE')
    return out

def historical_tau(input_rows, keys, arm, documented_missing=frozenset()):
    """Historical schema adapter. Only already documented failed keys can be projected."""
    check(arm in ('G0','G1') and (not documented_missing or arm=='G0'),'STOP_LEGACY_SCOPE')
    def pairs():
        for row in input_rows:
            check(row['H_final']=='15000' and ((arm=='G0' and row['candidate']=='RB1' and row['arm']=='B')
                 or (arm=='G1' and row['role']=='RB1_G1_B')),'STOP_LEGACY_IDENTITY')
            k=int(row['r']),row['prefix'],row['file'],int(row['t'])
            tok=row['tau']
            check(tok=='INF' or (tok.isascii() and tok.isdecimal() and int(tok)<=15),'STOP_LEGACY_TAU_TOKEN')
            yield k,None if tok=='INF' else int(tok)
        for k in sorted(documented_missing):yield k,None
    return ledger(pairs(),keys)

def guard_g0_tau(reference, replayed, keys):
    check(len(keys)==79872 and set(reference)==set(replayed)==set(keys),'STOP_G0_TAU_COVERAGE')
    first=next((k for k in keys if reference[k]!=replayed[k]),None)
    check(first is None,'STOP_SECTION7_G0_TAU_79872_MISMATCH '+str(first))

def normalize(physical_receipts, encoding, order, h_last, trusted_plan_hash, extension_receipt=None):
    """Caller supplies receipt records only after controller verifies provenance, plan and its gate."""
    check(h_last in (15,20),'STOP_HORIZON')
    check(set(encoding)==set(ARMS),'STOP_NORMALIZATION_ARMS')
    keys=roster(order)
    expected_slots={(r,p) for r,p,b,t in keys}
    for mask in encoding.values():
        check(set(mask)==expected_slots and all(type(v) is int and v in (0,1) for v in mask.values()),
              'STOP_ENCODING_MASK_COVERAGE')
    grid=H15 if h_last==15 else H20
    if h_last==20:
        check(extension_receipt is not None and extension_receipt.get('rule_trigger_verified') is True
              and extension_receipt.get('nested_rng_verified') is True
              and extension_receipt.get('plan_sha256')==trusted_plan_hash,'STOP_H20_EXTENSION_RECEIPT')
    else:
        check(extension_receipt is None,'STOP_UNEXPECTED_EXTENSION_RECEIPT')
    cell={}
    for rc in physical_receipts:
        k=rc['arm'],rc['family'],rc['trial']
        check(k not in cell and rc['status']=='COMPLETE' and rc['plan_sha256']==trusted_plan_hash,
              'STOP_CELL_RECEIPT_IDENTITY '+str(k))
        cell[k]=rc
    all_cells={(a,r,t) for a in ARMS for r in range(1,65) for t in range(1,14)}
    check(set(cell)==all_cells,'STOP_CELL_RECEIPT_COVERAGE')
    observations={}
    ceilings={}
    for arm in ARMS:
        obs=[]
        ceil={}
        for r in range(1,65):
            component=[p+b for p in order for b in 'ATC']
            mask={p:encoding[arm][r,p] for p in order}
            c0=cell[arm,r,1]
            f=c0['ceiling']
            ch=one_ceiling(parse_csv(input_csv(f['path'],f['sha256']),('file','prefix','BP_possible',
                 'recovered_count','target_count','inconsistent','value_mismatch')),component,mask)
            ceil.update({(r,b[:3],b):v for b,v in ch.items()})
            for t in range(1,14):
                rc=cell[arm,r,t]
                check(t==1 or 'ceiling' not in rc,'STOP_DUPLICATE_CEILING_RECEIPT')
                f=rc['stage1']
                s1=input_csv(f['path'],f['sha256'])
                f=rc['trace']
                raw=input_csv(f['path'],f['sha256'])
                if h_last==20:
                    f=rc['trace_H15']
                    old=input_csv(f['path'],f['sha256'])
                    check(trace_prefix_bytes(raw)==old,'STOP_H20_PREFIX_MISMATCH '+str((arm,r,t)))
                unit=one_trial(parse_csv(s1,('barcode','prefix','trial','sampling_number','success')),
                    parse_csv(raw,('barcode','trial','folder_rsn','fallback_success')),component,mask,ch,grid)
                obs.extend(((r,b[:3],b,t),v) for b,v in unit.items())
        observations[arm]=ledger(obs,keys)
        check(len(ceil)==6144,'STOP_GLOBAL_CEILING_COVERAGE')
        ceilings[arm]=ceil
    return observations,encoding,ceilings,keys
