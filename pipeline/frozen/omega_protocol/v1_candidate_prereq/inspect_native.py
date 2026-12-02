from gates import *
import bounded
w=Q/'native_array_verified';w.mkdir()
(w/'probe.gdb').write_text('set pagination off\nset confirm off\ntbreak *sample_degree_from_cdf_checked\nrun\nif $edx != 288\nquit 91\nend\ndump binary memory native_cdf.bin $rcx ($rcx+2312)\nquit 0\n','ascii')
c=profile('NATIVE_RSD_GATE','B',1,'ACA',1,'NATIVE_RSD');m=obj(refdir('B',1,'ACA')/'logs/encoder.json');args=m['argv'];e=environment(c,w);check_call(c,'encoder',args,e,c.copy(),EX)
for i,s in enumerate('ATC',1):
    p=refdir('B',1,'ACA')/f'source_ACA{s}.txt'; dest=w/f'in{i}.txt';shutil.copyfile(p,dest);require(sha(p)==sha(dest),'source copy');setarg(args,f'--input{i}',dest.name)
with (w/'gdb.log').open('xb') as f:
    p=subprocess.run([str(C/'gdb.exe'),'-q','-nx','-batch','-x','probe.gdb','--args',*args],cwd=w,env=e,stdout=f,stderr=subprocess.STDOUT)
require(p.returncode==0 and sha(w/'native_cdf.bin')==obj(Q/'GATE1.json')['sampler_array_sha256'],'STOP_CUSTOM_PMF_ARRAY_MISMATCH')
print('FROZEN BINARY IN-MEMORY CDF VERIFIED')

