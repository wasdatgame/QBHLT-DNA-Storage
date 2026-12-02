from preflight import P,E,put,sha
from pathlib import Path
from collections import defaultdict
import os,json,shutil
R=E.parent
def scan(root):
    groups=defaultdict(lambda:{'files':0,'bytes':0})
    units=defaultdict(int)
    largest=[]
    for d,ds,fs in os.walk(root):
        for name in fs:
            p=Path(d)/name;rel=p.relative_to(root);n=p.stat().st_size
            cat='/'.join(rel.parts[1:3]) if len(rel.parts)>2 else 'ROOT'
            groups[cat]['files']+=1;groups[cat]['bytes']+=n
            units[rel.parts[0]]+=n
    return {'path':str(root),'exists':root.is_dir(),'total_bytes':sum(x['bytes'] for x in groups.values()),'categories':dict(groups),'units':dict(units)}
def main():
    paths=[R/'v1_baseline/units/encode/B',R/'v1_rb1_tuning/units/encode/RB1',R/'v1_baseline/units/H15000/B',R/'v1_rb1_tuning/units/H15000/RB1',R/'v1_rb1_tuning/deterministic_replay',E/'gg4']
    out={'measurement':'File metadata only, no scientific outcomes read','folders':[scan(p) for p in paths],'free_bytes':shutil.disk_usage(P).free}
    put('DISK_SIZE_MEASUREMENTS.json',out)
    print(json.dumps({'folders':[{'path':x['path'],'bytes':x['total_bytes'],'categories':x['categories'] if 'H15000' in x['path'] else {}} for x in out['folders']],'free':out['free_bytes']}))
if __name__=='__main__':main()
