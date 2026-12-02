"""Seal verified freeze records only. No experimental program is invoked."""
from pathlib import Path
import json,csv,hashlib,datetime
O=Path(__file__).resolve().parents[1]
MD_SHA='c39a1b062a79f1274bb6478f06516a43cdaa8b197d29b2f36eb006938e115b09'
SEED_SHA='234bc802519f488882731f6cc32976e2858331987106940ae4be5f1321371aea'
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def write(name,text):
    with (O/name).open('x',encoding='utf-8',newline='\n') as f:f.write(text)
def csvrows(p):
    with Path(p).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def entry(p):return dict(path=str(p),sha256=sha(p))

def main():
    if (O/'STOP.json').exists():raise RuntimeError('Existing STOP; freeze prohibited')
    assert sha(O/'input/Omega_Baseline_Evaluation_Protocol_v1.md')==MD_SHA
    assert sha(O/'input/seed_manifest_expected.csv')==SEED_SHA
    assert sha(O/'seed_manifest.csv')==SEED_SHA
    gate=load(O/'gate_F1.json');pre=load(O/'pre_freeze_checks.json')
    identity=load(O/'code_identity_evidence.json');protocol=load(O/'protocol_v1.json')
    assert gate['manifest_regenerated_match'] and gate['data_rows']==12551 and gate['regenerations']==0
    assert pre['code_identity']==identity['status']=='RESOLVED'
    assert not any(pre[k] for k in ['measurement_executed','encoder_executed','decoder_executed','binary_built','D1_D5_executed','pilot_executed'])
    assert protocol['authoritative_source']=='md' and protocol['source_md_sha256']==MD_SHA
    assert hashlib.sha256(protocol['source_md_verbatim'].encode('utf-8')).hexdigest()==MD_SHA
    for name in ['code_hash_list.csv','source_hash_list.csv']:
        for row in csvrows(O/name):
            assert sha(row['path'])==row['sha256'],row['path']
    assert protocol['identity_records']['code_hash_list_sha256']==sha(O/'code_hash_list.csv')
    assert protocol['identity_records']['code_identity_evidence_sha256']==sha(O/'code_identity_evidence.json')
    assert protocol['system_conditions']['data']['hash_list_sha256']==sha(O/'source_hash_list.csv')
    machine=load(O/'reference_machine.json')
    assert (machine['workers'],machine['threads_per_worker'],machine['concurrent_processes'])==(4,1,4)
    files=[O/'input/Omega_Baseline_Evaluation_Protocol_v1.md',O/'protocol_v1.json',
           O/'seed_manifest.csv',O/'reference_machine.json',O/'code_hash_list.csv']
    supplemental=[O/'input/seed_manifest_expected.csv',O/'gate_F1.json',O/'pre_freeze_checks.json',
                  O/'source_hash_list.csv',O/'code_identity_evidence.json',O/'evidence/machine_cim.json',
                  O/'tools/regenerate_manifest.py',O/'tools/prepare_freeze.py',Path(__file__).resolve()]
    record=dict(version='v1',authoritative_source='md',files=[entry(p) for p in files],
        supplemental_records=[entry(p) for p in supplemental],manifest_regenerated_match=True,
        manifest_data_rows=12551,regenerations=0,measurement_executed=False,
        encoder_executed=False,decoder_executed=False,binary_built=False,D1_D5_executed=False,pilot_executed=False,
        code_identity='RESOLVED',created_at_kst=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat())
    write('freeze_record.json',json.dumps(record,ensure_ascii=False,indent=2)+'\n')
    freeze_sha=sha(O/'freeze_record.json')
    write('freeze_record.sha256',freeze_sha)
    report=['# Ω Baseline Evaluation Protocol v1 — 동결 기록','',
        '## Gate 결과','',
        '| Gate | 결과 | 확인 |','|---|---|---|',
        '| 입력 존재 | PASS | 지정 input 디렉터리에 MD/expected CSV 모두 존재 |',
        '| 입력 SHA-256 | PASS | 두 파일 모두 지시서 기대값과 정확히 일치 |',
        '| F1 독립 재생성 | PASS | expected CSV를 생성 입력으로 사용하지 않음; 생성 후 hash/byte 비교 일치 |',
        '| Manifest 형식 | PASS | UTF-8, BOM 없음, LF, 마지막 LF 1개, 불필요한 quote 없음 |',
        '| Machine 기록 | PASS | 실제 CIM 및 버전 조회로 기록; workers=4, threads_per_worker=1, concurrent_processes=4 |',
        '| Code identity | RESOLVED | 실제 Note 02 build/실행 명령과 종료 기록 추적; 역사적 소스 17개/실행파일 7개 hash 일치 |',
        '| Protocol JSON | PASS | MD authoritative; 원문 byte roundtrip hash 일치; 규칙 구조화; U4/U5 미정 유지 |',
        '| Freeze record | PASS | 필수 5개 파일 및 보조 증빙 SHA-256 기록, 자체 SHA-256 생성 |','',
        '- Manifest data rows: 12,551', '- `-R` regenerations: 0',
        '- 코드·설정·실행 증빙 hash 목록: 73개 파일. Source TXT hash 확인: 96개.',
        '- 실험 인코더/복호기 실행, 새 binary build, D1–D5, pilot 및 성능 측정: 없음.','',
        '## 입력 SHA-256','',
        f'- Protocol MD: `{MD_SHA}`',f'- Expected seed manifest: `{SEED_SHA}`','',
        '## Code identity 판정','',
        '`code_identity_evidence.json`에 A/B/C별 build/encode 기록, sampling/cluster/local/fallback의 A/B/C 실행 기록을 연결했다. '
        '실제 fallback은 `decoder/source/qblt_fallback_global_gaussian_exact.exe`로 특정했다. '
        '`decoder/unpatched`의 실행파일은 검증·debug 후보이며 실제 세 arm fallback 호출 대상과 구분했다. '
        '실제 실행 harness는 `tools/run_reproduction.py`이고 보존된 `run_decoding.sh`는 reference로 별도 표시했다.','',
        '## 생성·입력 파일 목록과 SHA-256','',
        '| 파일 | SHA-256 |','|---|---|']
    for p in files+supplemental+[O/'freeze_record.json',O/'freeze_record.sha256']:
        report.append(f'| {p.relative_to(O).as_posix()} | `{sha(p)}` |')
    report+=['| FREEZE_REPORT_KO.md | 본 보고서; 자기 참조 hash 대상에서 제외 |','',
        '## Deviation','',
        'Protocol 내용·수치·규칙의 변경 없음. 최초 요청 시 지정 위치의 입력 부재로 STOP_INPUT_MISSING을 보고했다. '
        '후속 사용자 지시에 따라 Downloads의 두 제공 파일을 input의 지정 파일명으로 byte-copy했고, 복사 전후 지정 SHA-256 일치를 확인했다. '
        '기존 프로젝트 파일은 읽기 전용으로 사용했다.','',
        f'freeze_record SHA-256: `{freeze_sha}`']
    write('FREEZE_REPORT_KO.md','\n'.join(report)+'\n')
    # Final integrity checks read saved bytes only.
    sealed=load(O/'freeze_record.json')
    assert all(sha(x['path'])==x['sha256'] for x in sealed['files']+sealed['supplemental_records'])
    assert (O/'freeze_record.sha256').read_text(encoding='ascii')==sha(O/'freeze_record.json')
    print('FREEZE RECORD COMPLETE')
    print('protocol MD SHA-256: '+MD_SHA)
    print('seed manifest SHA-256: '+SEED_SHA+' (expected match: YES, -R regenerations: 0)')
    print('freeze_record SHA-256: '+freeze_sha)
    print('code identity: RESOLVED')
    print('measurement executed: NO')

if __name__=='__main__':main()
