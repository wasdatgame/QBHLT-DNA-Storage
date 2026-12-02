"""Compare the archived baseline including and excluding two documented failures."""
from fractions import Fraction
from evidence import *
from performance import file_tau, expect, OLD

def main():
    out=[]
    excluded={(21,"TCG"),(49,"GAG")}
    for arm in ("RSD_A","RSD_B"):
        content=file_tau(OLD/(arm+"_TAU.csv"),"baseline cohort sensitivity")
        require(len(content)==79872,"baseline full roster")
        require(all(v==16 for k,v in content.items() if k[:2] in excluded),"baseline failure crosswalk")
        for definition,group in (("FULL_ROSTER_INF",list(content.values())),
                                 ("EARLY_SUCCESSFUL_ENCODING_ROSTER",[v for k,v in content.items() if k[:2] not in excluded])):
            n=len(group)
            require(n==(79872 if definition=="FULL_ROSTER_INF" else 79794),"baseline group size")
            h=next(k for k in range(16) if sum(v<=k for v in group)*10>=9*n)
            expectation=Fraction(sum(expect(v,h) for v in group),n)
            out.append(dict(arm=arm,scope=definition,units=n,recovered_at_H5000=sum(v<=5 for v in group),
                            threshold=(9*n+9)//10,H090=1000*h,E_at_H090=float(expectation),E_read_exact=str(expectation)))
    csv_out("BASELINE_ROSTER_DEMONSTRATION.csv",out)
    finish_sources("BASELINE_ROSTER")
if __name__=="__main__":
    main()
