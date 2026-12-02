from common import *
import difflib
import bounded
src=SRC.read_bytes(); text=src.decode('utf8'); newline='\r\n' if '\r\n' in text else '\n'
text=text.replace('\r\n','\n')
def sub(a,b):
    global text
    require(text.count(a)==1,'build context: '+a);text=text.replace(a,b)
# Environment bindings validated at the scientific invocation layer.
sub('static int encode_local_block(','''#include "pmf_loader.h"
static int encode_local_block(''')
sub('    build_rsd(pmf_loc, cdf_loc, K, B[0].c, B[0].delta);','''    const char *custom_local_pmf=getenv("PREREQ_LOCAL_PMF");
    if (custom_local_pmf) load_local_pmf(custom_local_pmf,K,pmf_loc,cdf_loc);
    else build_rsd(pmf_loc, cdf_loc, K, B[0].c, B[0].delta);''')
# Counter output for arm B: the selected graph is the first BP-success graph.
sub('    for(int graph_attempt = 0;', '''    const char *diag_path=getenv("PREREQ_DIAGNOSTIC");
    FILE *diag = diag_path ? fopen(diag_path,"a") : NULL;
    if(diag_path && !diag) prereq_die("diagnostic output");
    unsigned long long all_attempt[289]={0},all_pass[289]={0},all_accept[289]={0};
    for(int graph_attempt = 0;''')
sub('        int graph_complete = 1;','''        unsigned long long attempt[289]={0},pass[289]={0},accepted_by_d[289]={0};
        int graph_complete = 1;''')
sub('                int *idxs = tmp_idxs[accepted];','''                if(diag){ attempt[d]++; all_attempt[d]++; }
                int *idxs = tmp_idxs[accepted];''')
sub('                bits_to_bin_string(bits, DROPLET_BITS, drop_line);','''                if(diag){ pass[d]++; all_pass[d]++; }
                bits_to_bin_string(bits, DROPLET_BITS, drop_line);''')
sub('                strcpy(tmp_drop_lines[accepted], drop_line);','''                if(diag){ accepted_by_d[d]++; all_accept[d]++; }
                strcpy(tmp_drop_lines[accepted], drop_line);''')
sub('                    best_score = score;', '''                    if(diag){
                        for(int degree=1;degree<=K;degree++)
                            fprintf(diag,"SELECTED,%d,%u,%d,%d,%llu,%llu,%llu\\n",b->offset,b->rng_deg,graph_attempt+1,degree,attempt[degree],pass[degree],accepted_by_d[degree]);
                    }
                    best_score = score;''')
sub('    if(success_candidate_count <= 0 || best_graph_attempt < 0){','''    if(diag){
        int searched=best_graph_attempt>=0 ? best_graph_attempt+1 : max_graph_attempts;
        for(int degree=1;degree<=K;degree++)
            fprintf(diag,"ALL,%d,%u,%d,%d,%llu,%llu,%llu\\n",b->offset,b->rng_deg,searched,degree,all_attempt[degree],all_pass[degree],all_accept[degree]);
        fclose(diag);
    }
    if(success_candidate_count <= 0 || best_graph_attempt < 0){''')
out=Q/'candidate_encoder_B.c';out.write_bytes(text.replace('\n',newline).encode())
(Q/'encoder_B.diff').write_text(''.join(difflib.unified_diff(src.decode().splitlines(True),out.read_text('utf8').splitlines(True),fromfile=str(SRC),tofile=str(out))),'utf8')
cmd=['gcc','-std=c99','-O2','-o', 'candidate_encoder_B.exe','candidate_encoder_B.c','-lm'];build(cmd)
# Diagnostic harness calls original build_rsd and the custom loader. Raw binary arrays
# are in memory order, indexed 0..K, on this little-endian binary64 platform.
probe=Q/'probe.c'
probe.write_text('#define main native_main\n#include "candidate_encoder_B.c"\n#undef main\n'+r'''
int main(int argc,char**argv){
    double pmf[289]={0},cdf[289]={0};
    if(argc==1)build_rsd(pmf,cdf,288,0.025,0.1);
    else load_local_pmf(argv[1],288,pmf,cdf);
    for(int i=0;i<=288;i++){
        uint64_t p,c;memcpy(&p,pmf+i,8);memcpy(&c,cdf+i,8);
        printf("%d %016" PRIx64 " %016" PRIx64 "\n",i,p,c);
    }
    return 0;
}''','utf8')
build(['gcc','-std=c99','-O2','-o','probe.exe','probe.c','-lm'])
def probe_run(*args):return subprocess.run([str(Q/'probe.exe'),*args],cwd=Q,env=env,capture_output=True)
native=probe_run();require(native.returncode==0,'native array diagnostic')
vals=[s.split() for s in native.stdout.decode().splitlines()]
def pf(name,bits):
    p=Q/name;p.write_bytes(''.join(f'{i} {v}\n' for i,v in enumerate(bits,1)).encode());return p
pmf=pf('native_rsd.pmf',[v[1] for v in vals[1:]])
custom=probe_run(pmf.name)
require(custom.returncode==0 and native.stdout==custom.stdout,'STOP_CUSTOM_PMF_ARRAY_MISMATCH')
(Q/'GATE1_BINARY64.txt').write_bytes(native.stdout)
def binary(idx):return b''.join(struct.pack('<Q',int(v[idx],16)) for v in vals)
def total(idx):
    a=0.
    for z in struct.iter_unpack('<d',binary(idx)):a+=z[0]
    return a.hex()
put(Q/'GATE1.json',dict(status='BIT_IDENTICAL',representation='CDF',endianness='little',indices='0..288; 0 is sentinel',pmf_sha256=digest(binary(1)),sampler_array_sha256=digest(binary(2)),cdf_binary64_sum=total(2),pmf_binary64_sum=total(1),file_sha256=sha(pmf),native_custom_per_element_file_sha256=sha(Q/'GATE1_BINARY64.txt'),normalization='ascending binary64 sum; |sum-1| <= 288*DBL_EPSILON, intermediate CDF <= 1, native endpoint clamp only',uniform='first degree d with u <= cdf[d], u=(xs32>>8)/2^24',period_certificate={str(q):bounded.power(bounded.period//q) for q in bounded.factors}))
log('Gate1','PMF loader and native array probe','binary64 native/export/readback','PASS',{'CDF':digest(binary(2))})

