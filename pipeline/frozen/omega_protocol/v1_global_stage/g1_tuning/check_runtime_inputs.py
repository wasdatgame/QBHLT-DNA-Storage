from preflight import P,E,put,sha
from pathlib import Path
import json
def main():
    prep=E/'g1_tuning_preparation_v1';b=json.loads((prep/'INPUT_BINDING.json').read_text(encoding='utf-8-sig'))
    expected=(prep/'INPUT_BINDING.sha256').read_text().strip()
    if sha(prep/'INPUT_BINDING.json')!=expected:raise RuntimeError('STOP_G1_TUNING_IDENTITY_MISMATCH')
    findings=[]
    for p,h in b['protected_input_hashes'].items():
        if 'heldout' in p.lower() or 'v1_finalist_prep' in p.lower():raise RuntimeError('STOP_FORBIDDEN_RUNTIME_INPUT')
        actual=sha(p) if Path(p).is_file() else None
        findings.append(dict(path=p,expected=h,actual=actual,status='PASS' if actual==h else 'MISMATCH'))
    ok=all(x['status']=='PASS' for x in findings)
    put('G1_RUNTIME_INPUT_INTEGRITY.json',dict(status='PASS' if ok else 'STOP_G1_TUNING_IDENTITY_MISMATCH',source_binding_sha256=expected,files=findings))
    if not ok:raise RuntimeError('STOP_G1_TUNING_IDENTITY_MISMATCH')
    decoder=E/'deff_build/decoding_file_deff.py'
    fallback=Path(b['decoder_templates']['fallback']['path']).with_suffix('.cpp')
    put('G1_DECODER_D1_PATH_REVIEW.json',dict(status='PASS',result='NO_GLOBAL_DEGREE_2_MINIMUM_ASSUMPTION_FOUND',method='STATIC_CODE_READ_ONLY',reviewed_files={str(decoder):sha(decoder),str(fallback):sha(fallback)},findings=[
      {'file':str(decoder),'lines':[76,122],'finding':'H parsing retains source columns 1..K_total; no row degree restriction.'},
      {'file':str(decoder),'lines':[183,194],'finding':'File-level equations require all neighbors within target block. This is a block-locality check, not a global degree minimum or global-specific singleton branch.'},
      {'file':str(decoder),'lines':[125,156],'finding':'Ordinary peeling queues all singleton equations uniformly; no global/local distinction.'},
      {'file':str(fallback),'lines':[314,346],'finding':'Context maps all H source columns, including singleton global equations.'},
      {'file':str(fallback),'lines':[874,887],'finding':'Matched folder and file rows become equations unless missing or empty; singleton rows admitted.'},
      {'file':str(fallback),'lines':[794,828],'finding':'Generic peeling queues singleton equations, including global degree 1. There is no special global-row filter or assumption degree>=2.'}],decoder_modified=False,experiments_run=False))
    print(json.dumps({'runtime_input_files':len(findings),'integrity':'PASS','decoder_static_review':'PASS'}))
if __name__=='__main__':main()
