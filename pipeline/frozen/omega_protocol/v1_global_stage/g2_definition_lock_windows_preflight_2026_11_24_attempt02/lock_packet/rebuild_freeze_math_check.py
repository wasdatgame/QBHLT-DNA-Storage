#!/usr/bin/env python3
"""Rebuild corrected G2 math record from the archived original and actual C loader.
No read/CRC/Peeling/TUNING score access. Requires C11 gcc on host, compiler may vary.
The original PMF generator writes a separate G2_CANDIDATE_MATH_CHECK.json:
this separate generator owns G2_PRE_FREEZE_MATH_CHECK.json.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess,hashlib,struct,json,math
P=Path(__file__).resolve().parent
def sha(data):return hashlib.sha256(data).hexdigest()
src=json.loads((P/'G2_PRE_FREEZE_MATH_CHECK_ORIGINAL.json').read_text(encoding='utf8'))
with TemporaryDirectory() as td:
 exe=Path(td)/'verify_loader'
 cmd=['gcc','-std=c11','-O2','-Wall','-Wextra',str(P/'verify_global_loader.c'),'-lm','-o',str(exe)]
 subprocess.run(cmd,check=True,capture_output=True)
 for name in ['G2a','G2b']:
  item=src['candidates'][name]
  pmf_bytes=(P/item['pmf_file']).read_bytes()
  cdf_bytes=(P/item['cdf_file']).read_bytes()
  assert sha(pmf_bytes)==item['pmf_sha256']
  assert sha(cdf_bytes)==item['cdf_sha256']
  vals=[struct.unpack('>d',bytes.fromhex(line.split()[1]))[0] for line in pmf_bytes.decode('ascii').splitlines()]
  assert len(vals)==864 and all(math.isfinite(x) and x>=0 for x in vals)
  s=0.0
  for x in vals:s+=x
  assert abs(s-1)<864*(2**-52)
  dest=Path(td)/(name+'.cdf')
  p=subprocess.run([str(exe),str(P/item['pmf_file']),str(dest)],check=True,capture_output=True,text=True)
  assert dest.read_bytes()==cdf_bytes
  item['pmf_seq_sum']=s
  item['actual_c_loader_cdf_match']='PASS byte-exact on local Linux x86_64 C11 gcc; Windows encoder not checked'
  item['c_loader_report']=p.stdout.strip()
  item['pmf_fsum']=math.fsum(vals)
src['record_provenance']={
 'record_derived_from':'G2_PRE_FREEZE_MATH_CHECK_ORIGINAL.json (archived unchanged)',
 'corrected_by':'rebuild_freeze_math_check.py',
 'original_generator':'generate_g2_revised_candidates.py (PMF/CDF generation; emits a different check-JSON format)',
 'compiler':'gcc -std=c11 -O2 on local Linux x86_64',
 'verification_scope':'actual C-loader CDF bytes compared to archived CDF; no Windows encoder, read/CRC/Peeling'
}
(P/'G2_PRE_FREEZE_MATH_CHECK.json').write_text(json.dumps(src,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
print('Corrected JSON SHA-256:',sha((P/'G2_PRE_FREEZE_MATH_CHECK.json').read_bytes()))
