"""Two keys with prior G0/G2a global encoding failure. Encoder only, no synthetic padding."""
from encoding_only import *
from collections import defaultdict

def main():
    mode=read(OUT/'G2A_ENCODING_INDEX.json')
    check(mode['new_success']==1758,'STOP_MAIN_ENCODER_INCOMPLETE')
    hand=read(P/'G2_SECTION7_PREPARATION_HANDOFF.json')['p0_source_disposition_update']
    info(hand['path'],hand['sha256'])
    auth=read(hand['path'])['pairs']
    store=OUT/'known_failed_pair_encodes'
    store.mkdir()
    tree=tree_module()
    report=[]
    from threading import Event
    info(EXE,'c45e9c80eb74eed36e681d77e7e921f2eaf68faf48e7a1cfda04da33e94ef755')
    info(PMF,'4dbe275d2946e80cbfdc63dda622c5e207519213c93c2e105522c111dd4a95ef')
    info(CDF,'46a9666f5c17818ca1b5293b24c9143bf700b20978bf025d6eb975be55340f66')
    sheet={(int(x['r']),x['prefix']):x for x in rows(P/'TUNING_QUAD_BLOCK_PLAN_2048.csv')}
    for entry in auth:
        r,p=entry['r'],entry['prefix']; key=(r,p)
        check(key in PARTIAL,'STOP_OUTSIDE_TWO_FAILED_PAIRS')
        cwd=store/f'r{r:02d}_{p}'; cwd.mkdir()
        invocation=entry['original_invocation']
        receipt=entry['original_complete']
        info(invocation['path'],invocation['sha256'])
        info(receipt['path'],receipt['sha256'])
        old=Path(invocation['path']).with_name('CONFIG.json')
        info(old,read(receipt['path'])['output_hashes'][r'native\CONFIG.json'])
        for f in entry['source_bindings']:
            proof=f['original'];info(proof['path'],proof['sha256'])
        args=entry['argv']
        c=read(old)['config']
        check(opt(args,'--seed')==sheet[key]['local_seed'] and opt(args,'--gseed')==sheet[key]['global_seed'],
              'STOP_TWO_PAIR_SEED_BINDING')
        c.update(GLOBAL_POLICY='G2a',global_policy='G2a',global_tuple_id='G2a',
                 global_pmf_path=str(PMF),global_pmf_sha256=digest(PMF),execution_id='SECTION7_G2A_ENCODING_ONLY')
        env={k:str(v) for k,v in c.items() if k.isupper()}
        env.update({'OMEGA_'+k:str(v) for k,v in c.items()})
        env.update(GLOBAL_STAGE_PMF=pos(PMF),GLOBAL_POLICY='G2a',
                   PREREQ_LOCAL_PMF=pos(LOCAL),PREREQ_DIAGNOSTIC=pos(cwd/'diagnostic.csv'),
                   BIAS_SEED=str(c['bias_seed']),SAMPLING_SEED=str(c['sampling_seed']),WORKERS='1',
                   OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',TEMP=str(cwd),TMP=str(cwd),
                   TMPDIR=pos(cwd),LC_ALL='C.UTF-8',LANG='C.UTF-8')
        code=invoke(tree,EXE,args[1:],cwd,env,'encode',Event())
        line=FATAL.search((cwd/'encode.stderr').read_text(encoding='utf8',errors='replace'))
        prior={21:200,49:90}
        check(code==1 and line and int(line[1])==prior[r],'STOP_PREVIOUSLY_FAILED_POOL_CASE_CHANGED '+str(key))
        part=entry['partial_G0_only_for_local_identity_comparison']
        for ev in part:info(ev['path'],ev['sha256'])
        hname='H_pending.txt'
        oname='encoded_oligos.pending.txt'
        h0,o0=(Path(v['path']) for v in part)
        h,o=cwd/hname,cwd/oname
        def local_edges(fp):
            return b''.join(ln for ln in fp.read_bytes().splitlines(keepends=True) if int(ln.split()[0])<=1296)
        def local_nt(fp):
            return b''.join(fp.read_bytes().splitlines(keepends=True)[:1296])
        check(local_edges(h)==local_edges(h0) and local_nt(o)==local_nt(o0)
              and len(o.read_bytes().splitlines())==1296+prior[r],'STOP_TWO_PAIR_LOCAL_IDENTITY '+str(key))
        expected=len(o.read_bytes().splitlines())
        check(not (cwd/'encoded_oligos.txt').exists(),'STOP_INVALID_PARTIAL_COMPLETION')
        fp=[info(f) for f in sorted(cwd.iterdir()) if f.is_file()]
        report.append(dict(r=r,prefix=p,status='GLOBAL_ENCODING_FAILURE',G0_also_failed=True,temporary_native_outputs=fp,
            prior_G0=[info(h0),info(o0)],local_oligos_compared=1296,global_oligos_written=int(line[1]),
            failing_global_slot=int(line[1])+1,total_uncommitted_outputs=expected,excluded_from_pool=True,
            logical_units_retained_as_INF=39,logical_ceiling_zero=3,
            independent_review_raw_g0_incomplete=dict(H=info(h0),oligo=info(o0))))
    check({(x['r'],x['prefix']) for x in report}==PARTIAL,'STOP_MISSING_FAILED_PAIR_RESULT')
    put(OUT/'REVALIDATED_KNOWN_FAILURES.json',dict(status='PASS_FAILURE_DISPOSITION_VERIFIED',
            scope='Encoding only with corrected G2a metadata',new_losses=0,records=report))
if __name__=='__main__':
    try:main()
    except Exception as e:
        put(OUT/'FAILED_PAIR_STOP.json',dict(status='STOP_SECTION7_FAILED_PAIR',at_kst=now(),error=str(e),traceback=traceback.format_exc()))
        raise
