"""Print-ready vector figures from the Phase 2 tables (ReportLab SVG backend)."""
from collections import Counter, defaultdict
import math
from reportlab.graphics import renderSVG
from reportlab.graphics.shapes import Circle, Drawing, Line, PolyLine, Rect, String
from reportlab.lib.colors import HexColor, white
from evidence import *

FIGURES=ROOT/"figures"
FIGURES.mkdir(exist_ok=True)
PALETTE=["#206886","#BB4829","#5D4992","#4E7837","#7B651F"]
FG=HexColor("#202933")
GRID=HexColor("#D7DFE5")

def txt(d,x,y,s,n=11,align="start",strong=False,color=FG):
    d.add(String(x,y,s,fontName="Helvetica-Bold" if strong else "Helvetica",
                 fontSize=n,textAnchor=align,fillColor=color))

def axis(title,sub,xlabel,ylabel,xdomain,ydomain,xticks,yticks):
    W,H=815,435
    d=Drawing(W,H)
    d.add(Rect(0,0,W,H,fillColor=white,strokeColor=None))
    x0,x1,y0,y1=88,W-32,62,H-96
    def X(x):return x0+(x-xdomain[0])/(xdomain[1]-xdomain[0])*(x1-x0)
    def Y(y):return y0+(y-ydomain[0])/(ydomain[1]-ydomain[0])*(y1-y0)
    txt(d,24,H-28,title,19,strong=True)
    txt(d,25,H-48,sub,10)
    txt(d,x0,y1+11,ylabel,10,strong=True)
    txt(d,(x0+x1)/2,18,xlabel,11,align="middle")
    for x,label in xticks:
        d.add(Line(X(x),y0,X(x),y1,strokeColor=GRID,strokeWidth=.5))
        txt(d,X(x),y0-16,label,10,"middle")
    for y,label in yticks:
        d.add(Line(x0,Y(y),x1,Y(y),strokeColor=GRID,strokeWidth=.65))
        txt(d,x0-8,Y(y)-3,label,10,"end")
    d.add(Line(x0,y0,x1,y0,strokeColor=FG,strokeWidth=.8))
    d.add(Line(x0,y0,x0,y1,strokeColor=FG,strokeWidth=.8))
    return d,X,Y

def lin_plot(name,title,sub,xl,yl,series,xd,yd,xt,yt,*,step=False,markers=False,ref=None,legend_width=140):
    d,X,Y=axis(title,sub,xl,yl,xd,yd,xt,yt)
    if ref is not None:
        d.add(Line(X(xd[0]),Y(ref),X(xd[1]),Y(ref),strokeColor=HexColor("#78818A"),strokeDashArray=[3,3]))
    for idx,(label,coords) in enumerate(series.items()):
        col=HexColor(PALETTE[idx]); shape=[]
        for pos,(x,y) in enumerate(coords):
            if step and pos:
                shape.extend((X(x),Y(coords[pos-1][1])))
            shape.extend((X(x),Y(y)))
            if markers:d.add(Circle(X(x),Y(y),2.45,strokeWidth=.5,strokeColor=white,fillColor=col))
        if not markers: d.add(PolyLine(shape,strokeColor=col,strokeWidth=2.0,strokeDashArray=[6,3] if idx>=2 else None))
        xleg=100+idx*legend_width
        d.add(Line(xleg,361,xleg+12,361,strokeColor=col,strokeWidth=2))
        txt(d,xleg+15,358,label,9)
    renderSVG.drawToFile(d,str(FIGURES/name))

def bars(name,title,sub,xl,yl,series,bins,ymax,yticks):
    n=len(bins)
    d,X,Y=axis(title,sub,xl,yl,(-.5,n-.5),(0,ymax),list(enumerate(bins)),yticks)
    pad=.37
    for s,(label,ys) in enumerate(series.items()):
        col=HexColor(PALETTE[s])
        dx=2*pad/len(series)
        for k,y in enumerate(ys):
            x1,x2=X(k-pad+dx*s),X(k-pad+dx*(s+1))
            d.add(Rect(x1,Y(0),x2-x1,Y(y)-Y(0),strokeColor=None,fillColor=col))
        xleg=100+s*145
        d.add(Rect(xleg,357,10,8,fillColor=col,strokeColor=None))
        txt(d,xleg+14,357,label,9)
    renderSVG.drawToFile(d,str(FIGURES/name))

def main():
    ds=rows(TABLES/"DISTRIBUTION_ANALYSIS.csv","plotted distribution")
    bins=[(d,d) for d in range(1,11)]+[(11,32),(33,64),(65,128),(129,864)]
    labels=[str(i) if i==j else f"{i}-{j}" if j<864 else ">128" for i,j in bins]
    for layer,names in [("Local",("RSD","RB1","LOCAL_G1","LOCAL_G2")),("Global",("G0","GLOBAL_G1","G2a","G2b"))]:
        series={}
        for name in names:
            z={int(t["degree"]):float(t["nominal_p"]) for t in ds if t["candidate"]==name}
            series[name]=[100*sum(z.get(d,0) for d in range(lo,hi+1)) for lo,hi in bins]
        bars(f"{layer.lower()}_degree_mass.svg",f"{layer} nominal probability mass","Early Local G1/G2 and Global candidates use separate domains.",
            "Nominal degree or degree interval","Probability (%)",series,labels,60,[(i,str(i)) for i in range(0,61,10)])
    cf=rows(TABLES/"COVERAGE_ANALYSIS.csv","plotted coverage")
    order=[("G2_DESIGN","G0","design G0"),("G2_DESIGN","G2a","design G2a"),("G2_DESIGN","G2b","design G2b"),
           ("S7","G0","S7 G0"),("S7","G2a","S7 G2a"),("S8","G0","S8 G0"),("S8","G2a","S8 G2a")]
    rr=[next(x for x in cf if (x["scope"],x["arm"],x["layer"])==(s,a,"GLOBAL")) for s,a,_ in order]
    bars("global_coverage.svg","Global-only uncovered source symbols","All selected complete H graphs in these groups. Combined local + global coverage is separate.",
         "Cohort and global law","Uncovered per million symbol positions",
         {"Realized":[float(x["p_uncovered"])*1e6 for x in rr],"Uniform nominal":[float(x["nominal_iid_P_uncovered"])*1e6 for x in rr],
          "Uniform given row degrees":[float(x["degree_conditioned_uniform_P_uncovered"])*1e6 for x in rr]},
         [z[2] for z in order],200,[(i,str(i)) for i in range(0,201,50)])
    th=rows(TABLES/"RESIDUAL_DEGREE_ANALYSIS.csv","plotted theoretical residuals")
    series={a:[(int(r["unknown_symbols"]),float(r["E_R1"])) for r in th if r["candidate"]==a] for a in ["G0","GLOBAL_G1","G2a","G2b"]}
    lin_plot("global_residual_theory.svg","Global degree-one rows under uniform residuals",
             "204 rows. Points are grid evaluations of the hypergeometric mixture.",
             "Symbols still unknown (of 864)","Expected residual degree-one rows",series,(0,864),(0,90),
             [(i,str(i)) for i in (0,216,432,648,864)],[(i,str(i)) for i in range(0,91,15)])
    ob=rows(TABLES/"RESIDUAL_OBSERVATIONS.csv","plotted observed residuals")
    obs={a:[(int(t["H"]),float(t["E_R1_per_checkpoint"])) for t in ob if t["scope"]=="G2_DESIGN_RECONSTRUCTED" and t["arm"]==a] for a in ["G0","G2a","G2b"]}
    lin_plot("design_observed_residual.svg","Degree-one Global rows in the design replay records",
             "Recorded row IDs, removing the Stage 1 closure. 568 Stage 1 failures per arm and checkpoint.",
             "Additional read budget H","Residual degree-one rows per checkpoint",obs,(1000,15000),(0,12),
             [(i,str(i//1000)+"k") for i in (1000,3000,5000,7000,9000,11000,13000,15000)],[(i,str(i)) for i in range(0,13,2)])
    curves=rows(TABLES/"RECOVERY_AND_COST_CURVES.csv","plotted recovery curve")
    keys=[("S8","G0"),("S8","G2a"),("S7","G0"),("S7","G2a")]
    cd={s+" "+a:[(int(t["H"]),100*float(t["P"])) for t in curves if (t["context"],t["arm"])==(s,a)] for s,a in keys}
    lin_plot("s7_s8_recovery_curves.svg","Observed recovery curves at the frozen read grid",
             "§7 tuning and §8 confirmation have distinct seeds and purposes. Each curve uses 79,872 units.",
             "Additional read budget H","Recovered units (%)",cd,(0,15000),(0,100),
             [(i,str(i//1000)+"k") for i in range(0,15001,3000)],[(i,str(i)) for i in (0,20,40,60,80,90,100)],step=True,ref=90)
    bs=rows(TABLES/"BOOTSTRAP_DESCRIPTIVES.csv","plotted bootstrap intervals")
    boot_hist=[]; line={}
    for context,base in [("S7",S7),("S8",S8)]:
        rr=rows(base/"independent_review_01/BOOTSTRAP_REPLICATES.csv","frozen bootstrap replicates for figure")
        hist=Counter(10*math.floor(float(x["delta"])/10) for x in rr)
        for ll,c in sorted(hist.items()):boot_hist.append(dict(context=context,lo_read=ll,hi_read=ll+10,n=c))
        line[context]=hist
    mn=min(min(v) for v in line.values());mx=max(max(v) for v in line.values())
    ymax=500*math.ceil(max(max(v.values()) for v in line.values())/500)
    line={a:[(x+5,z[x]) for x in range(mn,mx+1,10)] for a,z in line.items()}
    lin_plot("bootstrap_distribution.svg","Stored paired-prefix bootstrap distributions",
             "One plotted value per 10-Read bin. The H90 grid point is recomputed within the frozen replicates.",
             "G2a minus G0 expected reads","Bootstrap replicate count",line,(mn,mx+10),(0,ymax),
             [(i,str(i)) for i in range(20*math.ceil(mn/20),mx+11,20)],[(i,str(i)) for i in range(0,ymax+1,500)])
    csv_out("BOOTSTRAP_HISTOGRAM.csv",boot_hist)
    s1=rows(TABLES/"STAGE1_RANK_RECOMPUTED.csv","plotted S1 Stage1 rank and peeling")
    series={a:[(int(z["rank"]),int(z["peeled_target"])) for z in s1 if z["scope"]=="S1_288_PAIRED" and z["arm"]==a]
            for a in ["RSD_G0_B","RB1_G0_B"]}
    low=min(min(i for i,j in v) for v in series.values())
    lin_plot("stage1_rank_vs_peeling.svg","Stage 1 rank and degree-one closure can diverge",
             "288 paired units per local policy. Some points overlap; all points are included.",
             "GF(2) rank out of 288","Target symbols peeled out of 288",series,(min(270,low),289),(0,295),
             [(i,str(i)) for i in range(5*math.ceil(min(270,low)/5),289,5)],[(i,str(i)) for i in (0,48,96,144,192,240,288)],markers=True)

if __name__=="__main__":
    main()
