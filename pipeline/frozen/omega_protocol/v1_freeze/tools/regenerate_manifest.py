"""Freeze Gate F1 only: independently generate seeds; never run experiment code."""
from pathlib import Path
import hashlib, csv, io, json
O = Path(__file__).resolve().parents[1]
MD_HASH = 'c39a1b062a79f1274bb6478f06516a43cdaa8b197d29b2f36eb006938e115b09'
CSV_HASH = '234bc802519f488882731f6cc32976e2858331987106940ae4be5f1321371aea'
MASK = (1 << 32) - 1
OLD_BASES = [42,3916885990,645680051,3933146238,2919179191,2923064805,3292375497,
4057494313,1799332218,2111281688,696358772,1982676962,1218451227,4097442612,
1542831053,1345721263,42544309,1294316245,2400023562,2415994684,3399413620]

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def local_values(base):
    masters = [(base + 1009*i) & MASK for i in range(1,33)]
    derived = []
    for master in masters:
        for j in (1,2,3):
            h = (master ^ ((0x85EBCA6B*j) & MASK)) or 1
            derived.extend((((h+k) & MASK) or 1) for k in range(5))
    return masters, derived

def generate():
    # No expected CSV or reference values are inputs to this function.
    historical_local = {x for b in OLD_BASES for x in local_values(b)[1]}
    historical_global = {444+1009*i for i in range(1,33)}
    accepted = {'LOCAL':set(), 'GLOBAL':set(), 'SAMPLING':set()}
    rows, rejected = [], []

    def candidate(area, ns, r, t, base_label):
        retry = 0
        registry = accepted['SAMPLING' if ns == 'BOOT' else ns]
        while True:
            label = base_label if retry == 0 else f'{base_label}-R{retry}'
            value = int.from_bytes(hashlib.sha256(label.encode('ascii')).digest()[:4], 'big') or 1
            reasons = []
            if ns == 'LOCAL':
                masters, values = local_values(value)
                if 0 in masters: reasons.append('zero master')
                if len(set(values)) != 480: reasons.append('within family duplicate')
                if set(values) & historical_local: reasons.append('historical LOCAL collision')
            elif ns == 'GLOBAL':
                values = [(value+1009*i) & MASK for i in range(1,33)]
                if 0 in values: reasons.append('zero gseed')
                if set(values) & historical_global: reasons.append('historical GLOBAL collision')
            else:
                values = [value]
            if set(values) & registry: reasons.append('accepted same-purpose collision')
            if reasons:
                # Crucially no registry mutation for a rejected candidate.
                rejected.append(dict(base_label=base_label, candidate_label=label, reasons=reasons))
                retry += 1
                continue
            registry.update(values)
            rows.append([area, ns, r, t, base_label, label, value])
            break

    for area, count in [('PILOT',3),('TUNING',64),('HELDOUT',64)]:
        for ns in ('LOCAL','GLOBAL'):
            for r in range(1,count+1):
                candidate(area,ns,r,'',f'OMEGA-{area}-{ns}-{r:03d}')
        for r in range(1,65):
            for t in range(1,65):
                candidate(area,'SAMPLING',r,t,f'OMEGA-{area}-SAMPLING-r{r:03d}-t{t:03d}')
    candidate('ANALYSIS','BOOT',1,'','OMEGA-BOOT-001')
    return rows, rejected, {k:len(v) for k,v in accepted.items()}, len(historical_local)

def main():
    for name,h in [('Omega_Baseline_Evaluation_Protocol_v1.md',MD_HASH),('seed_manifest_expected.csv',CSV_HASH)]:
        p=O/'input'/name
        if not p.is_file(): raise RuntimeError('STOP_INPUT_MISSING')
        if digest(p)!=h: raise RuntimeError('STOP_INPUT_HASH_MISMATCH')
    rows,rejected,sizes,historical_size=generate()
    text=io.StringIO(newline='')
    writer=csv.writer(text,lineterminator='\n')
    writer.writerow(['area','namespace','r','t','base_label','final_label','uint32'])
    writer.writerows(rows)
    data=text.getvalue().encode('utf-8')
    with (O/'seed_manifest.csv').open('xb') as f:f.write(data)
    actual=hashlib.sha256(data).hexdigest()
    matched=actual==CSV_HASH and len(rows)==12551
    record=dict(gate='F1',manifest_regenerated_match=matched,data_rows=len(rows),
                sha256=actual,expected_sha256=CSV_HASH,regenerations=len(rejected),
                regenerated_labels=sum(a[4]!=a[5] for a in rows),rejected_candidates=rejected,
                accepted_registry_sizes=sizes,historical_local_size=historical_size,
                expected_csv_used_for_generation=False,measurement_executed=False)
    if not matched:
        # Reference is read as rows ONLY after generation, for mismatch diagnosis.
        expected=(O/'input/seed_manifest_expected.csv').read_text(encoding='utf-8').splitlines()
        observed=data.decode().splitlines()
        record['first_mismatches']=[dict(line=i+1,expected=expected[i] if i<len(expected) else None,
            actual=observed[i] if i<len(observed) else None) for i in range(max(len(expected),len(observed)))
            if (expected[i] if i<len(expected) else None)!=(observed[i] if i<len(observed) else None)][:5]
    (O/'gate_F1.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(record,ensure_ascii=True,indent=2))
    if not matched:raise RuntimeError('STOP_MANIFEST_MISMATCH')

if __name__=='__main__':main()
