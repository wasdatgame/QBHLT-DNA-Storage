"""Local Windows audit of one already-published G0 cell. No production entry point."""
import sys,hashlib,json,os,csv,shlex,shutil
from pathlib import Path
from datetime import datetime,timedelta,timezone

OUT=Path(__file__).resolve().parent
G=OUT.parent
PRE=G/'g2_s7_prelaunch_v1'
P=G/'g2_tuning_section7_prep_v1'
R=G/'g2_s7_readiness_v1'
CYG=Path('$USER_PROFILE/.cache/qblt-reproduction-tools/cygwin/bin')
RULE=G/'g2_design_score_2026_11_24_v2/input_packet/G2_RULES_v1_0_IMMUTABLE.md'
DL=Path('$USER_PROFILE/Downloads')
def stop(ok,msg):
    if not ok:raise ValueError(msg)
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def info(p,h=None):
    p=Path(p); d=sha(p)
    stop(h is None or h==d,'STOP_FROZEN_BYTE_MISMATCH '+str(p))
    return dict(path=str(p),bytes=p.stat().st_size,sha256=d)
def jd(p):return json.loads(Path(p).read_bytes())
def kt():return datetime.now(timezone(timedelta(hours=9))).isoformat(timespec='seconds')
def record(p,obj):
    p=OUT/p if not Path(p).is_absolute() else Path(p)
    stop(not p.exists() and p.parent.resolve().is_relative_to(OUT),'STOP_RECORD_SCOPE '+str(p))
    temp=p.with_name(p.name+'.pending')
    with temp.open('x',encoding='utf8',newline='\n') as f:
        json.dump(obj,f,indent=2,ensure_ascii=False,allow_nan=False);f.write('\n');f.flush();os.fsync(f.fileno())
    os.replace(temp,p)
def pos(p):
    p=Path(p)
    return '/cygdrive/'+p.drive[0].lower()+p.as_posix()[2:]
def nt(s):
    return Path(s[10].upper()+':'+s[11:]) if s.startswith('/cygdrive/') else Path(s)
def test_root(p):
    p=p.resolve()
    stop(p.is_relative_to(OUT) and p!=OUT and not p.exists(),'STOP_FIXTURE_PATH '+str(p))
    p.mkdir(parents=True)
    return p
def pins():
    pre=info(PRE/'COMMAND_AND_NORMALIZER_FINAL_FREEZE.json','14999896438f6a3d6643e02e03c28fe3d68980b77685dc6edc754e634d5c07a0')
    data=jd(pre['path'])
    for name in ('command','analysis','normalizer','prior'):
        info(data[name]['path'],data[name]['sha256'])
    for path,h in [
        (RULE,'2c4ce220f6b8a8ab13ec567ff297707b92e52f162248571fa3e8b1c3ade4ff4f'),
        (R/'TRIAL1_REPLAY_APPROVED_INDEX.json','7b9dba193218bebf503666ac287fdc5ca66593ee50e1db46461b5a731e8b7042'),
        (R/'readiness_controller.py','feef107cbc80c042d48eb2de1b03911903fcf84c33924518a7b4cb92f726c9b1'),
        (PRE/'REVIEW_UPLOAD_INDEX.json','6408c1419f91fb24dba727ace5b84db25ebc9faf8aac8bdbb10ddac8b1c265cd')
    ]:info(path,h)
    tc=jd(P/'STAGE_CONTRACT_REFERENCE.json')
    for role,path in tc['decoder_and_sampler_sources'].items():
        info(path['path'],path['sha256'])
    return data
def choose():
    chosen=[x for x in jd(R/'TRIAL1_REPLAY_APPROVED_INDEX.json') if (x['arm'],x['r'],x['trial'])==('G0',2,1)]
    stop(len(chosen)==1,'STOP_PUBLISHED_CELL_SCOPE')
    return chosen[0]
def csvr(p):
    with Path(p).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

if __name__=='__main__':
    freeze=pins()
    old=Path(freeze['normalizer']['path'])
    before=OUT/'section7_normalize_v2_original.py'
    with before.open('xb') as dst,old.open('rb') as src:shutil.copyfileobj(src,dst)
    verify=DL/'G2_전체TUNING_인코딩_독립검산_판정문_2026-11-25.md'
    pre=DL/'G2_전체TUNING_실행직전_검수의견_2026-11-25.md'
    record('ORIGINAL_FREEZE_BINDING.json',dict(recorded_at_kst=kt(),original_normalizer=info(before,freeze['normalizer']['sha256']),
           command=freeze['command'],analysis=freeze['analysis'],review_opinion=info(pre),independent_encoding_verdict=info(verify),
           whole_TUNING_G2_performance_accessed=False,production_authorized=False))
