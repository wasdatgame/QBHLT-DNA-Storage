"""Approved G1 TUNING preflight; reads only designated TUNING/code artifacts."""
from pathlib import Path
import csv, hashlib, json, re, datetime, shutil
P=Path(__file__).resolve().parent
E=P.parent
PROMPT=Path('$USER_PROFILE/Downloads/PROMPT_OMEGA_G1_TUNING_v1_1.md')
ERR=Path('$USER_PROFILE/Downloads/Global_Stage_PreRules_v1_ERRATUM_01.md')
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def put(name,data):
    p=P/name
    with p.open('x',encoding='utf-8',newline='\n') as f:json.dump(data,f,ensure_ascii=False,indent=2);f.write('\n')
def main():
    now=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat()
    expected={str(PROMPT):'cbccf331278973ae57d17c741fba9fb957fce10b7638ba922a13a9471cc6f1b9',str(ERR):'c81990891b4b63ffc9728474bff47160c1e7d14e75d6c322bb83e7075f4fe1b6'}
    for path,h in expected.items():
        if sha(path)!=h:raise RuntimeError('STOP_G1_TUNING_APPROVAL_MISMATCH')
    approval='''G1 TUNING 승인

실행 기준:
`PROMPT_OMEGA_G1_TUNING_v1_1.md`

실행 프롬프트 SHA-256:
`cbccf331278973ae57d17c741fba9fb957fce10b7638ba922a13a9471cc6f1b9`

Global Stage Pre-Rules r3 SHA-256:
`4f9a9d786ac6fa5cd1533c34ab4c139b587bf57899407570781a41b2d8c67ec2`

r3 ERRATUM 01 SHA-256:
`c81990891b4b63ffc9728474bff47160c1e7d14e75d6c322bb83e7075f4fe1b6`

Phase B completion record SHA-256:
`414ba5abcbf715bd0004ea13f434a5ef1ed22d09895deef4649f04d884046aa9`

G1 PMF SHA-256:
`092bd3941384ee7b90790527726cf082b0b74873c73395ac613cfd0c0c1e4805`

위 문서의 무결성을 확인한 후 G1 TUNING을 실행하세요.

T2의 decoder 점검, 분석 코드 사전 고정, 디스크 preflight를 통과한 경우에만 과학 실험을 시작하세요.

기존 G0 기준선과 Phase A·B 검증 결과는 재사용합니다.

G1 TUNING은 RSD/G1/B와 RB1/G1/B 두 arm만 수행하며, 동결된 Gate와 winner 선택 규칙을 준수하세요.

H=20,000 확장 조건이 발생하면 `STOP_EXPANSION_REQUIRED`로 중단하고 별도 승인을 요청하세요.

HELDOUT 실행과 최종 Ω_opt 선언은 승인하지 않습니다.

정상 완료 시 `READY_FOR_GLOBAL_FINALIST_PREPARATION_APPROVAL`에서 반드시 중단하세요.'''
    put('G1_TUNING_APPROVAL.json',{'approved_by':'USER','approval_message_text':approval,'message_formatting':'Displayed text; Markdown hard line break escapes omitted','recorded_at_kst':now,'user_message_transport_timestamp':'UNAVAILABLE','prompt_path':str(PROMPT),'prompt_sha256':sha(PROMPT),'hashes':expected,'terminal_status_override':'READY_FOR_GLOBAL_FINALIST_PREPARATION_APPROVAL','override_scope':'Output status label only; no scientific rule change'})
    with (P/ERR.name).open('xb') as f:f.write(ERR.read_bytes())
    put('ERRATUM_01_RECORD.json',{'approved_by':'USER','recorded_at_kst':now,'source':str(ERR),'copy':str(P/ERR.name),'sha256':sha(ERR),'r3_modified':False,'scientific_rules_changed':False})
    rows=[]
    for name,h in re.findall(r'^\| ([^|]+?) \| `([a-f0-9]{64})` \|',PROMPT.read_text(encoding='utf-8-sig'),re.M):
        if name=='RB1 보류 정정 v2':name='OMEGA_OPT_DECLARATION_RB1_보류기록_정정_v2_DRAFT.md'
        p=E/name;actual=sha(p) if p.is_file() else None
        rows.append({'path':str(p),'expected':h,'actual':actual,'pass':actual==h,'access':'HASH_ONLY' if name=='HELDOUT_ACCESS_LOG.json' else 'IDENTITY'})
    if not all(x['pass'] for x in rows) or len(rows)!=19:
        put('G1_IDENTITY_CHECK.json',{'status':'STOP_G1_TUNING_IDENTITY_MISMATCH','files':rows})
        raise RuntimeError('STOP_G1_TUNING_IDENTITY_MISMATCH')
    manifest=json.loads((E/'GLOBAL_IMPLEMENTATION_MANIFEST.json').read_text(encoding='utf-8-sig'))
    for name,h in manifest['implementation_files'].items():
        p=E/name;actual=sha(p) if p.is_file() else None
        rows.append({'path':str(p),'expected':h,'actual':actual,'pass':actual==h,'access':'HASH_ONLY'})
    ok=all(x['pass'] for x in rows)
    put('G1_IDENTITY_CHECK.json',{'status':'PASS' if ok else 'STOP_G1_TUNING_IDENTITY_MISMATCH','recorded_at_kst':now,'files':rows,'old_gates_rerun':False})
    if not ok:raise RuntimeError('STOP_G1_TUNING_IDENTITY_MISMATCH')
    put('G1_TUNING_STATUS.json',{'status':'T2_PREFLIGHT_IN_PROGRESS','T0':'PASS','T1':'PASS','scientific_execution_started':False,'heldout_access':'Existing access-log byte hash only','completed_artifacts':{n:sha(P/n) for n in ['G1_TUNING_APPROVAL.json','ERRATUM_01_RECORD.json',ERR.name,'G1_IDENTITY_CHECK.json']}})
    print(json.dumps({'T0':'PASS','T1':'PASS','verified_files':len(rows),'science_started':False}))
if __name__=='__main__':main()
