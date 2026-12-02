/* Candidate-stage copy only. Canonical PMF: degree, space, 16 hex digits. */
#include <ctype.h>
#include <inttypes.h>
#include <float.h>
static void prereq_die(const char *why) {
    fprintf(stderr, "[prereq][FATAL] %s\n", why);
    exit(3);
}
static void load_local_pmf(const char *path, int k, double *pmf, double *cdf) {
    FILE *fp=fopen(path,"rb");
    if (!fp || sizeof(double)!=8 || DBL_MANT_DIG!=53 || k!=288)
        prereq_die("invalid PMF file or binary64/K");
    char line[128], expected[128];
    double acc=0;
    cdf[0]=0.0;
    for(int d=1;d<=k;d++) {
        unsigned degree; uint64_t bits;
        if (!fgets(line,sizeof(line),fp) || sscanf(line,"%u %" SCNx64,&degree,&bits)!=2)
            prereq_die("missing or malformed degree");
        snprintf(expected,sizeof(expected),"%d %016" PRIx64 "\n",d,bits);
        if (degree!=(unsigned)d || strcmp(line,expected)!=0)
            prereq_die("noncanonical, missing or duplicate degree");
        memcpy(&pmf[d],&bits,8);
        if (!isfinite(pmf[d]) || pmf[d]<0) prereq_die("invalid probability");
        acc+=pmf[d]; cdf[d]=acc;
        if(d<k && acc>1.) prereq_die("CDF exceeds one before endpoint");
    }
    if (fgetc(fp)!=EOF || ferror(fp) || fabs(acc-1.0)>k*DBL_EPSILON)
        prereq_die("K or raw normalization invalid");
    fclose(fp);
    cdf[k]=1.0; /* native sampler's endpoint assignment; no rescaling */
}

