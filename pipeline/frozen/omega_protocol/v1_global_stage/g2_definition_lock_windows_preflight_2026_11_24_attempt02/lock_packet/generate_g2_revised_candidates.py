#!/usr/bin/env python3
"""Generate two PRE-FREEZE G2 candidate PMFs, no read/CRC/decoder evaluation.
Exact baseline: G0 native canonical binary64 hex PMF SHA-256 9c9d2dbb...
No usage of TUNING tau or RESERVED/CHECK/HELDOUT data.
"""
from __future__ import annotations
import hashlib
import json
import math
import struct
import sys
from decimal import Decimal, getcontext
from pathlib import Path

BASE_SHA = '9c9d2dbbfa2dce77f91a5541447ed6a4518f170c834bb8a65e40d2f6a8f5a110'
DONOR = tuple(range(5, 11))
CANDIDATES = {'G2a': (Decimal('0.100000000000000000'), {'2': Decimal('1'), '3': Decimal('0')}), 'G2b': (Decimal('0.120000000000000000'), {'2': Decimal('0.5'), '3': Decimal('0.5')})}
getcontext().prec=80


def sha(data: bytes)->str: return hashlib.sha256(data).hexdigest()
def tobits(v:float)->str: return struct.pack('>d',v).hex()
def frombits(v:str)->float: return struct.unpack('>d',bytes.fromhex(v))[0]


def read_baseline(path:Path):
 data=path.read_bytes()
 if sha(data)!=BASE_SHA: raise ValueError('unexpected G0 PMF hash '+sha(data))
 lines=data.decode('ascii').splitlines()
 if len(lines)!=864: raise ValueError('not 864 PMF rows')
 p=[0.0]
 for d,line in enumerate(lines,1):
  parts=line.split(' ')
  if len(parts)!=2 or parts[0]!=str(d) or len(parts[1])!=16: raise ValueError(f'bad PMF row {d}')
  val=frombits(parts[1]);
  if not math.isfinite(val) or val<0: raise ValueError(f'nonfinite p{d}')
  p.append(val)
 return p


def generate(p,targets,eps):
 q=p.copy()
 donor_total=sum(Decimal.from_float(p[d]) for d in DONOR)
 if donor_total <= eps: raise ValueError('donor mass too small')
 for d in DONOR:
  q[d]=float(Decimal.from_float(p[d])*(1-eps/donor_total))
 for dst,multiplier in targets.items():
  d=int(dst)
  q[d]=float(Decimal.from_float(p[d])+eps*multiplier)
 # Baseline binary64 rounds to sum slightly below 1; correct only changed donor d=10.
 q[10] += 1.0-math.fsum(q[1:])
 if any(x<0 or not math.isfinite(x) for x in q) or abs(math.fsum(q[1:])-1)>1e-14: raise ValueError('invalid PMF sum')
 for d in range(1,865):
  if d not in {*DONOR,2,3} and tobits(q[d])!=tobits(p[d]): raise AssertionError('untouched degree changed')
 tvd=math.fsum(abs(q[i]-p[i]) for i in range(1,865))/2
 if abs(tvd-float(eps))>1e-12: raise AssertionError(f'wrong TV {tvd}')
 return q


def write_pmf(q,path):
 data=''.join(f'{d} {tobits(q[d])}\n' for d in range(1,865)).encode('ascii')
 path.write_bytes(data)
 return sha(data)


def load_sim(q):
 # Mirrors global_loader.h sequence sum+=pmf[d];cdf[d]=sum;cdf[864]=1.
 val=0.0;cdf=[0.0]
 for d in range(1,865):
  val+=q[d]
  if val>1.000001: raise ValueError('CDF overflow')
  cdf.append(val)
 if abs(val-1)>864*2**-52: raise ValueError(f'loader normalization failure {val}')
 cdf[864]=1.0
 if any(cdf[d]<cdf[d-1] for d in range(1,865)):raise ValueError('nonmonotone CDF')
 return cdf


def hypergeom_p(d,u,j):
 if j>d or j>u or d-j>864-u: return 0.0
 return math.comb(u,j)*math.comb(864-u,d-j)/math.comb(864,d)


def expectation(p,u,j):
 return 204*math.fsum(p[d]*hypergeom_p(d,u,j) for d in range(1,865))


def main():
 if len(sys.argv)!=3:
  print('usage: generate_g2_candidates.py G0_NATIVE_CANONICAL.pmf OUTPUT_DIRECTORY',file=sys.stderr);sys.exit(2)
 src=Path(sys.argv[1]);dst=Path(sys.argv[2]);dst.mkdir(parents=True,exist_ok=True)
 p=read_baseline(src)
 conf={'status':'PRE_FREEZE_NO_PERFORMANCE_EVALUATION','source_G0_pmf_sha256':BASE_SHA,'donor_degrees':list(DONOR),'moved_probability_mass':'per-candidate-see-epsilon','operation':'remove donor mass proportionally; add fixed mass to recipients; adjust only donor d=10 by floating rounding residual','candidates':{},'theory':{}}
 pmfs={'G0':p}
 for name,(eps,targets) in CANDIDATES.items():
  q=generate(p,targets,eps);fn=dst/f'{name}_LOADER_INPUT.pmf';hashv=write_pmf(q,fn)
  reread=[0.0]+[frombits(line.split(' ')[1]) for line in fn.read_text('ascii').strip().splitlines()]
  if len(reread)!=865 or any(tobits(x)!=tobits(y) for x,y in zip(q,reread)):raise AssertionError('round trip PMF failed')
  cdf=load_sim(reread)
  cdf_bytes=b''.join(struct.pack('<d',x) for x in cdf)
  (dst/f'{name}_CDF_WITH_ZERO.f64le').write_bytes(cdf_bytes)
  conf['candidates'][name]={'epsilon':str(eps),'receiver_weights':{k:str(v) for k,v in targets.items()},'pmf_file':fn.name,'pmf_sha256':hashv,'cdf_file':f'{name}_CDF_WITH_ZERO.f64le','cdf_sha256':sha(cdf_bytes),'sum_pmf_fsum':math.fsum(q[1:]),'sum_pmf_sequential':sum(q[1:]),'mean_degree':sum(d*q[d] for d in range(1,865)),'p2':q[2],'p3':q[3],'p5_10':math.fsum(q[5:11]),'tvd':math.fsum(abs(q[d]-p[d]) for d in range(1,865))/2,'min_mass':min(q[1:]),'max_mass':max(q[1:]),'CDF_last':cdf[-1],'loader_round_trip':'PASS by Python loader-simulation, actual C loader not yet executed'}
  pmfs[name]=q
 for u in [819,798,700,600,300]:
  conf['theory'][str(u)]={name:{'expected_residual_degree_1_full_204':expectation(pmf,u,1),'expected_residual_degree_2_full_204':expectation(pmf,u,2)} for name,pmf in pmfs.items()}
 out=dst/'G2_CANDIDATE_MATH_CHECK.json';out.write_text(json.dumps(conf,indent=2,ensure_ascii=False)+'\n')
 for name,entry in conf['candidates'].items():print(name,'PMF',entry['pmf_sha256'],'CDF',entry['cdf_sha256'],'mean',entry['mean_degree'],'TVD',entry['tvd'])
 print('math check:',out)

if __name__=='__main__': main()
