"""Approved local-abundance reader correction; never changes an input file."""
import math
from collections import defaultdict


def local_samples(rows):
    result = defaultdict(list)
    excluded = 0
    for row in rows:
        bar = row['barcode']
        weight = row['raw_abundance_weight']
        if bar.endswith('G'):
            if not (row.get('block_type') == 'G' and row.get('is_local') == '0' and weight == ''):
                raise RuntimeError('STOP_DIAGNOSTIC_NONLOCAL_SCHEMA')
            excluded += 1
            continue
        if not (bar[-1] in 'ATC' and row.get('block_type') == bar[-1] and row.get('is_local') == '1' and weight != ''):
            raise RuntimeError('STOP_DIAGNOSTIC_LOCAL_SCHEMA')
        value = float(weight)
        if not math.isfinite(value) or value < 0:
            raise RuntimeError('STOP_DIAGNOSTIC_LOCAL_WEIGHT')
        result[bar].append((row['sequence'], value))
    return result, excluded


def install(module, emit):
    original_profiles = module.profiles
    original_local = module.local_diagnostics
    inside_local = [False]

    def profiles(role, r, stage):
        if stage != 'samples':
            # In particular, D12 needs the complete A/T/C/G fallback weights.
            return original_profiles(role, r, stage)
        if not inside_local[0]:
            raise RuntimeError('STOP_DIAGNOSTIC_SAMPLES_SCOPE')
        path = module.measured(role, r, 1) / stage / 'oligo_abundance_profile.csv'
        if not path.is_file():
            raise RuntimeError('STOP_DIAGNOSTIC_PROFILE_MISSING')
        result, excluded = local_samples(module.rows(path))
        emit(event='LOCAL_PROFILE_CLASSIFIED', role=role, r=r,
             input_path=str(path), input_sha256=module.sha(path),
             excluded_nonlocal_G=excluded, local_rows=sum(map(len, result.values())))
        return result

    def local(role):
        if inside_local[0]:
            raise RuntimeError('STOP_DIAGNOSTIC_REENTRANT_LOCAL')
        inside_local[0] = True
        try:
            return original_local(role)
        finally:
            inside_local[0] = False

    module.profiles = profiles
    module.local_diagnostics = local
    return original_profiles, original_local
