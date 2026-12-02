"""Guarded, hash-bound public G0 probes. Never opens an experimental G2 output."""
from controller import *
from scope import info,pos,nt,csvr,choose
from replay_readiness import host_env,ceiling_inputs
from section7_normalize_v3 import one_trial,one_ceiling,parse_csv,verify_h20_cell_receipt,H15
from h20_common import TRACE
import shlex,shutil,lzma,hashlib

PHASE15='H15'
PHASE20='H20'
LIMITS=dict(task_limit=400_000_000,emergency_floor=20_000_000_000,archive_buffer=1_000_000_000,
            retained_limit=None,ram_floor=3_000_000_000,per_worker_ram=700_000_000)
SETTINGS=read(FINAL/'DISK_AND_WORKER_FINAL_REVIEW.json')['storage_estimate']
BASE=PRE/'m'
def frozen_rows():
    pin=read(PRE/'COMMAND_AND_NORMALIZER_FINAL_FREEZE.json')['command']
    info(pin['path'],pin['sha256'])
    cells=[]
    with Path(pin['path']).open(encoding='utf8') as stream:
        for line in stream:
            x=json.loads(line)
            if x['arm']=='G0' and x['family'] in (2,21) and x['trial']==1:
                cells.append(x)
    verify(len(cells)==2,'STOP_PUBLIC_NATIVE_SCOPE')
    return cells
def job_packet(cell):
    phase_stages={'H15':('sample','cluster','local','trace','ceiling'),'H20':('extend_trace',)}
    return dict(key=f"g0_r{cell['family']:02d}",seed=cell['sampling_seed'],family=cell['family'],
         source_pool=cell['pool_sha256'],frozen_plan_sha256=sha(PRE/'CELL_COMMANDS_1664.jsonl'),
         publication=[(f'{h}/logs/{label}_EXIT.json.pending',f'{h}/logs/{label}_EXIT.json')
                      for h,v in phase_stages.items() for label in v])
def native_call(ctx,cell,name):
    verify(cell['arm']=='G0' and cell['trial']==1 and cell['family'] in (2,21),'STOP_PUBLIC_NATIVE_SCOPE')
    source=cell['calls'][name]
    horizon='H20' if name=='extend_trace' else 'H15'
    folder=ctx.folder/horizon
    folder.mkdir(exist_ok=True)
    def remap(v):
        for h in ('H15','H20'):
            prefix=BASE/h/'G0'/f"r{cell['family']:02d}_t01"
            for a,b in ((pos(prefix),pos(ctx.folder/h)),(str(prefix),str(ctx.folder/h))):
                if v.startswith(a+'/') or v.startswith(a+'\\'):
                    return b+v[len(a):]
        return v
    args=[remap(s) for s in source['argv']]
    env={k:remap(v) for k,v in source['controlled_environment'].items()}
    outnames={'sample':'samples','cluster':'clustered','local':'local','trace':'fallback','extend_trace':'fallback'}
    outputs=[folder/outnames[name]] if name in outnames else [folder/'ceiling/ceiling.csv']
    if name in ('trace','extend_trace'):outputs.append(nt(env['OMEGA_STAGE2_TRACE_PATH']))
    validate_stage_layout(ctx.folder,outputs,folder/'logs',folder/'tmp',[PRE/'p'])
    verify(all(not p.exists() for p in outputs),'STOP_SAMPLER_OUTPUT_ALREADY_EXISTS')
    verify('deadline' not in json.dumps(env).lower(),'STOP_INHERITED_OLD_DEADLINE')
    assert 'g2_s7_prelaunch_v1\\m' not in json.dumps(env).replace('\\\\','\\')
    drive=[*source['command'][:4],'exec '+shlex.join(args)]
    info_source=dict(argv=args,environment=env,command=drive,cwd=str(folder))
    ctx.stage(drive,folder,host_env(env,drive[0]),source['timeout_seconds'],name)
    return info_source

def run_one(job,ctx,cell,pool):
    h15=ctx.folder/'H15'
    h20=ctx.folder/'H20'
    seq=[]
    for name in ('sample','cluster','local','trace','ceiling'):
        if name=='ceiling':ceiling_inputs(h15)
        seq.append(native_call(ctx,cell,name))
    comp=[p+b for p in cell['prefix_order'] for b in 'ATC']
    enc={p:p in pool['active_prefixes'] for p in cell['prefix_order']}
    ceil=one_ceiling(csvr(h15/'ceiling/ceiling.csv'),comp,enc)
    stage1=info(h15/'local/decode_results_all.csv')
    suffix=f"r{cell['family']:02d}_t01.csv"
    result=one_trial(csvr(stage1['path']),csvr(h15/suffix),comp,enc,ceil,H15)
    historical=G.parent/'v1_rb1_tuning/RB1_TAU.csv'
    info(historical,'e428a24f77771b770b0263e5dfb4a93a4ecb84fe82b9a7784ab05dd5b6537772')
    old={x['file']:None if x['tau']=='INF' else int(x['tau']) for x in csvr(historical)
         if int(x['r'])==cell['family'] and x['t']=='1'}
    for bar in comp:
        if not enc[bar[:3]]:
            verify(bar not in old and result[bar] is None and ceil[bar]==0,'STOP_31_PREFIX_LOGICAL_FAILURE')
            old[bar]=None
    verify(old==result,'STOP_PUBLIC_G0_TAU_REPLAY',cell['key'])
    if cell['family']==2:
        # Independent capacity admission for the forced public extension regression.
        verify(shutil.disk_usage(ctx.folder).free>=SETTINGS['H15_plus_H20_minimum_recommended_start_free_bytes'],
               'STOP_PUBLIC_H20_PHASE_HEADROOM')
        ext=native_call(ctx,cell,'extend_trace')
        active=cell['barcode_order']
        def read_evi(cmd):
            argv=cmd['argv']
            return dict(arm='G0',logical_cell='r02_t01',stage2=cmd,decoder=info(nt(argv[0])),
                encoding_binding_sha256=sha(PRE/'POOL_BINDINGS_128.json'),pool=pool['pool'],stage1_table=stage1,
                stage1_raw={b:info(h15/'samples'/b/'sampling_5000/sample_001.txt') for b in active},
                stage1_consensus={b:info(h15/'clustered'/b/'sampling_5000/sample_001_crc_passed_consensus.txt') for b in active})
        meta=dict(arm='G0',family=2,trial=1,trace_H15=info(h15/suffix),trace=info(h20/suffix),
            checkpoint_H15=info(h15/'fallback/fallback_per_trial.csv'),checkpoint_H20=info(h20/'fallback/fallback_per_trial.csv'),
            reads_H15=read_evi(seq[3]),reads_H20=read_evi(ext))
        _,common=verify_h20_cell_receipt(meta,Path(stage1['path']).read_bytes(),(h20/suffix).read_bytes(),comp,enc,ceil)
        archived=choose()
        for wanted in ('r02_t01.csv','fallback/fallback_per_trial.csv','ceiling/ceiling.csv'):
            info(h15/wanted,archived['comparison_hashes'][wanted])
    else:
        common=None
        verify(sum(not b for b in enc.values())==1 and len(cell['barcode_order'])==93,
            'STOP_31_PREFIX_PHYSICAL_COVERAGE')
    source=h15/suffix
    archive=ctx.folder/'independent_trace.xz'
    frozen=source.read_bytes()
    with archive.open('xb') as f:f.write(lzma.compress(frozen,preset=3))
    restored=hashlib.sha256(lzma.decompress(archive.read_bytes())).hexdigest()
    verify(restored==sha(source),'STOP_ARCHIVE_SHA256')
    receipt(ctx.folder/'NORMALIZED_INTAKE.json',dict(status='PASS',read_input=stage1,normalized_keys=len(result),
           original_tau=['historical public G0',cell['family'],1],filesystem_receipt_only=True,
           archive_source=info(source),archive=info(archive),restored_sha256=restored,unchanged_source=True))
    return dict(family=cell['family'],previous_tau_matches=96,stage_count=len(seq)+(1 if common else 0),
         effective_reads=pool['expected_total'],physical_barcodes=len(cell['barcode_order']),
         measurements_artifact='NORMALIZED_INTAKE.json',h20=common,compression_bytes=archive.stat().st_size)

if __name__=='__main__':
    c=AuditController(OUT/'fixtures/public_native',LIMITS)
    cells=frozen_rows()
    ledger={f"g0_r{x['family']:02d}":x for x in cells}
    plan=[job_packet(x) for x in cells]
    pools=read(PRE/'POOL_BINDINGS_128.json')['pool_records']
    def apply(j,ctx):return run_one(j,ctx,ledger[j['key']],pools['G0/'+str(j['family'])])
    try:
        got=c.run(plan,apply,workers=1,phase_minimum=SETTINGS['H15_minimum_recommended_start_free_bytes'])
        resume=AuditController(OUT/'fixtures/public_native',LIMITS).run(plan,apply,workers=1)
        verify(all(x['disposition']=='REUSED' for x in resume),'STOP_PUBLIC_RESUME')
        receipt(OUT/'PUBLIC_NATIVE_PIPELINE_AUDIT.json',dict(status='PASS',scope='public G0 r02/t01 and r21/t01 only',
            runs=got,resume_no_rerun=True,windows_resource_events=c.events,G2_read_or_heldout_access=False))
    except Exception as e:
        receipt(OUT/'NATIVE_AUDIT_STOP.json',dict(status='STOP_SECTION7_PUBLIC_G0_PIPELINE',detail=str(e),resources=c.events))
        raise
