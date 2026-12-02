from pathlib import Path
from datetime import datetime, timedelta, timezone
import csv, hashlib, json

OUT=Path(__file__).resolve().parent
G=OUT.parent
P=G/'g2_tuning_section7_prep_v1'
R=G/'g2_s7_readiness_v1'
A=G/'g2_definition_lock_windows_preflight_2026_11_24_attempt02'
E=G/'g2_check_preflight_v2'
DL=Path('$USER_PROFILE/Downloads')
CLAUDE=DL/'G2_전체TUNING_실행전보완_검토의견_2026-11-25.md'
PROPOSED=DL/'PROTOCOL_DEVIATION_DECISION_PROPOSED.md'
RULE=G/'g2_design_score_2026_11_24_v2/input_packet/G2_RULES_v1_0_IMMUTABLE.md'
PMF=A/'lock_packet/G2a_LOADER_INPUT.pmf'
CDF=A/'loader_probe/G2a.cdf.f64le'
PARTIAL={(21,'TCG'),(49,'GAG')}
KST=timezone(timedelta(hours=9))

def now():
    return datetime.now(KST).isoformat(timespec='seconds')
def check(ok, detail):
    if not ok:
        raise ValueError(detail)
def digest(p):
    with Path(p).open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()
def info(p, expected=None):
    p=Path(p)
    h=digest(p)
    check(expected is None or h==expected,'STOP_SOURCE_HASH '+str(p))
    return dict(path=str(p),sha256=h,bytes=p.stat().st_size)
def read(p):
    return json.loads(Path(p).read_bytes())
def rows(p):
    with Path(p).open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))
def put(p,value):
    from os import replace
    p=Path(p)
    check(not p.exists(),'refuse overwrite '+str(p))
    tmp=p.with_name(p.name+'.pending')
    with tmp.open('x',encoding='utf8',newline='\n') as f:
        json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False)
        f.write('\n')
        f.flush()
        import os
        os.fsync(f.fileno())
    replace(tmp,p)
def pos(p):
    p=Path(p)
    check(p.is_absolute() and len(p.drive)==2,'not an absolute Windows path: '+str(p))
    return '/cygdrive/'+p.drive[0].lower()+p.as_posix()[2:]
def nt(p):
    return Path(p[10].upper()+':'+p[11:]) if p.startswith('/cygdrive/') else Path(p)

def team_decision():
    from shutil import copyfile
    cited={
        'review':info(CLAUDE,'a14949907c0f9ffc63997f5bfdbbc60d072958fb594f0027e253d0f47286ba6d'),
        'proposed':info(PROPOSED,'fd75e76ece766a72097d2c1b613b250d5e0c3679e8e179edbbe1ff417a51ef95'),
        'readiness_review':info(R/'SECTION7_READINESS_REVIEW.zip','c4a52146bbd1761a5876ab63dd67d05ee4b8c21c61bec50d83f55452c107436e'),
        'original_rules':info(RULE,'2c4ce220f6b8a8ab13ec567ff297707b92e52f162248571fa3e8b1c3ade4ff4f'),
        'analysis':info(P/'section7_analysis.py','dc3e5a7206ccc77553e08a2b76350418362084b47bef4f0025eb01732d483dce'),
        'prior_deviation':info(R/'SECTION7_ANALYSIS_CHRONOLOGY_DEVIATION.json'),
        'prior_bootstrap_regression':info(R/'REGRESSION_G0_G1_BASELINE.json','6e367b706f79f409488c8551c6d059f766dd306425e6ab2b187587aa1dab4396'),
        'confirmation_analysis_freeze':info(R/'CONFIRM_ANALYSIS_PREPARATION_FREEZE.json','afc0407cc0200ccf8291736c2ceeda8e9b038825ce2eca63310a7192ea52bee2')}
    for source,name,key in ((CLAUDE,'CLAUDE_PRELAUNCH_REVIEW_ORIGINAL.md','review'),(PROPOSED,'DEVIATION_PROPOSAL_ORIGINAL.md','proposed')):
        copyfile(source,OUT/name)
        check(digest(OUT/name)==cited[key]['sha256'],'bad review copy')
    put(OUT/'PROTOCOL_DEVIATION_DECISION_FINAL.json',dict(
        status='TEAM_OPTION_A_RECORDED_READINESS_AND_ENCODING_ONLY', recorded_at_kst=now(),
        deciding_authority='팀 [NAME REMOVED]', source='이번 대화에서 사용자가 팀을 대표해 (가)를 명시적으로 선택',
        decision='(가) 이탈 공개 후 연구 계속',
        facts=['§7 분석 코드의 SHA-256은 설계용·예약 점검용 G2 성능을 처음 열람한 뒤에 고정됐다.',
              '동결 규칙 v1.0은 원상 보존된다. 이번 결정은 §7.2의 사전 고정 요건을 소급 충족시키지 않는다.',
              '평가 지표·판정·Bootstrap 규약과 인덱스는 미리 고정됐다. Claude의 독립 구현과 10,000회 반복별 차이가 분수 단위에서 일치해 구현 편향 위험을 제한한다.',
              '§7은 탐색적 관문이다. 최종 성능 개선 주장은 §8 신규 확인 자료에서만 판단한다.'],
        section_8_1_team_interpretation='TUNING 성능 열람 전은 §7 전체 TUNING G2 결과 열람 전으로 적용한다.',
        alternative_strict_interpretation='설계용·예약 점검용도 포함하면 §8 코드의 고정도 늦었다고 볼 여지가 있다.',
        permitted=['readiness','G2a encoding'], whole_read_crc_peeling_approved=False, confirmation_execution_approved=False,
        evidence=cited))
if __name__=='__main__':
    team_decision()

