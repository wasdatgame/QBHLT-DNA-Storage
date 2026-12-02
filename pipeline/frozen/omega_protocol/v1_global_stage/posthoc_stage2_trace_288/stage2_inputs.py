import csv
import hashlib
import json
import shlex
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent
G = OUT.parent
O = G.parent
PROJECT = O.parent
REPRO = PROJECT / 'outputs/result_note02_reproduction'
M = G / 'g1_tuning/r2/main'
DL = Path('$USER_PROFILE/Downloads')
MANIFEST = DL / 'STAGE1_RANK_PEELING_288_UNIT_MANIFEST.csv'
PROMPT = DL / 'PROMPT_STAGE2_TRACE_288_v1_1_reviewed.md'
CPP = REPRO / 'decoder/source/qblt_fallback_global_gaussian_exact.cpp'
ORIGINAL_EXE = CPP.with_suffix('.exe')
COMMAND_RECORD = REPRO / 'logs/build_fallback_patched.command.json'
REF = O / 'v1_freeze/reference_machine.json'
CYG = Path('$USER_PROFILE/.cache/qblt-reproduction-tools/cygwin/bin')
MANIFEST_SHA = 'ea8c46f4ea3664be5485bff70e068d10d3694e91fbc9eb3cbfa99b99ddf728a7'
CPP_SHA = '4e64541aae1aef25611467bfce17446f12a44168fa385d841ed32569a27de517'
ARMS = ('RSD_G0_B', 'RB1_G0_B', 'RSD_G1_B', 'RB1_G1_B')
DEPTHS = list(range(1000, 15001, 1000))


class Stop(Exception):
    def __init__(self, code, detail):
        super().__init__(f'{code}: {detail}')
        self.code, self.detail = code, detail


def need(ok, code, detail):
    if not ok:
        raise Stop(code, detail)


def secure(path):
    p = Path(path).resolve()
    need('heldout' not in str(p).casefold(), 'STOP_SCOPE_ENFORCEMENT_FAILED', str(p))
    need(p.is_relative_to(PROJECT) or p.is_relative_to(CYG) or p in (MANIFEST, PROMPT),
         'STOP_SCOPE_ENFORCEMENT_FAILED', str(p))
    return p


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def file_rows(path):
    with secure(path).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def read_json(path):
    return json.loads(secure(path).read_text(encoding='utf-8-sig'))


def write_json(path, value):
    with path.open('x', encoding='utf-8') as f:
        json.dump(value, f, indent=2, ensure_ascii=False)
        f.write('\n')


def write_csv(path, rows, fields=None):
    with path.open('x', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fields or list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def nt(value):
    if value.startswith('/cygdrive/'):
        value = f'{value[10]}:/{value[12:]}'
    return secure(value)


def pos(path):
    p = Path(path)
    return f'/cygdrive/{p.drive[0].lower()}/{p.as_posix()[3:]}'


def flag(argv, name):
    need(argv.count(name) == 1, 'STOP_SCOPE_ENFORCEMENT_FAILED', name)
    return argv[argv.index(name) + 1]


def cli_depths(argv):
    depths = []
    for word in argv[argv.index('--folder-rsns') + 1:]:
        if word.startswith('--'):
            break
        depths.append(int(word))
    return depths


def text_lines(path):
    return [line.strip() for line in secure(path).read_text(encoding='ascii').splitlines() if line.strip()]


def local_signature(enc):
    h = [tuple(map(int, line.split())) for line in text_lines(enc['h'])]
    return (
        [edge for edge in h if 1 <= edge[0] <= 1296],
        text_lines(enc['oligos'])[:1296],
        [text_lines(enc[f'source_{b}']) for b in 'ATC'],
    )


class Inventory:
    def __init__(self):
        self.files = {}
        self.missing = []

    def add(self, path, purpose, cell, required=True):
        p = secure(path)
        if not p.is_file():
            if required:
                self.missing.append({'cell': cell, 'role': purpose, 'path': str(p)})
            return None
        if p not in self.files:
            self.files[p] = dict(path=str(p), size=p.stat().st_size, sha256=sha(p), roles=set(), cells=set())
        self.files[p]['roles'].add(purpose)
        self.files[p]['cells'].add(cell)
        return str(p)

    def save(self):
        rows = [{**r, 'roles': '|'.join(sorted(r['roles'])), 'cells': '|'.join(sorted(r['cells']))}
                for _, r in sorted(self.files.items())]
        write_csv(OUT / 'INPUT_INVENTORY.csv', rows, ['path', 'size', 'sha256', 'roles', 'cells'])
        write_csv(OUT / 'MISSING_INPUTS.csv', self.missing, ['cell', 'role', 'path'])


def select_local(path, barcodes):
    all_rows = file_rows(path)
    selected = [r for r in all_rows if r['barcode'] in barcodes
                and r['trial'] == '1' and r['sampling_number'] == '5000']
    need(len(selected) == 96 and {r['barcode'] for r in selected} == set(barcodes),
         'STOP_SCOPE_ENFORCEMENT_FAILED', str(path))
    need(all(row['success'] in ('0', '1') for row in selected),
         'STOP_SCOPE_ENFORCEMENT_FAILED', str(path))
    return all_rows, selected


def invocation(log, cwd):
    rec = read_json(log)
    if 'invocation' in rec:
        a = rec['invocation']
        return dict(argv=a['argv'], env=a['controlled_environment'], cwd=a['cwd'],
                    timeout=rec['timeout_seconds'], log=str(log), mode='native_cygwin_executable')
    if 'resolved_config' in rec:
        env = {**rec['resolved_config'], **rec['child_thread_settings']}
    else:
        cfg = rec['effective_config']
        env = {k: v for k, v in cfg.items() if k.isupper()}
        env.update({f'OMEGA_{k}': v for k, v in cfg.items()})
        env.update(BIAS_SEED=cfg['bias_seed'], SAMPLING_SEED=cfg['sampling_seed'],
                   WORKERS=cfg['workers'])
        if cfg['pmf_path'] != 'NATIVE_RSD':
            env['PREREQ_LOCAL_PMF'] = pos(secure(cfg['pmf_path']))
        env.update(OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1')
    env.update(LC_ALL='C.UTF-8', LANG='C.UTF-8', PYTHONDONTWRITEBYTECODE='1')
    return dict(argv=rec['argv'], env=env, cwd=str(cwd), timeout=None, log=str(log), mode='bash')


def inspect(inv):
    need(sha(MANIFEST) == MANIFEST_SHA, 'STOP_MANIFEST_MISMATCH', str(MANIFEST))
    need(sha(CPP) == CPP_SHA, 'STOP_BUILD_RECORD_MISSING', 'parent source SHA-256 mismatch')
    inv.add(MANIFEST, 'fixed_manifest', 'COMMON')
    inv.add(PROMPT, 'approved_instructions', 'COMMON')
    inv.add(CPP, 'original_source', 'COMMON')
    inv.add(ORIGINAL_EXE, 'original_fallback_executable', 'COMMON')
    inv.add(COMMAND_RECORD, 'original_build_command', 'COMMON')
    inv.add(REF, 'reference_machine', 'COMMON')
    compiler = CYG / 'g++.exe'
    for name in ('g++.exe', 'bash.exe', 'cygwin1.dll'):
        inv.add(CYG / name, 'build_or_runtime_tool', 'COMMON')
    need(COMMAND_RECORD.is_file() and REF.is_file() and compiler.is_file(),
         'STOP_BUILD_RECORD_MISSING', str(COMMAND_RECORD))
    build = read_json(COMMAND_RECORD)['command']
    original_build = shlex.split(build)
    need(original_build[0] == 'g++' and nt(original_build[-3]) == CPP
         and original_build[-2] == '-o' and nt(original_build[-1]).with_suffix('.exe') == ORIGINAL_EXE,
         'STOP_BUILD_RECORD_MISSING', build)
    build_record = dict(original_command=build, command_record=str(COMMAND_RECORD),
                        reference_machine=str(REF), compiler=str(compiler),
                        reference_version=read_json(REF)['compiler']['version'],
                        options=original_build[1:-3])
    manifest = file_rows(MANIFEST)
    prefixes = sorted({row['prefix'] for row in manifest})
    manifest_map = {(int(x['r']), x['barcode']): x for x in manifest}
    wanted = {p + b for p in prefixes for b in 'ATC'}
    need(len(wanted) == 96 and len(manifest_map) == len(manifest) == 288
         and set(manifest_map) == {(r, b) for r in (2, 23, 44) for b in wanted}
         and all(x['trial'] == '1' and x['scope'] == 'TUNING' for x in manifest),
         'STOP_MANIFEST_MISMATCH', 'manifest coverage')
    sel_path = M / 'FINAL_MEASUREMENT_SELECTION.json'
    inv.add(sel_path, 'g1_final_measurement_selection', 'COMMON')
    entries = read_json(sel_path)['entries']
    selected = {(x['role'], int(x['r']), int(x['t'])): x for x in entries}
    cells, missing_logs, missing_critical, derivations = [], [], [], []
    for arm in ARMS:
        is_g1 = '_G1_' in arm
        local_arm = arm.split('_')[0]
        for r in ([1, 2, 23, 44] if is_g1 else [2, 23, 44]):
            cell = f'{arm}/r{r:02d}_t01'
            thin = r == 1
            if is_g1:
                ent = selected[arm, r, 1]
                old = secure(ent['path'])
                need(old.is_relative_to(M / 'measurement/H15000' / arm),
                     'STOP_SCOPE_ENFORCEMENT_FAILED', str(old))
                rec = old / 'COMPLETE.json'
                inv.add(rec, 'selected_g1_measurement_receipt', cell)
                need(sha(rec) == ent['record_sha256'], 'STOP_INPUT_CHANGED', str(rec))
                log = old / 'logs/fallback.invocation.json'
                cwd = old
            else:
                base, tag = (O / 'v1_baseline', 'B') if local_arm == 'RSD' else (O / 'v1_rb1_tuning', 'RB1')
                old = base / 'units/H15000' / tag / f'r{r:02d}_t01'
                log = old / 'logs/fallback.json'
                cwd = base if local_arm == 'RSD' else old / 'logs'
                for auxiliary in (old / 'COMPLETE.json', old / 'cleanup_done.json'):
                    inv.add(auxiliary, 'original_state_or_cleanup', cell, required=False)
            if inv.add(log, 'original_fallback_invocation', cell) is None:
                missing_logs.append(str(log))
                continue
            call = invocation(log, cwd)
            argv = call['argv']
            need(nt(argv[0]) == ORIGINAL_EXE, 'STOP_INVOCATION_RECORD_MISSING', cell + ' parent executable')
            old_log = read_json(log)
            exe_sha = old_log.get('parent_sha256', old_log.get('exe_sha256'))
            if exe_sha:
                need(sha(ORIGINAL_EXE) == exe_sha, 'STOP_INPUT_CHANGED', str(ORIGINAL_EXE))
            need(cli_depths(argv) == DEPTHS, 'STOP_SCOPE_ENFORCEMENT_FAILED', cell + ' checkpoint grid')
            if not thin:
                need({flag(argv, '--seed')} == {manifest_map[r, b]['sampling_seed_uint32'] for b in wanted},
                     'STOP_SCOPE_ENFORCEMENT_FAILED', cell + ' seed')
            pool = nt(flag(argv, '--input-file'))
            encoded = nt(flag(argv, '--encoded-root'))
            loc_path = nt(flag(argv, '--file-decode-results'))
            clustered = nt(flag(argv, '--file-clustered-root'))
            old_fallback = nt(flag(argv, '--output-dir'))
            need(old_fallback.is_relative_to(old), 'STOP_SCOPE_ENFORCEMENT_FAILED', str(old_fallback))
            if inv.add(pool, 'pool', cell) is None:
                missing_critical.append(str(pool))
            old_trials = inv.add(old_fallback / 'fallback_per_trial.csv', 'original_fallback_per_trial', cell, required=False)
            old_summary = inv.add(old_fallback / 'fallback_decoding_results.csv', 'original_fallback_summary', cell, required=thin)
            if thin:
                need(bool(old_trials and old_summary), 'STOP_INPUT_MISSING', cell + ' thin slice expected outputs')
            tau_path = (M / 'analysis' / arm / 'TAU.csv' if is_g1
                        else G / 'derived_baseline_2048' / f'{local_arm}_B_TAU.csv')
            tau_file = inv.add(tau_path, 'frozen_tau', cell)
            enc_map = {}
            for prefix in prefixes:
                p = encoded / prefix
                hs = sorted(secure(p).glob('H_*.txt'))
                need(len(hs) <= 1, 'STOP_INPUT_MISSING', str(p) + ' ambiguous H')
                paths = dict(h=hs[0] if hs else p / 'H_*.txt',
                             oligos=p / f'encoded_oligos_{prefix}.txt',
                             **{f'source_{base}': p / f'source_{prefix}{base}.txt' for base in 'ATC'})
                enc_map[prefix] = {kind: inv.add(path, kind, cell) for kind, path in paths.items()}
                missing_critical.extend(str(p) + '/' + kind for kind, path in enc_map[prefix].items() if path is None)
            has_local = inv.add(loc_path, 'original_stage1_csv', cell) is not None
            all_local, local = select_local(loc_path, wanted) if has_local else ([], [])
            absent_samples = []
            for barcode in sorted(wanted):
                candidate = clustered / barcode / 'sampling_5000/sample_001_crc_passed_consensus.txt'
                if inv.add(candidate, 'original_stage1_consensus', cell, required=False) is None:
                    absent_samples.append(barcode)
            stage1_replay = not has_local or bool(absent_samples)
            stages = {}
            if stage1_replay:
                for stage in ('sample', 'cluster', 'local'):
                    p = old / 'logs' / (f'{stage}.invocation.json' if is_g1 else f'{stage}.json')
                    if inv.add(p, f'original_{stage}_invocation', cell) is None:
                        missing_logs.append(str(p))
                        continue
                    command = invocation(p, cwd)
                    stage_argv = command['argv']
                    stage_binary = nt(stage_argv[0]) if stage_argv[0].startswith('/cygdrive/') else CYG / 'python3.12.exe'
                    inv.add(stage_binary, f'{stage}_binary', cell)
                    if stage_argv[0] == 'python3':
                        inv.add(nt(stage_argv[1]), f'{stage}_script', cell)
                    if stage == 'sample':
                        need(nt(flag(stage_argv, '--input-file')) == pool
                             and flag(stage_argv, '--sampling-numbers') == '5000'
                             and flag(stage_argv, '--trials') == '1'
                             and flag(stage_argv, '--seed') == flag(argv, '--seed'),
                             'STOP_SCOPE_ENFORCEMENT_FAILED', cell + ' stage1 sampler')
                    if stage == 'local':
                        need(nt(flag(stage_argv, '--encoded-root')) == encoded,
                             'STOP_SCOPE_ENFORCEMENT_FAILED', cell + ' stage1 encoded root')
                    stages[stage] = command
            elif len(all_local) != len(local):
                target = OUT / 'filtered_stage1' / arm / f'r{r:02d}_t01.csv'
                target.parent.mkdir(parents=True, exist_ok=True)
                write_csv(target, local)
                derivations.append(dict(cell=cell, original=str(loc_path), original_rows=len(all_local),
                                        derived=str(target), selected_rows=len(local), sha256=sha(target),
                                        rule='trial=1, sampling_number=5000, barcode in fixed manifest'))
            if pool.is_file() and not missing_critical:
                # Exact line ordering ties every original sample to the same frozen
                # 32-prefix pool without invoking a sampler or decoder.
                pool_lines = text_lines(pool)
                encoder_lines = [line for p in prefixes for line in text_lines(enc_map[p]['oligos'])]
                need(len(pool_lines) == 48000 and pool_lines == encoder_lines,
                     'STOP_SCOPE_ENFORCEMENT_FAILED', cell + ' pool ordering/content')
            cells.append(dict(id=cell, arm=arm, r=r, thin=thin, seed=flag(argv, '--seed'),
                              call=call, stage1_commands=stages, stage1_replay=stage1_replay,
                              missing_consensus_n=len(absent_samples), old_stage1=str(loc_path),
                              original_stage1_rows=len(all_local), existing_consensus_root=str(clustered),
                              old_trials=old_trials, old_summary=old_summary, tau=tau_file,
                              encodings=enc_map, barcodes=sorted(wanted)))
    write_csv(OUT / 'DERIVED_INPUTS.csv', derivations,
              ['cell','original','original_rows','derived','selected_rows','sha256','rule'])
    write_json(OUT / 'INVOCATION_PLAN.json', dict(cells=cells, build=build_record, derived=derivations))
    for item in cells:
        print(item['id'], 'stage1_missing_consensus=', item['missing_consensus_n'],
              'stage1_csv_rows=', item['original_stage1_rows'], 'replay_needed=', item['stage1_replay'])
    need(not missing_critical, 'STOP_INPUT_MISSING', missing_critical)
    need(not missing_logs, 'STOP_INVOCATION_RECORD_MISSING', missing_logs)
    need(not inv.missing, 'STOP_INPUT_MISSING', inv.missing)
    need(sum(not x['thin'] for x in cells) == 12 and sum(x['thin'] for x in cells) == 2,
         'STOP_SCOPE_ENFORCEMENT_FAILED', 'cell coverage')
    keys = {(x['arm'], x['r']): x for x in cells if not x['thin']}
    comparisons = []
    for local in ('RSD','RB1'):
        for r in (2,23,44):
            for p in prefixes:
                g0 = local_signature(keys[f'{local}_G0_B', r]['encodings'][p])
                g1 = local_signature(keys[f'{local}_G1_B', r]['encodings'][p])
                checks = [len(g0[0]) > 0 and g0[0] == g1[0], len(g0[1]) == 1296 and g0[1] == g1[1],
                          *(len(a) == 288 and a == b for a,b in zip(g0[2],g1[2],strict=True))]
                comparisons.append(dict(local=local,r=r,prefix=p,H=checks[0],oligos=checks[1],
                                        A=checks[2],T=checks[3],C=checks[4],
                                        status='PASS' if all(checks) else 'FAIL'))
    write_csv(OUT / 'LOCAL_IDENTITY_CHECK.csv', comparisons)
    need(all(x['status']=='PASS' for x in comparisons), 'STOP_LOCAL_IDENTITY_MISMATCH', 'LOCAL_IDENTITY_CHECK.csv')
    write_json(OUT / 'S0_STATUS.json', dict(status='PASS', production_cells=12, thin_slice_cells=2,
               production_stage1_replay=sum(x['stage1_replay'] for x in cells if not x['thin']),
               local_identity_pass=len(comparisons), original_input_files=len(inv.files)))


if __name__ == '__main__':
    inventory = Inventory()
    try:
        inspect(inventory)
    except Stop as exc:
        write_json(OUT / 'STOP.json', dict(status=exc.code, detail=exc.detail, stage='S0'))
        print(exc, file=sys.stderr)
        sys.exit(1)
    finally:
        inventory.save()
