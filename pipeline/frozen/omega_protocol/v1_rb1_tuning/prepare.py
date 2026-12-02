"""Bind the hash-verified prerequisite invocation boundary to the two authorized roles."""
from pathlib import Path
import hashlib, json
E=Path(__file__).resolve().parent
Q=E.parent/'v1_candidate_prereq'
B=E.parent/'v1_baseline'
F=Q/'rb1_freeze'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
req=Path.home()/'.codex/attachments/14d81691-5912-42bb-8204-57d08909c969/붙여넣은 텍스트.txt'
import re
expected=re.findall(r'^.([a-f0-9]{64}).$',req.read_text('utf-8-sig').split('# 1. RB1')[0],re.M)
paths=[Path.home()/'Downloads/Omega_Candidate_Stage_PreRules_v1_DRAFT_r4.md',Q/'CANDIDATE_PREREQUISITE_VALIDATION_RECORD.json',Path.home()/'Downloads/RB1_설계안_FINAL.md',F/'CANDIDATE_RB1_FREEZE_RECORD.json',F/'RB1_PMF_BINARY64.csv',F/'RB1_CDF_BINARY64.csv',F/'RB1_EFFECTIVE_PMF_FROM_CDF.csv',F/'generate_RB1.py',B/'GLOBAL_FEASIBILITY_MANIFEST.csv',B/'b1f_audit/TUNING_PAIRED_INCLUSION.csv',B/'baseline_record.json']
if [sha(p) for p in paths]!=expected:raise SystemExit('STOP_RB1_TUNING_IDENTITY_MISMATCH')
v=json.loads(paths[1].read_bytes())
m=json.loads((Q/'IMPLEMENTATION_MANIFEST.json').read_bytes())
freeze=json.loads(paths[3].read_bytes())
more={Q/'IMPLEMENTATION_MANIFEST.json':v['implementation_manifest_sha256'],Q/'C3_GLOBAL_PAYLOAD.csv':v['global_payload_only_hash_manifest_sha256'],Q/'GATE2.csv':v['gate_hashes']['GATE2.csv'],F/'RB1_LOADER_INPUT.pmf':freeze['generation_output_hashes']['RB1_LOADER_INPUT.pmf'],Q/'invocation.py':m['sources']['invocation.py'],Q/'common.py':m['sources']['common.py'],Q/'candidate_encoder_B.exe':m['binaries']['candidate_encoder_B.exe'],B/'MAIN_BATCH_PLAN.json':json.loads(paths[-1].read_bytes())['main_batch_plan_sha256'],B/'D2_AUDIT_SUBSET.csv':json.loads((B/'D2_INSTRUMENTATION_BINDING.json').read_bytes())['subset_sha256']}
for p,h in more.items():
    if sha(p)!=h:raise SystemExit('STOP_RB1_TUNING_IDENTITY_MISMATCH '+str(p))
ident={str(p):h for p,h in [*zip(paths,expected),*more.items()]}
(E/'IDENTITY.json').write_text(json.dumps(ident,ensure_ascii=False,indent=2),'utf8')
s=(Q/'invocation.py').read_text('utf8')
def replace(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)
a=s.index('IDS=');b=s.index('assign=',a)
s=s[:a]+"IDS={'RB1','RSD_A_TUNING_REFERENCE','RSD_B_EXTENSION'}\nRB1_PMF=Q/'rb1_freeze/RB1_LOADER_INPUT.pmf'\nRB1_HASH='"+more[F/'RB1_LOADER_INPUT.pmf']+"'\n"+s[b:]
a=s.index("    if cfg['execution_id'] in ('CUSTOM_RSD_GATE'");b=s.index('def setarg',a)
s=s[:a]+"""    if cfg['execution_id']=='RB1':
        require(a=='B' and Path(cfg['pmf_path'])==RB1_PMF and cfg['pmf_sha']==RB1_HASH==sha(RB1_PMF),mismatch)
    else:
        require(a==('A' if cfg['execution_id']=='RSD_A_TUNING_REFERENCE' else 'B') and cfg['pmf_path']==cfg['pmf_sha']=='NATIVE_RSD',mismatch)
"""+s[b:]
s=s.replace("cfg['execution_id']=='RSD_B_REFERENCE_DIAG'","cfg['execution_id']=='RB1' and stage=='encoder'",1)
replace("if cfg['execution_id']=='RSD_B_REFERENCE_DIAG':","if cfg['execution_id']=='RB1' and stage=='encoder':")
replace("def environment(cfg,w):","def environment(cfg,w,stage):")
replace("e=environment(cfg,w);","e=environment(cfg,w,stage);")
replace("require(cfg['execution_id']=='FAILCLOSED_REGRESSION' and pos(exe) in args,mismatch)","require(cfg['execution_id'] in ('RB1','RSD_B_EXTENSION') and pos(exe) in args,mismatch)")
replace("global_policy='BASELINE_RSD_GLOBAL_RANDOM_RANDOM'","global_policy='BASELINE_GLOBAL_FIXED'")
# Boolean agreement for decoder requires parentheses around the conjunction
replace("==(cfg['execution_id']=='RB1' and stage=='encoder')","==(cfg['execution_id']=='RB1' and stage=='encoder')")
(E/'boundary.py').write_text(s,'utf8')

