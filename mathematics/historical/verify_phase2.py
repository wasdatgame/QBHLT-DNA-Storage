"""Validate Phase 2 outputs, including stand-alone compact rank proof inputs."""
from collections import Counter
import lzma
import platform
import re
import xml.etree.ElementTree as ET
import numpy as np
import reportlab

from evidence import *
from rank_residual import case

def validate_csv(name):
    f=TABLES/name
    with f.open("rb") as s:
        reader=parse_csv(s.read())
        rows=list(reader)
    require(bool(rows),f"empty {f}")
    return rows

def check_sources():
    n=Counter()
    pinned=Counter()
    for table in sorted(TABLES.glob("SOURCES_*.csv")):
        keys=set()
        for record in validate_csv(table.name):
            path=Path(record["path"])
            require(path.is_file() and path not in keys and path.stat().st_size==int(record["bytes"])
                    and re.fullmatch("[0-9a-f]{64}",record["sha256"]),f"bad source index {path}")
            require(all("heldout" not in p.casefold() for p in path.parts),"protected HELDOUT in exact inputs")
            prior=record["expected_sha256"]
            if prior:
                require(prior==record["sha256"],"unmatched expected hash")
                pinned[table.stem]+=1
            keys.add(path)
        n[table.stem]=len(keys)
    return dict(n),dict(pinned)

def compact_rank():
    found=Counter()
    gold=validate_csv("STAGE2_RANK_CASES.csv")
    with lzma.open(TABLES/"RANK_CASE_INPUTS.jsonl.xz","rt",encoding="utf-8") as f:
        for ln in f:
            o=json.loads(ln)
            m=[int(v,16) for v in o["coeff_hex"]];v=[int(v,16) for v in o["rhs_hex"]]
            require(len(m)==len(v) and all(x.bit_length()<=o["K"] for x in m) and all(b.bit_length()<=360 for b in v),"compact case shape")
            target=range(o["target_start"],o["target_start"]+o["target_length"])
            a=case(m,v,o["K"],target)
            require(a["rank"]==o["expected_rank"] and a["peeled_target"]==o["expected_peeled_target"],"compact case rank/peeling")
            found[o["scope"]]+=1
    require(dict(found)=={"S1_REPRESENTATIVES":6,"S7":2,"S8":16},"compact case count")
    require(len(gold)==54 and all(a["structural_calculation_agrees"]=="True" for a in gold),"Stage2 case evidence")
    losses=[g for g in gold if g["scope"]=="S8" and g["arm"]=="G2a" and g["H"]=="15000"]
    require(len(losses)==8 and all(g["rank"]=="864" and int(g["peeled_target"])<288 and
            g["terminal_degree1_rows"]=="0" and g["terminal_uncovered_unknown"]=="0" for g in losses),"full-rank S8 cases")
    return dict(found)

def checks():
    distributions=validate_csv("DISTRIBUTION_SUMMARY.csv")
    require(sum(x["status"]!="NOT_VERIFIED_EXACT_PMF" for x in distributions)==8,"distribution scope")
    res=validate_csv("RESIDUAL_OBSERVATIONS.csv")
    totals=Counter()
    for a in res:
        totals[a["scope"]]+=int(a["checkpoints"])
        require(sum(int(a[n]) for n in ("zero","one","two","three","four_or_more"))==int(a["n_global"]),"residual count inconsistency")
    require(totals["G2_DESIGN_RECONSTRUCTED"]==25560 and totals["G0_G1_INITIAL"]+totals["G0_G1_DESIGN_EXPANSION"]==34170,"residual cohort counts")
    inds=validate_csv("COVERAGE_SYMBOL_INDEX.csv")
    with np.load(TABLES/"COVERAGE_SYMBOL_DEGREES.npz",allow_pickle=False) as binary:
        hits=binary["degree_counts"]
    require(len(inds)==17180 and hits.shape==(17180,2,864),"global/local vector shape")
    graph_counts=validate_csv("COVERAGE_BY_GRAPH.csv")
    require(len(graph_counts)==17180*5,"coverage by graph count")
    for i,j in enumerate(inds):
        require(int(j["offset"])==i,"binary offset mismatch")
        ll,gg=hits[i]
        for k,vec in enumerate([ll[:288],ll[288:576],ll[576:],gg,ll+gg]):
            z=graph_counts[i*5+k]
            require(z["scope"]==j["scope"] and z["arm"]==j["arm"] and z["graph_key"]==j["graph_key"] and
                    int(z["zero_symbols"])==int(np.count_nonzero(vec==0)) and int(z["total_edges"])==int(vec.sum()),
                    "coverage binary-to-summary mismatch")
    taus=validate_csv("S8_DERIVED_PAIRED_TAU.csv")
    require(len({(r["family"],r["barcode"],r["trial"]) for r in taus})==len(taus)==79872,"S8 paired readback")
    require(Counter((r["tau_G0"]=="INF",r["tau_G2a"]=="INF") for r in taus)==
            Counter({(False,False):79528,(False,True):8,(True,False):97,(True,True):239}),"S8 pairing/read-back mismatch")
    q=validate_csv("BOOTSTRAP_DESCRIPTIVES.csv")
    require(len(q)==2 and all(r["replicates"]=="10000" for r in q),"bootstrap readback")
    for f in (ROOT/"figures").glob("*.svg"):
        root=ET.parse(f).getroot()
        require(root.tag.endswith("svg") and len(list(root.iter()))>20,"invalid vector graphic")
    images=list((ROOT/"figures").glob("*.svg"))
    require(len(images)==8,"vector figure count")
    reports=list(ROOT.glob("*.md"))
    require(len(reports)==8,"required document count")
    for m in reports:
        body=m.read_text(encoding="utf-8")
        require(not any(ord(x)<32 and x not in "\r\n\t" for x in body),"malformed report")
        for a,b in re.findall(r"\]\((?:<([^>]+)>|([^)<]+))\)",body):
            l=(a or b).strip()
            if l.startswith(("https:","#")) or l=="ARTIFACT_MANIFEST.csv" or l=="results/PHASE2_VALIDATION.json":continue
            require((m.parent/l).exists(),f"missing report link {m.name}/{l}")
    return dict(residual_checkpoints=dict(totals),H_graphs=len(inds),S8_paired_units=len(taus),S1_rank_units=len(validate_csv("STAGE1_RANK_RECOMPUTED.csv")),
                compact_rank_proofs=compact_rank(),vector_figures=len(images),markdown_reports=len(reports))

def main():
    result=checks()
    n,pinned=check_sources()
    json_out("PHASE2_VALIDATION.json",dict(status="PASS",**result,source_manifest_counts=n,
                source_entries_matched_expected_sha256=pinned,python=platform.python_version(),
                numpy=np.__version__,reportlab=getattr(reportlab,"Version","unknown")))
    manifest=ROOT/"ARTIFACT_MANIFEST.csv"
    all_files=[]
    for item in sorted(ROOT.rglob("*")):
        if item==manifest or not item.is_file():continue
        with item.open("rb") as s:dig=hashlib.file_digest(s,"sha256").hexdigest()
        all_files.append(dict(relative_path=item.relative_to(ROOT).as_posix(),bytes=item.stat().st_size,sha256=dig))
    with manifest.open("w",encoding="utf-8-sig",newline="") as stream:
        w=csv.DictWriter(stream,fieldnames=["relative_path","bytes","sha256"]);w.writeheader();w.writerows(all_files)
    print(json.dumps(dict(status="PASS",files_in_manifest=len(all_files),generated_bytes=sum(r["bytes"] for r in all_files),**result),ensure_ascii=False))

if __name__=="__main__":
    main()
