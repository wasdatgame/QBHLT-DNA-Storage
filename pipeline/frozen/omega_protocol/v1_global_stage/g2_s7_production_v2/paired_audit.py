"""Pair the sealed §7 Stage 1 and checkpoint inputs before invoking frozen analysis."""
import csv
import hashlib
import io
import json

ARMS = ('G0', 'G2a')
PAIRS = {(r, t) for r in range(1, 65) for t in range(1, 14)}
DOCUMENTED_FAILURES = {21: 'TCG', 49: 'GAG'}
TABLE_PATHS = {
    'local/decode_results_all.csv': {'input_file'},
    'clustered/summary_all.csv': {'input_file', 'crc_pass_consensus_file', 'clusters_file'},
}
PATH_OPTIONS = {
    'sample': {'--input-file', '--output-root'},
    'cluster': {'--input-root', '--output-root'},
    'local': {'--clustered-root', '--encoded-root', '--output-dir'},
    'trace': {'--input-file', '--file-decode-results', '--file-clustered-root', '--encoded-root', '--output-dir'},
    'extend_trace': {'--input-file', '--file-decode-results', '--file-clustered-root', '--encoded-root', '--output-dir'},
}
ENV_LABELS = {'OMEGA_execution_id', 'OMEGA_global_policy', 'OMEGA_global_tuple_id'}
ENV_PATHS = {'TMP', 'TEMP', 'TMPDIR', 'OMEGA_STAGE2_TRACE_PATH'}
READ_COUNTS = ('file_rsn', 'folder_reads_used', 'total_rsn')


class PairMismatch(RuntimeError):
    def __init__(self, reason, key, detail=None):
        self.evidence = {'reason': reason, 'key': key, 'detail': detail}
        super().__init__(f'STOP_PAIRED_AUDIT {reason} {key} {detail or ""}'.rstrip())


def require(ok, reason, key, detail=None):
    if not ok:
        raise PairMismatch(reason, key, detail)


def index(rows, key_of, expected, scope):
    result = {}
    for row in rows:
        key = key_of(row)
        require(key not in result, 'DUPLICATE_KEY', scope, key)
        result[key] = row
    if expected is not None:
        absent, extra = expected - result.keys(), result.keys() - expected
        require(not (absent or extra), 'KEY_COVERAGE', scope,
                {'first_missing': min(absent, default=None), 'first_extra': min(extra, default=None),
                 'missing_count': len(absent), 'extra_count': len(extra)})
    return result


def command_shape(name, call, pair):
    options = PATH_OPTIONS[name]
    argv = list(call['argv'])
    for flag in options:
        require(argv.count(flag) == 1 and argv.index(flag) + 1 < len(argv), 'COMMAND_PATH_OPTION', pair, flag)
        argv[argv.index(flag) + 1] = '<bound physical path>'
    env = {k: v for k, v in call['controlled_environment'].items() if k not in ENV_LABELS | ENV_PATHS}
    return argv, env


def pair_contract(a, b, order, pair):
    for field in ('sampling_seed', 'sampling_label', 'prefix_order', 'encoding_seeds', 'barcode_order',
                  'expected_total', 'expected_local_barcodes'):
        require(a[field] == b[field], 'CRN_BINDING', pair, field)
    absent = DOCUMENTED_FAILURES.get(pair[0])
    present = [p + suffix for p in order if p != absent for suffix in 'ATC']
    require(a['barcode_order'] == present, 'PHYSICAL_BARCODE_ORDER', pair)
    for phase in PATH_OPTIONS:
        require(command_shape(phase, a['calls'][phase], pair) == command_shape(phase, b['calls'][phase], pair),
                'CRN_INVOCATION', pair, phase)
    return present


def receipt_hash(receipt, relative, scope):
    value = receipt['files'].get(relative)
    require(isinstance(value, str) and len(value) == 64 and all(x in '0123456789abcdef' for x in value),
            'RECEIPT_FILE_MISSING_OR_INVALID', scope, relative)
    return value


def table(root, receipt, relative, scope, required):
    # Compare the same verified bytes we parse, and never open large Stage 1 read/consensus files again here.
    expected = receipt_hash(receipt, relative, scope)
    path = root / relative
    try:
        data = path.read_bytes()
        require(hashlib.sha256(data).hexdigest() == expected, 'TABLE_HASH', scope, relative)
        reader = csv.DictReader(io.StringIO(data.decode('utf-8-sig'), newline=''), strict=True)
        header = reader.fieldnames or []
        require(len(header) == len(set(header)) and set(required) <= set(header), 'TABLE_SCHEMA', scope, relative)
        rows = []
        for row in reader:
            require(None not in row and all(x is not None for x in row.values()), 'TABLE_ROW', scope, relative)
            rows.append(row)
    except (OSError, UnicodeError, csv.Error) as error:
        raise PairMismatch('TABLE_READ', scope, {'file': relative, 'error': str(error)}) from error
    return header, rows


def unit_key(row):
    return row['barcode'], row['trial']


def checkpoint_key(row):
    return *unit_key(row), row['folder_rsn']


def stage1(roots, receipts, present, pair):
    expected = {(b, '1') for b in present}
    local = None
    for relative, ignored in TABLE_PATHS.items():
        scope = (*pair, relative)
        required = {'barcode', 'trial', 'sampling_number'} | ignored
        required |= {'prefix', 'success'} if relative.startswith('local/') else {'total_reads'}
        source = [table(root, rc, relative, (*scope, arm), required)
                  for arm, root, rc in zip(ARMS, roots, receipts, strict=True)]
        require(source[0][0] == source[1][0], 'STAGE1_SCHEMA', scope)
        baseline, candidate = [index(rows, unit_key, expected, scope) for _, rows in source]
        for key in sorted(expected):
            a, b = baseline[key], candidate[key]
            delta = [name for name in a if name not in ignored and a[name] != b[name]]
            require(not delta, 'STAGE1_FIELD', (*scope, *key), delta)
            require(a['sampling_number'] == '5000' and a.get('total_reads', '5000') == '5000',
                    'STAGE1_READ_COUNT', (*scope, *key))
            if relative.startswith('local/'):
                require(a['prefix'] == key[0][:3] and a['success'] in ('0', '1'),
                        'STAGE1_UNIT_IDENTITY', (*scope, *key))
        if relative.startswith('local/'):
            local = baseline
    for barcode in present:
        tag = f'{barcode}/sampling_5000/sample_001'
        for suffix, reason in ((f'samples/{tag}.txt', 'RAW_READ_HASH'),
                               (f'clustered/{tag}_crc_passed_consensus.txt', 'CONSENSUS_HASH')):
            key = (*pair, barcode)
            require(receipt_hash(receipts[0], suffix, key) == receipt_hash(receipts[1], suffix, key),
                    reason, key, suffix)
    return local


def row_ids(value, key, name):
    parts = value.split()
    require(all(n.isascii() and n.isdecimal() and len(n) <= 4 and 1 <= int(n) <= 1500 for n in parts),
            'CHECKPOINT_ROW_ID', key, name)
    ids = frozenset(map(int, parts))
    require(len(ids) == len(parts), 'CHECKPOINT_DUPLICATE_ROW_ID', key, name)
    return ids


def checkpoints(roots, receipts, stage1_rows, cell, h, pair):
    grid = tuple(range(1000, 1000 * h + 1, 1000))
    expected = {(b, t, str(n)) for (b, t), row in stage1_rows.items() if row['success'] == '0' for n in grid}
    uid = cell['key'].split('/')[1]
    tabs = []
    for arm, root, rc in zip(ARMS, roots, receipts, strict=True):
        scope = (*pair, h, arm)
        _, trace = table(root, rc, uid + '.csv', scope,
                         ('barcode', 'trial', 'folder_rsn', 'file_rows', 'folder_rows', 'equation_order', 'equations_used'))
        _, counts = table(root, rc, 'fallback/fallback_per_trial.csv', scope,
                          ('barcode', 'trial', 'folder_rsn', 'file_success', 'fallback_attempted', *READ_COUNTS))
        tabs.append((index(trace, checkpoint_key, expected, (*scope, 'trace')),
                     index(counts, checkpoint_key, expected, (*scope, 'per-trial'))))
    left, right = tabs
    changed = []
    folder_local_differences = 0
    for k in sorted(expected):
        key = (*pair, k[0], int(k[2]))
        a, b = left[1][k], right[1][k]
        window = int(k[2])
        consumed = ('5000', str(window), str(5000 + window))
        require(all(tuple(row[x] for x in READ_COUNTS) == consumed and row['file_success'] == '0' and
                    row['fallback_attempted'] == '1' for row in (a, b)),
                'CHECKPOINT_READ_COUNT', key, {arm: {x: row[x] for x in READ_COUNTS}
                                               for arm, row in zip(ARMS, (a, b), strict=True)})
        sets = []
        for arm, (trace, _) in zip(ARMS, tabs, strict=True):
            row = trace[k]
            f, g, o = (row_ids(row[x], (*key, arm), x) for x in ('file_rows', 'folder_rows', 'equation_order'))
            require(not f & g and f | g == o and row['equations_used'] == str(len(o)),
                    'CHECKPOINT_EQUATION_IDENTITY', (*key, arm))
            sets.append((f, g))
        (fa, ga), (fb, gb) = sets
        require(fa == fb, 'CHECKPOINT_STAGE1_ROWS', key,
                {'G0_only': sorted(fa - fb), 'G2a_only': sorted(fb - fa)})
        folder_local_differences += any(x <= 1296 for x in ga ^ gb)
        # A legitimate G-arm difference from CRC/adoption is diagnostic under frozen §4.
        global_a = {x for x in ga - gb if x > 1296}
        global_b = {x for x in gb - ga if x > 1296}
        if global_a or global_b:
            changed.append({'key': key, 'G0_only': sorted(global_a), 'G2a_only': sorted(global_b)})
    return len(expected), changed, folder_local_differences


def audit(engine, corpus, cells, h):
    """Use only receipts accepted by Scheduler in this process; H20 reuses final H15 Stage 1."""
    roster = index(cells, lambda c: (c['arm'], c['family'], c['trial']),
                   {(a, r, t) for a in ARMS for r, t in PAIRS}, 'command roster')
    keys = {c['key'] for c in cells}
    require(len(keys) == 1664, 'DUPLICATE_CELL_KEY', 'command roster')
    for required_h in ({15, h}):
        physical = {k for phase, k in engine.result if phase == required_h}
        require(physical == keys, 'RECEIPT_COVERAGE', required_h,
                {'first_missing': min(keys - physical, default=None), 'first_extra': min(physical - keys, default=None)})
    pairs = []
    folder_local_differences = 0
    for pair in sorted(PAIRS):
        cells_ab = [roster[a, *pair] for a in ARMS]
        present = pair_contract(*cells_ab, corpus.key_order, pair)
        old = [engine.result[15, c['key']] for c in cells_ab]
        data = stage1([engine.outputs(c, 15) for c in cells_ab], old, present, pair)
        selected = [engine.result[h, c['key']] for c in cells_ab]
        count, differences, local_diff = checkpoints([engine.outputs(c, h) for c in cells_ab], selected,
                                                     data, cells_ab[0], h, pair)
        folder_local_differences += local_diff
        pairs.append({'family': pair[0], 'trial': pair[1], 'stage1_physical_units': len(present),
                      'checkpoint_count': count, 'global_difference_count': len(differences),
                      'first_global_difference': differences[0] if differences else None,
                      'global_differences_sha256': hashlib.sha256(
                          json.dumps(differences, sort_keys=True, separators=(',', ':')).encode()).hexdigest()})
    return {'status': 'PASS', 'horizon': h, 'plan': corpus.plan, 'pairs': pairs,
            'stage1_units_per_arm': sum(p['stage1_physical_units'] for p in pairs),
            'logical_units_per_arm': 79872,
            'global_row_difference_count': sum(p['global_difference_count'] for p in pairs),
            'stage2_folder_local_difference_count': folder_local_differences,
            'stage2_global_differences_are_diagnostic': True}


def verify_known_inf(normal):
    obs, enc, _, _ = normal
    for arm in ARMS:
        for r, p in DOCUMENTED_FAILURES.items():
            require(enc[arm][r, p] == 0, 'DOCUMENTED_FAILURE_ENCODING_MASK', (arm, r, p))
            for suffix in 'ATC':
                for t in range(1, 14):
                    key = r, p, p + suffix, t
                    require(key in obs[arm] and obs[arm][key] is None, 'DOCUMENTED_FAILURE_NOT_INF', (arm, *key))

