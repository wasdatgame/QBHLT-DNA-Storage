"""Section 8 confirmation statistics for frozen, normalized ledgers. No experiment entry point."""
import importlib.util
from collections import Counter
from hashlib import sha256
from pathlib import Path

_CORE = Path(__file__).resolve().parent / 'nine_originals' / 'section7_analysis.py'
_CORE_SHA256 = 'dc3e5a7206ccc77553e08a2b76350418362084b47bef4f0025eb01732d483dce'
if sha256(_CORE.read_bytes()).hexdigest() != _CORE_SHA256:
    raise ValueError('STOP_CONFIRMATION_ANALYSIS_DEPENDENCY_HASH')
_SPEC = importlib.util.spec_from_file_location('frozen_section7_arithmetic', _CORE)
core = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(core)

PREFIXES = tuple('ACA ACG ACT AGA AGC AGT ATC ATG CAC CAG CAT CGA CGT CTA CTC CTG GAC GAG GAT GCA GCT GTA GTC GTG TAC TAG TCA TCG TCT TGA TGC TGT'.split())
INDEX_SHA256 = '5b3c078b53ea5f1a56a56ed45340668d8650da1fa6eda31a703d0e6ceb5be03c'
KEYS = tuple((r, p, p+b, t) for r in range(1, 65) for p in PREFIXES for b in 'ATC' for t in range(1, 14))


def analyze_confirmation(observations, encoding, ceilings, index_bytes, h_last, *,
                         paired_audit_pass, local_identity_pass,
                         extension_trigger_and_common_prefix_pass=False):
    """Consume only adjudicated G2CONFIRM1 tables from the eventual approved normalizer."""
    import json

    core.check(sha256(index_bytes).hexdigest() == INDEX_SHA256, 'confirmation draw hash')
    core.check(paired_audit_pass is True and local_identity_pass is True, 'confirmation pairing/local evidence')
    draws = [json.loads(row) for row in index_bytes.splitlines()]
    result = core.analyze(observations, encoding, ceilings, KEYS, PREFIXES,
                          draws, h_last, True, extension_trigger_and_common_prefix_pass)
    tuning_gate = result['gate']
    if tuning_gate == 'STOP_TUNING_NEW_ENCODING_OR_CEILING_LOSS':
        result['gate'] = 'STOP_CONFIRMATION_NEW_ENCODING_OR_CEILING_LOSS'
        return result
    if tuning_gate == 'EXPANSION_REQUIRED_FOR_BOTH_ARMS':
        return result

    reaches = {arm: result['arms'][arm]['H090'] is not None for arm in core.ARMS}
    result['H090_reached'] = reaches
    if all(reaches.values()):
        result['delta_confirmation'] = result.pop('delta_TUNING')
    else:
        result['delta_confirmation'] = core.delta_against_G0(
            0 if reaches['G0'] else None, 0 if reaches['G2a'] else None)
        positions = {p: i for i, p in enumerate(PREFIXES)}
        histograms = {arm: [Counter() for _ in PREFIXES] for arm in core.ARMS}
        for arm in core.ARMS:
            for key, tau in observations[arm].items():
                histograms[arm][positions[key[1]]][tau] += 1
        result['bootstrap'] = core.bootstrap(histograms, draws, h_last)

    supported = reaches['G2a'] and result['bootstrap']['upper_strictly_below_zero']
    result['gate'] = 'CONFIRMATION_SUPERIORITY_CRITERIA_MET' if supported else 'CONFIRMATION_IMPROVEMENT_NOT_ESTABLISHED'
    return result

