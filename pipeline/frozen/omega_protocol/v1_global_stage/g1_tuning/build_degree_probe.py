from support import *
def main():
    src=E/'global_build/RSD_B_global.c';verified(src,'e3f52bbca4da75135f2cb9b49b1515fea679d7ccbc9cd99239763369a18b0750')
    code='''#define main frozen_encoder_main
#include "../global_build/RSD_B_global.c"
#undef main
int main(int argc,char **argv){
 if(argc!=3)return 3;
 double p[865]={0},c[865]={0}; global_load_pmf(argv[1],864,p,c);
 uint32_t base_seed=(uint32_t)strtoul(argv[2],NULL,10);
 uint32_t fixed_degree_rng=mix32(base_seed ^ 0xD1B54A35u);
 if(!fixed_degree_rng) fixed_degree_rng=1u;
 for(int i=0;i<204;i++)printf("%d\\n",sample_degree_from_cdf_checked(c,864,xs01(&fixed_degree_rng),"global"));
 return 0;
}
'''
    p=P/'degree_replay_probe.c'
    with p.open('x',encoding='utf8',newline='\n') as f:f.write(code)
    gcc=C/'gcc.exe';h='da7f5cee1bea2903bb76512312fda5d025dc2259e7fba3b9dbac82118e868600'
    run_aux([pos(gcc),'-std=c99','-O2','-o',pos(P/'degree_replay_probe.exe'),pos(p),'-lm'],P/'probe_build',gcc,h)
    put(P/'G1_DEGREE_REPLAY_PROBE.json',dict(scope='Source compiler only; no scientific encoding or degree draws executed',source=str(p),source_sha256=sha(p),exe_sha256=sha(P/'degree_replay_probe.exe'),included_original_source_sha256=sha(src),compiler_sha256=h,functions_reused=['mix32','xs01','sample_degree_from_cdf_checked','global_load_pmf'],source_rng_initialization_lines=[1668,1669],subset_pairs=[dict(r=1,prefix=g) for g in ['ACA','ACG','ACT','AGA']],conditional_extra='Every successful G1 pair identical to G0'))
    print('DEGREE_REPLAY_PROBE BUILT; scientific children 0')
if __name__=='__main__':main()
