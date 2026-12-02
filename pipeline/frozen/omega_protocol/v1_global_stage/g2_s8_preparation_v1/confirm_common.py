"""Section 8 preparation helpers. No performance entry point."""
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
G=HERE.parent
PRE=G/'g2_s7_prelaunch_v1'
P=G/'g2_s7_production_v2'
R=G/'g2_s7_readiness_v1'
A=G/'g2_definition_lock_windows_preflight_2026_11_24_attempt02'
F=G.parent/'v1_freeze'
RULE=G/'g2_design_score_2026_11_24_v2/input_packet/G2_RULES_v1_0_IMMUTABLE.md'
CLOSURE=P/'section7_final_independent_audit_01/SECTION7_CLOSURE.json'
PREP=R/'CONFIRM_ANALYSIS_PREPARATION_FREEZE.json'
CORE_SHA='6bcd2a5efe854531d6f2191004327c3ea1a73138b634dab2333d749a57d68754'
PREFIX_SOURCE=F/'source_hash_list.csv'
OFFICIAL_SEEDS=F/'seed_manifest.csv'
PLAN_SEED_ROLE={'LOCAL':64,'GLOBAL':64,'SAMPLING':4096,'BOOT':1}

def need(ok, code, detail=''):
    if not ok:raise RuntimeError(code+' '+str(detail))

def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def proof(path, expected=None):
    path=Path(path)
    actual=sha(path)
    need(expected is None or actual==expected,'STOP_FROZEN_SHA',path)
    return {'path':str(path),'sha256':actual,'bytes':path.stat().st_size}

def load(path):return json.loads(Path(path).read_bytes())

def module(path,name,expected):
    path=Path(path).resolve(strict=True)
    payload=path.read_bytes()
    need(hashlib.sha256(payload).hexdigest()==expected,'STOP_FROZEN_IMPORT',path)
    m=importlib.util.module_from_spec(importlib.util.spec_from_file_location(name,path))
    sys.modules[name]=m
    try:exec(compile(payload,str(path),'exec'),m.__dict__)
    except BaseException:
        del sys.modules[name]
        raise
    return m

def production():
    return module(P/'production.py','s7_parent_controller','e52990ed629d6b69aa7a4a72e8af0b65dafc8cb5eb40544b5f63b4475950de8c')

def inputs():
    proof(CLOSURE,CORE_SHA)
    proof(RULE,'2c4ce220f6b8a8ab13ec567ff297707b92e52f162248571fa3e8b1c3ade4ff4f')
    proof(PREP,'afc0407cc0200ccf8291736c2ceeda8e9b038825ce2eca63310a7192ea52bee2')
    record=load(PREP)
    for item in [*record['frozen_inputs'].values(),*record['code'],record['basis']]:
        proof(item['path'],item['sha256'])
    proof(A/'CONFIRM_BOOTSTRAP_INDICES.json','bb3cef26733926a95ef169d112ff7de18c31e337e0d4b59a5451af7fcbedac04')
    return record

def csvrows(path):
    import csv
    with Path(path).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

def pos(p):
    p=Path(p)
    return '/cygdrive/'+p.drive[0].lower()+p.as_posix()[2:]

