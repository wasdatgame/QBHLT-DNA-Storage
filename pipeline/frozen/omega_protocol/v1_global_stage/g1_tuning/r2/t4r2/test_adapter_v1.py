"""Isolated semantic tests, no encoder/decoder or scientific result inputs."""
import ast
import copy
import types
from collections import defaultdict
from pathlib import Path
from diagnostic_adapter_v1 import local_samples, install


def tests(old_code):
    results = []
    def check(name, condition):
        if not condition:
            raise RuntimeError('STOP_ADAPTER_TEST_' + name)
        results.append({'test': name, 'status': 'PASS'})
    def row(bar, weight, seq):
        return dict(barcode=bar, block_type=bar[-1], is_local='0' if bar[-1]=='G' else '1',
                    raw_abundance_weight=weight, sequence=seq)
    source = [row('ACAA','0','a0'), row('ACAA','1.5','a1'), row('ACAG','','g'),
              row('ACAT','2','t'), row('ACAC','3','c')]
    before = copy.deepcopy(source)
    got, count = local_samples(source)
    check('only_nonlocal_G_excluded', count == 1 and set(got) == {'ACAA','ACAT','ACAC'})
    check('local_weights_order_and_zero_preserved', got['ACAA'] == [('a0',0.0),('a1',1.5)])
    check('input_rows_unchanged', source == before)
    for field, value in [('block_type','A'),('is_local','1'),('raw_abundance_weight','1')]:
        bad = copy.deepcopy(source);bad[2][field] = value
        try:local_samples(bad)
        except RuntimeError:check('reject_G_'+field, True)
        else:check('reject_G_'+field, False)
    for value in ['', 'nan', 'inf', '-1']:
        bad = copy.deepcopy(source);bad[0]['raw_abundance_weight'] = value
        try:local_samples(bad)
        except (RuntimeError,ValueError):check('reject_local_'+repr(value), True)
        else:check('reject_local_'+repr(value), False)
    # Execute the unchanged historical reader AST against fixture rows only.
    tree = ast.parse(Path(old_code).read_text('utf-8-sig'))
    fn = next(x for x in tree.body if isinstance(x, ast.FunctionDef) and x.name=='profile_rows')
    ns = {'B':Path('fixture'), 'E':Path('fixture'), 'rows':lambda p:source,
          'defaultdict':defaultdict}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),str(old_code),'exec'),ns)
    check('historical_RB1_local_semantics', got == ns['profile_rows']('RB1',1,'samples'))
    fallback = [row('ACAG','0','g0'), row('ACAG','4','g1'), row('ACAA','2','a')]
    def original(role,r,stage):
        ans=defaultdict(list)
        for x in fallback:ans[x['barcode']].append((x['sequence'],float(x['raw_abundance_weight'])))
        return ans
    expected = original('x',1,'fallback')
    m = types.SimpleNamespace(profiles=original,local_diagnostics=lambda role:None)
    install(m,lambda **kw:None)
    check('fallback_G_weights_and_order_unchanged',m.profiles('x',1,'fallback')==expected)
    check('fallback_not_mutated',fallback[0]['raw_abundance_weight']=='0')
    try:m.profiles('x',1,'samples')
    except RuntimeError as exc:check('samples_outside_local_blocked',str(exc)=='STOP_DIAGNOSTIC_SAMPLES_SCOPE')
    else:check('samples_outside_local_blocked',False)
    return results
