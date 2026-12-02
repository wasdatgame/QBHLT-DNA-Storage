#include <inttypes.h>
#include <float.h>
static void global_load_pmf(const char* path,int k,double* pmf,double* cdf){
 if(!path||!*path||k!=864||sizeof(double)!=8||DBL_MANT_DIG!=53){fprintf(stderr,"[global_loader][FATAL] required global PMF missing or invalid K\n");exit(3);}
 FILE *f=fopen(path,"rb");if(!f){fprintf(stderr,"[global_loader][FATAL] PMF open\n");exit(3);}
 char line[128],expected[128];double sum=0;pmf[0]=0;cdf[0]=0;
 for(int d=1;d<=k;d++){
  unsigned index;uint64_t bits;
  if(!fgets(line,sizeof(line),f)||sscanf(line,"%u %" SCNx64,&index,&bits)!=2){fprintf(stderr,"[global_loader][FATAL] PMF row\n");exit(3);}
  snprintf(expected,sizeof(expected),"%d %016" PRIx64 "\n",d,bits);
  if(index!=(unsigned)d||strcmp(expected,line)!=0){fprintf(stderr,"[global_loader][FATAL] noncanonical PMF\n");exit(3);}
  memcpy(&pmf[d],&bits,8);
  if(!isfinite(pmf[d])||pmf[d]<0){fprintf(stderr,"[global_loader][FATAL] probability\n");exit(3);}
  sum+=pmf[d];cdf[d]=sum;
  if(sum>1.000001){fprintf(stderr,"[global_loader][FATAL] cumulative overflow\n");exit(3);}
 }
 if(fgetc(f)!=EOF||ferror(f)||fabs(sum-1.)>k*DBL_EPSILON){fprintf(stderr,"[global_loader][FATAL] normalization\n");exit(3);}
 fclose(f);cdf[k]=1.; /* Native endpoint assignment only: never renormalize input. */
}
