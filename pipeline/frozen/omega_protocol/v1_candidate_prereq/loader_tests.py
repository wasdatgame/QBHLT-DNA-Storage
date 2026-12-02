from common import *
base=(Q/'native_rsd.pmf').read_bytes().splitlines(keepends=True)
tests={'NaN':b'1 7ff8000000000000\n','Inf':b'1 7ff0000000000000\n','negative':b'1 bff0000000000000\n','sum_not_one':b'1 0000000000000000\n','duplicate_degree':b'2 0000000000000000\n','wrong_K_high':None,'missing_degree':None}
out=[]
for name,v in tests.items():
    path=Q/'invalid_loader_inputs'/(name+'.pmf');path.parent.mkdir(exist_ok=True)
    content=base.copy()
    if v is not None:content[0]=v
    elif name=='wrong_K_high':content.append(b'289 0000000000000000\n')
    else:del content[25]
    path.write_bytes(b''.join(content))
    z=subprocess.run([str(Q/'probe.exe'),pos(path)],cwd=Q,env=env,capture_output=True)
    require(z.returncode==3 and b'[prereq][FATAL]' in z.stderr,'invalid PMF accepted')
    out.append(dict(test=name,exit=z.returncode,reason=z.stderr.decode().strip(),sha256=sha(path)))
table(Q/'PMF_LOADER_REJECTIONS.csv',out)
log('NativeCDFRead','inspect_native.py','Source inputs copied byte-for-byte to relative paths','PASS',{'dump':sha(Q/'native_array_verified/native_cdf.bin')})
log('LoaderRejections','no change','Malformed file probes','PASS',{'report':sha(Q/'PMF_LOADER_REJECTIONS.csv')})

