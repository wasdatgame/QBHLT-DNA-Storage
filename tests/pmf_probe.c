#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "pmf_loader.h"
#include "global_loader.h"

int main(int argc, char **argv) {
    double pmf[865], cdf[865];
    int k;
    if (argc != 4) return 2;
    if (strcmp(argv[1], "local") == 0) {
        k = 288;
        load_local_pmf(argv[2], k, pmf, cdf);
    } else if (strcmp(argv[1], "global") == 0) {
        k = 864;
        global_load_pmf(argv[2], k, pmf, cdf);
    } else {
        return 2;
    }
    FILE *out = fopen(argv[3], "wb");
    if (!out) return 3;
    size_t written = fwrite(cdf, sizeof *cdf, k + 1, out);
    return fclose(out) != 0 || written != (size_t) (k + 1);
}
