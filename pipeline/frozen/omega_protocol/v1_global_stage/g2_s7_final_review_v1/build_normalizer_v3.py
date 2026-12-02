"""Create v3 from the exact preserved v2 bytes. No execution of experiment code."""
from scope import *
import difflib
old=OUT/'section7_normalize_v2_original.py'
info(old,'c7872aa5a8f49b7190909c840fce07dddbaa395617fc78c380bb61daff62c47b')
before=old.read_text(encoding='utf8')
after=before.replace('import io\n','import io\nfrom h20_common import common_tables, common_tau, verify_reads, sha as byte_sha\n',1)
left=after.index('def trace_prefix_bytes')
right=after.index('def one_ceiling',left)
after=after[:left]+after[right:]
position=after.index('def ledger')
extra='''def verify_h20_cell_receipt(rc, s1, raw, component, mask, ceilings):
    """Accept common H<=15,000 only after raw input, checkpoint and Tau audits."""
    f=rc['trace_H15']
    trace15=input_csv(f['path'],f['sha256'])
    f=rc['checkpoint_H15']
    checkpoint15=input_csv(f['path'],f['sha256'])
    f=rc['checkpoint_H20']
    checkpoint20=input_csv(f['path'],f['sha256'])
    reads15=rc['reads_H15']
    reads20=rc['reads_H20']
    cell=f"r{rc['family']:02d}_t{rc['trial']:02d}"
    check(all((r['arm'],r['logical_cell'],r['stage1_table']['sha256'])==(rc['arm'],cell,byte_sha(s1))
              for r in (reads15,reads20)), 'STOP_H20_READ_RECEIPT_BIND')
    local=tuple(parse_csv(s1,('barcode','prefix','trial','sampling_number','success')))
    present={b for b in component if mask[b[:3]]}
    failures={x['barcode'] for x in local if not bit(x,'success')}
    read_check=verify_reads(reads15,reads20,present,failures)
    table_check=common_tables(trace15,raw,checkpoint15,checkpoint20)
    def tau(data, grid):
        return one_trial(local,parse_csv(data,('barcode','trial','folder_rsn','fallback_success')),
                         component,mask,ceilings,grid)
    old=tau(trace15,H15)
    new=tau(raw,H20)
    audit=dict(**read_check,**table_check,tau_common_matches=common_tau(old,new),arm=rc['arm'],logical_cell=cell)
    return new,audit


'''
after=after[:position]+extra+after[position:]
old_block="""                if h_last==20:
                    f=rc['trace_H15']
                    old=input_csv(f['path'],f['sha256'])
                    check(trace_prefix_bytes(raw)==old,'STOP_H20_PREFIX_MISMATCH '+str((arm,r,t)))
                unit=one_trial(parse_csv(s1,('barcode','prefix','trial','sampling_number','success')),
                    parse_csv(raw,('barcode','trial','folder_rsn','fallback_success')),component,mask,ch,grid)
"""
new_block="""                if h_last==20:
                    unit,_audit=verify_h20_cell_receipt(rc,s1,raw,component,mask,ch)
                else:
                    unit=one_trial(parse_csv(s1,('barcode','prefix','trial','sampling_number','success')),
                        parse_csv(raw,('barcode','trial','folder_rsn','fallback_success')),component,mask,ch,grid)
"""
stop(after.count(old_block)==1,'STOP_NORMALIZER_PATCH_ANCHOR')
after=after.replace(old_block,new_block)
after=after.replace('    keys=roster(order)\n','    keys=roster(order)\n',1)
new=OUT/'section7_normalize_v3.py'
with new.open('x',encoding='utf8',newline='\n') as f:f.write(after)
diff=OUT/'NORMALIZER_V2_TO_V3.diff'
with diff.open('x',encoding='utf8',newline='\n') as f:
    f.writelines(difflib.unified_diff(before.splitlines(keepends=True),after.splitlines(keepends=True),
                                      fromfile=old.name,tofile=new.name))
compile(after,str(new),'exec')
