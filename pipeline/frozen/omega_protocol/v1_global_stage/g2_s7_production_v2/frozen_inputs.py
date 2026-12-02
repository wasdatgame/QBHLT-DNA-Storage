"""Strict production input binding and the exact approved Windows command ledger."""
from pathlib import Path
from dataclasses import dataclass
import sys,json,hashlib,shlex,importlib.util

HERE=Path(__file__).resolve().parent
G=HERE.parent
PRE=G/'g2_s7_prelaunch_v1'
FINAL=G/'g2_s7_final_review_v1'
OLD=G/'g2_s7_operational_audit_v1'
RULES=G/'g2_design_score_2026_11_24_v2/input_packet/G2_RULES_v1_0_IMMUTABLE.md'
P=G/'g2_tuning_section7_prep_v1'

def need(ok,code,detail=''):
    if not ok:raise RuntimeError(code+(' '+str(detail) if detail else ''))

def digest(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()

def bind(path,expected):
    path=Path(path)
    need(digest(path)==expected,'STOP_FROZEN_INPUT_HASH',path)
    return path

def read(p):return json.loads(Path(p).read_bytes())

BOOT_META_SHA = 'ddda39efaa3f0c17db9e028108d3a6411d214c2a4152aba2465f2f756d9b02b9'
BOOT_ROWS_SHA = '976d94387a6a8add05ca98398f398ad60745193a20a7f07973fc9fba1c170c75'
ANALYSIS_SHA = 'dc3e5a7206ccc77553e08a2b76350418362084b47bef4f0025eb01732d483dce'
VERIFIED_IMPORTS = {}

def verified_import(name, path, expected):
    path = Path(path)
    need(path == path.resolve(strict=True), 'STOP_IMPORT_PATH', path)
    existing = sys.modules.get(name)
    if existing is not None:
        actual = getattr(existing, '__file__', None)
        need(actual is not None and Path(actual) == path and getattr(getattr(existing, '__spec__', None), 'origin', None) == str(path)
             and VERIFIED_IMPORTS.get(name) == (existing, expected), 'STOP_IMPORT_PATH', (name, actual, str(path)))
    payload = path.read_bytes()
    need(hashlib.sha256(payload).hexdigest() == expected, 'STOP_IMPORT_HASH', path)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        # Execute the bytes we just verified, avoiding a stale or substituted bytecode cache.
        exec(compile(payload, str(path), 'exec'), module.__dict__)
        need(Path(module.__file__) == path and module.__spec__.origin == str(path), 'STOP_IMPORT_PATH', name)
    except BaseException:
        del sys.modules[name]
        raise
    VERIFIED_IMPORTS[name] = (module, expected)
    return module

def runtime_dependencies():
    readiness=G/'g2_s7_readiness_v1'
    files={
        OLD/'operating_guard.py':'a4fc8466bcbd0134d1129daf9a7f51aee915ac1e8728f3c2e476af684836aa1a',
        readiness/'readiness_controller.py':'feef107cbc80c042d48eb2de1b03911903fcf84c33924518a7b4cb92f726c9b1',
        readiness/'replay_readiness.py':'e13c0b52dd3732d7199ab7b65f0f62e58556c02bf8a0b71cf7343c270b1d2ff5',
        PRE/'prelaunch_common.py':'f70a72b2f016eeb85b9280a5dbc43df8cb9e6f9155a1651b6ed255dd1c687f6b',
        FINAL/'h20_common.py':'d5690d6d83060596524347ffa5bbc7c46c6055a7ad0277945050d312cb9828df',
        FINAL/'section7_normalize_v3.py':'874a331ff8d8bd20db5e7bf278f48916f4ca92201aa0b88822802944f16f35be',
        FINAL/'scope.py':'48532daf06f3287b7f4bafe6b46f6c46843ab5393fb2cf81e28df2a1da3c9419',
        G/'g1_tuning/windows_process_tree_v8.py':'6241a249be5349b630b06872b79d5785d7fcb90431edc9f7c898534da9dfedf7',
        HERE/'capacity.py':'4b8ca57b9326f9c33a82e5144027b66646f59f6eabc847413a11fdb2ee3e559e',
        HERE/'dispatch.py':'10c772e790d822d87b925dc6d14388a84bae7e6b22552b1e6e28827ca097a1d5',
        HERE/'paired_audit.py':'18c673fe5f40ca70cc2b287f31950ed604b2dac9fc245bf8fce56f3d650da120',
    }
    for path, expected in files.items():
        verified_import(path.stem, path, expected)
    return files

def bootstrap_order(meta, rows):
    order = meta['prefix_order']
    need(len(order)==len(set(order))==32 and all(c['prefix_order']==order for c in rows),
         'STOP_BOOTSTRAP_PREFIX_ORDER')
    return order

def verified_local_encoding(pools, order):
    from paired_audit import DOCUMENTED_FAILURES
    count=0
    for r in range(1,65):
        expected=[p for p in order if p!=DOCUMENTED_FAILURES.get(r)]
        left,right=(pools[f'{arm}/{r}'] for arm in ('G0','G2a'))
        for pool in (left,right):
            need(pool['active_prefixes']==expected and
                 pool['failed_prefixes']==[p for p in order if p not in expected] and
                 [b['prefix'] for b in pool['encoding_files']]==expected,
                 'STOP_LOCAL_ENCODING_ROSTER', r)
        for a,b in zip(left['encoding_files'],right['encoding_files'],strict=True):
            prefix=b['prefix']
            key=(r,prefix)
            f=b['input_receipt']
            original=read(bind(f['path'],f['sha256']))
            observed=original['observations']
            need(original['job']['key']==f'r{r:02d}_{prefix}', 'STOP_LOCAL_ENCODING_RECEIPT_KEY', key)
            need(observed['local_H_identical'] is True and observed['local_oligos']==1296 and observed['status']=='COMPLETE',
                 'STOP_LOCAL_ENCODING_IDENTITY',key)
            for block, h, o in ((a,'G0_H','G0_oligo'),(b,'H','oligo')):
                need([x['sha256'] for x in block['files'][:2]]==[observed[n]['sha256'] for n in (h,o)],
                     'STOP_LOCAL_ENCODING_SHA_BINDING',key)
            need([x['sha256'] for x in a['files'][2:]]==[x['sha256'] for x in b['files'][2:]]==
                 [x['sha256'] for x in observed['inputs']], 'STOP_LOCAL_SOURCE_IDENTITY',key)
            count+=1
    return count

def cygpath(value):
    if value.startswith('/cygdrive/'):
        return Path(value[10].upper()+':'+value[11:])
    return Path(value)

@dataclass
class Corpus:
    rows: list
    pools: dict
    key_order: list
    boot: list
    analysis: Path
    plan: str
    historical_tau: Path
    output: Path

def production_inputs(full_hash=True):
    from scope import pins
    pins()
    q=read(bind(FINAL/'NORMALIZER_FINAL_FREEZE.json','20d5220d2d18b789bb3883180358a21eef9c338a7416d263992ca6580626cd81'))
    for key in ('updated','dependency','analysis','unchanged_production_cell_commands'):
        f=q[key];bind(f['path'],f['sha256'])
    need(q['updated']['sha256']=='874a331ff8d8bd20db5e7bf278f48916f4ca92201aa0b88822802944f16f35be' and
         q['dependency']['sha256']=='d5690d6d83060596524347ffa5bbc7c46c6055a7ad0277945050d312cb9828df',
         'STOP_NORMALIZER_BINDING')
    original=read(bind(PRE/'COMMAND_AND_INPUT_FREEZE.json','e67323491d3a28c66205610e3327703c57c4fec30c174c23315b866353aa6ef8'))
    pinned=q['unchanged_production_cell_commands']
    need(pinned['sha256']==original['binding']['sha256']=='7d743c769c5e54d669cdcb2f87a780fd335fd1d413cceb5293652f2db0de1666',
         'STOP_PLAN_BINDING')
    bp=bind(original['pools']['path'],original['pools']['sha256'])
    pools=read(bp)['pool_records']
    need(len(pools)==128,'STOP_POOL_SET')
    for pool in pools.values():
        bind(pool['pool']['path'],pool['pool']['sha256'])
        for block in pool['encoding_files'] if full_hash else ():
            for member in block['files']:bind(member['path'],member['sha256'])
    with Path(pinned['path']).open(encoding='utf8') as f:
        rows=[json.loads(line) for line in f]
    need(len(rows)==1664 and {(x['arm'],x['family'],x['trial']) for x in rows}==
         {(a,r,t) for a in ('G0','G2a') for r in range(1,65) for t in range(1,14)},'STOP_PLAN_SET')
    for cell in rows:
        plan_cell(cell,PRE/'m')
        pool=pools[cell['pool_ref']]
        need(pool['pool']['sha256']==cell['pool_sha256'] and pool['barcodes']==cell['barcode_order'],'STOP_POOL_BINDING')
        expected=46500 if cell['family'] in (21,49) else 48000
        need((cell['expected_total'],cell['expected_local_barcodes'])==(expected,expected//500),
             'STOP_PARTIAL_POOL_GEOMETRY')
    meta=read(bind(P/'TUNING_BOOTSTRAP_INDICES.json',BOOT_META_SHA))
    order=bootstrap_order(meta,rows)
    need(meta['sha256']==BOOT_ROWS_SHA,'STOP_BOOTSTRAP_INDEX_BINDING')
    path=bind(meta['path'],BOOT_ROWS_SHA)
    need(verified_local_encoding(pools,order)==2046,'STOP_LOCAL_ENCODING_COUNT')
    boot=[json.loads(line) for line in path.read_bytes().splitlines()]
    need(len(boot)==10000 and all(len(r)==32 and all(type(i) is int and 0<=i<32 for i in r) for r in boot),
         'STOP_BOOTSTRAP_INDEX')
    base=bind(G.parent/'v1_rb1_tuning/RB1_TAU.csv','e428a24f77771b770b0263e5dfb4a93a4ecb84fe82b9a7784ab05dd5b6537772')
    need(Path(q['analysis']['path'])==P/'section7_analysis.py' and q['analysis']['sha256']==ANALYSIS_SHA,
         'STOP_ANALYSIS_BINDING')
    return Corpus(rows,pools,order,boot,Path(q['analysis']['path']),pinned['sha256'],base,PRE/'m')

def plan_cell(cell,root):
    key=f"{cell['arm']}/r{cell['family']:02d}_t{cell['trial']:02d}"
    need(cell['key']==key,'STOP_PLAN_KEY')
    calls=cell['calls']
    need(set(calls)=={'sample','cluster','local','trace','extend_trace'}|({'ceiling'} if cell['trial']==1 else set()),
          'STOP_PHASE_CALLS')
    for name,call in calls.items():
        p=Path(call['cwd'])
        need(p==root/('H20' if name=='extend_trace' else 'H15')/key,'STOP_FROZEN_OUTPUT_ROOT',p)
        need(call['command'][-1]=='exec '+shlex.join(call['argv']),'STOP_ARGV_REGENERATED')
        env=call['controlled_environment']
        need(env['WORKERS']=='1' and env['OMP_NUM_THREADS']=='1' and env['OMEGA_threads']=='1',
             'STOP_WORKER_THREAD_BINDING')
        need(Path(env['TMP'])==Path(env['TEMP'])==p/'tmp'/name or
             (name=='extend_trace' and Path(env['TMP'])==Path(env['TEMP'])==p/'tmp'/'extend_trace'),
             'STOP_TEMP_ROOT')
        need(not any('DEADLINE' in k.upper() for k in env),'STOP_UNAPPROVED_DEADLINE_INHERITED')
        need(env['OMEGA_r']==str(cell['family']) and env['OMEGA_t']==str(cell['trial']) and
             env['SAMPLING_SEED']==str(cell['sampling_seed']),'STOP_FROZEN_ENV_SEED')
        if name in ('sample','trace','extend_trace'):
            argv=call['argv']
            need(argv[argv.index('--seed')+1]==str(cell['sampling_seed']),'STOP_FROZEN_COMMAND_SEED')
        if name in ('trace','extend_trace'):
            trace=cygpath(env['OMEGA_STAGE2_TRACE_PATH'])
            need(trace==p/(key.split('/')[1]+'.csv'),'STOP_FROZEN_TRACE_PATH')
