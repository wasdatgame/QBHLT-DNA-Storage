"""Read-only identity checks and protocol transcription. No measurement or build."""
from pathlib import Path
import csv, json, hashlib, re, shlex, subprocess, sys, platform, datetime
import numpy as np
O=Path(__file__).resolve().parents[1]
P=O.parents[1]
N=P/'outputs/result_note02_reproduction'
CYG=Path('$USER_PROFILE/.cache/qblt-reproduction-tools/cygwin/bin')
MD_SHA='c39a1b062a79f1274bb6478f06516a43cdaa8b197d29b2f36eb006938e115b09'
SEED_SHA='234bc802519f488882731f6cc32976e2858331987106940ae4be5f1321371aea'

def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def read(path):
    with Path(path).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def dump(name,data):
    with (O/name).open('x',encoding='utf-8',newline='\n') as f:
        json.dump(data,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n')
def write(name,rows):
    with (O/name).open('x',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
def guard(ok,reason):
    if not ok:raise RuntimeError(reason)
def pos(path):
    s=Path(path).resolve().as_posix();return '/cygdrive/'+s[0].lower()+s[2:]

def main():
    guard(sha(O/'input/Omega_Baseline_Evaluation_Protocol_v1.md')==MD_SHA and
          sha(O/'input/seed_manifest_expected.csv')==SEED_SHA,'STOP_INPUT_HASH_MISMATCH')
    gate=load(O/'gate_F1.json')
    guard(gate['manifest_regenerated_match'] and sha(O/'seed_manifest.csv')==SEED_SHA,'STOP_MANIFEST_MISMATCH')
    # Historical identities are established solely from saved commands, exits, and hash records.
    evidence=[]; hashed={}
    def add(role,path):
        path=Path(path)
        guard(path.is_file(),'STOP_CODE_IDENTITY_AMBIGUOUS missing '+str(path))
        key=str(path.resolve())
        if key not in hashed:hashed[key]=dict(role=role,path=key,sha256=sha(path),bytes=path.stat().st_size)
    recorded={}
    for filename in ('reproduction_source_sha256.csv','built_files_sha256.csv'):
        add('note02_historical_hash_manifest',N/'config'/filename)
        for row in read(N/'config'/filename):
            recorded[str(Path(row['path']).resolve())]=row['sha256']
            guard(sha(row['path'])==row['sha256'],'STOP_CODE_IDENTITY_AMBIGUOUS historical hash mismatch '+row['path'])
    def command(name):
        cp=N/'logs'/f'{name}.command.json';ep=N/'logs'/f'{name}.exit.json'
        c=load(cp);e=load(ep)
        guard(e['returncode']==0,'STOP_CODE_IDENTITY_AMBIGUOUS unsuccessful historical command '+name)
        add('note02_execution_command',cp);add('note02_execution_exit',ep)
        tokens=shlex.split(c['command'])
        evidence.append(dict(name=name,command_path=str(cp),exit_path=str(ep),command=c['command'],
                             returncode=e['returncode'],cwd=c['cwd']))
        return tokens
    add('encoder_original',P/'encoding/QBLT_encoding_96.c')
    identities={}
    for arm in 'ABC':
        root=N/'encoder'/arm
        src=root/'QBLT_encoding_96.c';exe=root/'QBLT_encoding_96.exe';wrapper=root/'batch_encode_96.py'
        build=command('build_encoder_'+arm);run=command('encode_'+arm)
        guard(pos(src) in build and pos(exe.with_suffix('')) in build,
              'STOP_CODE_IDENTITY_AMBIGUOUS encoder build '+arm)
        guard(run[1]==pos(wrapper) and run[run.index('--encoder')+1]==pos(exe),
              'STOP_CODE_IDENTITY_AMBIGUOUS encoder command '+arm)
        for p in (src,exe,wrapper):
            guard(str(p.resolve()) in recorded,'STOP_CODE_IDENTITY_AMBIGUOUS absent recorded hash')
            add('encoder_arm_'+arm,p)
        identities[arm]=dict(source=str(src),executable=str(exe),wrapper=str(wrapper),
                             build_record='build_encoder_'+arm,execution_record='encode_'+arm)
    guard(sha(P/'encoding/QBLT_encoding_96.c')==sha(N/'encoder/A/QBLT_encoding_96.c'),
          'STOP_CODE_IDENTITY_AMBIGUOUS original A mismatch')
    d=N/'decoder/source'
    pipeline=[('sample','sampling_total_gaussian_file.py',None),
              ('cluster','qblt_exact_cluster_consensus_crc.exe','qblt_exact_cluster_consensus_crc.cpp'),
              ('local','decoding_file.py',None),
              ('fallback','qblt_fallback_global_gaussian_exact.exe','qblt_fallback_global_gaussian_exact.cpp')]
    decoder=[]
    for stage,entry,source in pipeline:
        target=d/entry
        add('decoder_'+stage,target)
        if source:add('decoder_'+stage,d/source)
        for arm in 'ABC':
            tokens=command(stage+'_'+arm)
            executed=tokens[1] if entry.endswith('.py') else tokens[0]
            guard(executed==pos(target),'STOP_CODE_IDENTITY_AMBIGUOUS decoder command '+stage)
        if source:
            tokens=command('build_cluster' if stage=='cluster' else 'build_fallback_patched')
            guard(pos(d/source) in tokens and pos(target.with_suffix('')) in tokens,
                  'STOP_CODE_IDENTITY_AMBIGUOUS decoder build '+stage)
        decoder.append(dict(stage=stage,entry_point=str(target),source=str(d/source) if source else str(target),
                            used_by_arms=['A','B','C']))
    # The recorded Python scripts use only standard-library imports; C++ includes are system headers.
    # Preserved shell launcher is reference material; the actual launcher was tools/run_reproduction.py.
    add('decoder_preserved_shell_reference',d/'run_decoding.sh')
    add('note02_actual_execution_harness',N/'tools/run_reproduction.py')
    for name in ('reproduction_config.json','preparation.json','prepare_reproduction.py','toolchain_provenance.json',
                 'decoder_output_only.diff','encoder_A_vs_shipped.diff','encoder_B_vs_shipped.diff','encoder_C_vs_shipped.diff'):
        add('note02_configuration_and_provenance',N/'config'/name)
    for name in ('original.c','A.c','B.c','C.c'):
        p=P/'note03_freeze/cond2/src'/name
        if p.is_file():add('cond2_reference',p)
    source_hashes=[]
    source_list=P/'note03_freeze/cond2/input_hashes.csv'
    add('source_hash_reference',source_list)
    for row in read(source_list):
        guard(sha(row['path'])==row['sha256'],'STOP_CODE_IDENTITY_AMBIGUOUS source hash mismatch')
        source_hashes.append(dict(path=row['path'],sha256=row['sha256'],bytes=Path(row['path']).stat().st_size))
    guard(len(source_hashes)==96,'STOP_CODE_IDENTITY_AMBIGUOUS source count')
    write('source_hash_list.csv',source_hashes)
    write('code_hash_list.csv',list(hashed.values()))
    excluded=[]
    for name in ('qblt_fallback_global_gaussian_exact.exe','qblt_fallback_debug.exe','qblt_fallback_global_gaussian_exact.cpp'):
        p=N/'decoder/unpatched'/name
        excluded.append(dict(path=str(p),sha256=sha(p),reason='Validation/debug candidate only; fallback_A/B/C command records select decoder/source instead.'))
    identity=dict(status='RESOLVED',method='Static saved build/execution records plus historical hash comparison; no program execution.',
                  encoders=identities,decoder_pipeline=decoder,evidence=evidence,excluded_candidates=excluded,
                  historical_sources_checked=17,historical_executables_checked=7,historical_hash_mismatches=0,
                  launcher_note='run_decoding.sh is preserved reference; tools/run_reproduction.py issued the actual recorded commands.',
                  configuration_scope='Note02 configuration is historical identity evidence, not the new Omega runtime configuration. Omega U2 stays workers=4, threads_per_worker=1, concurrent_processes=4.',
                  encoder_executed=False,decoder_executed=False,binary_built=False,D1_D5_executed=False)
    dump('code_identity_evidence.json',identity)

    raw=load(O/'evidence/machine_cim.json')
    # Only metadata/version queries; no compilation, encoder, decoder, or benchmark invocation.
    cp=subprocess.run([str(CYG/'bash.exe'),'--noprofile','--norc','-c',
        '/usr/bin/cygpath -aw /usr/bin/gcc; /usr/bin/gcc --version; /usr/bin/cygpath -aw /usr/bin/python3; /usr/bin/python3 --version'],
        check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,encoding='utf-8')
    lines=cp.stdout.splitlines()
    gcc_path=lines[0];gcc_version=next(x for x in lines if x.startswith('gcc '))
    py_path=next(x for x in lines if x.lower().startswith('c:') and 'python' in x.lower())
    py_version=next(x for x in lines if x.startswith('Python '))
    dump('reference_machine.json',dict(captured_at_kst=raw['captured_at_kst'],
        cpu=[dict(model=x['Name'].strip(),physical_cores=x['NumberOfCores'],logical_threads=x['NumberOfLogicalProcessors']) for x in raw['cpu']],
        physical_cores=sum(x['NumberOfCores'] for x in raw['cpu']),logical_threads=sum(x['NumberOfLogicalProcessors'] for x in raw['cpu']),
        RAM=dict(installed_bytes=sum(x['Capacity'] for x in raw['memory_modules']),OS_visible_bytes=raw['computer']['TotalPhysicalMemory']),
        OS=raw['os'],system=raw['computer'],
        compiler=dict(posix_path='/usr/bin/gcc',actual_windows_path=gcc_path,version=gcc_version,sha256=sha(gcc_path)),
        python=dict(executable=sys.executable,version=sys.version,implementation=platform.python_implementation(),numpy_version=np.__version__),
        note02_cygwin_python=dict(executable=py_path,version=py_version),
        workers=4,threads_per_worker=1,concurrent_processes=4,
        metadata_query_output=cp.stdout,benchmark_executed=False,measurement_executed=False))

    md=(O/'input/Omega_Baseline_Evaluation_Protocol_v1.md').read_bytes().decode('utf-8')
    # Store the exact authoritative MD, plus structured transcription and exact section spans.
    matches=list(re.finditer(r'^## (\d+)\. ([^\r\n]+)',md,re.M))
    sections=[]
    for i,m in enumerate(matches):
        end=matches[i+1].start() if i+1<len(matches) else len(md)
        sections.append(dict(number=int(m[1]),title=m[2],verbatim_md=md[m.start():end]))
    def section(number):return next(s['verbatim_md'] for s in sections if s['number']==number)
    def table_rows(number):
        return [[x.strip() for x in line.strip().strip('|').split('|')]
                for line in section(number).splitlines() if line.startswith('|')]
    protocol=dict(version='v1',source_md_sha256=MD_SHA,authoritative_source='md',
        source_md_path=str(O/'input/Omega_Baseline_Evaluation_Protocol_v1.md'),
        source_md_verbatim=md,source_sections=sections,
        scope=dict(purpose='degree distribution Ω 후보를 비교하는 채점 기준',
            note03_and_note04_unchanged=True,
            out_of_scope=['bin 수','optimizer','후보 수','d=1 범위','custom PMF 파일 형식'],
            freeze_only=True,measurement_executed=False),
        undecided_items=dict(U1=dict(status='확정',planning_budget_hours_per_arm=6,use='pilot에서 (S,T)를 정하는 데만 사용',
                main_exceed_budget_rule='모든 arm이 같은 S×T를 완주; 실제 시간이 6시간을 넘어도 표본을 줄이거나 실행을 중단하지 않는다'),
            U2=dict(status='확정',workers=4,threads_per_worker=1,concurrent_processes=4,reference_machine='reference_machine.json',fixed_until='main 측정 완료'),
            U3=dict(status='확정',rule='family마다 gseed를 바꾸며 local과 독립된 SHA namespace에서 파생; 같은 family×prefix의 모든 arm이 공유'),
            U4=dict(status='미정',subject='sensitivity σ(0.645 계열)의 정확한 분포',resolution_stage='진단 단계에서 코드·작성자 기준으로 기록',blocks_freeze=False),
            U5=dict(status='미정',subject='custom Ω에서 B 인코딩 실패 규칙',resolution_stage='custom PMF 검증 단계; 후보 평가 전에 반드시 고정',blocks_freeze=False),
            diagnostic_determined=dict(RNG_contract=None,inference_structure=None,nested_extension_support=None,S=None,T=None)),
        system_conditions=dict(reference='Note 02 재현본; 연구실 제공 C 인코더와 4단계 복호 파이프라인',
            design_point_percent=50,K_l=288,N_l=432,N_g=204,strands_per_quad_block=1500,
            data=dict(source_txt_count=96,prefixes=32,local_suffix_order=['A','T','C'],hash_list='source_hash_list.csv',hash_list_sha256=sha(O/'source_hash_list.csv')),
            channel_error_per_nt=dict(substitution=0.00595,deletion=0.0011,insertion=0.00025,
                verbatim_percent=dict(substitution='0.595%',deletion='0.11%',insertion='0.025%')),
            primary_abundance=dict(weight_expression='w ~ max(0, N(1, σ_f²))',sigma_expression='σ_f ~ TruncNormal(1.05, 0.15, [0.80, 1.30])',
                weight_mean=1,sigma_mean=1.05,sigma_sd=0.15,sigma_min=0.80,sigma_max=1.30),
            sensitivity_abundance=dict(status='U4 미정',family='0.645 계열',replaces_primary=False,author_reply_changes_primary=False),
            read_policy=dict(L=5000,s=1000,rule='local read 실패 시 quad-block read를 s씩 추가; 성공하면 즉시 종료'),
            non_target_distributions=dict(mu_l='RSD(288; 0.025, 0.1)',mu_t='RSD(864; 0.01, 0.001)',global_modes=['random','random']),
            source_table=table_rows(1)),
        arms=dict(A=dict(definition='출하본 best-of-up-to-100(원본 semantics)',graphs_per_enc_seed=1000,max_enc_seed_attempts=5,purpose='shipped 기준'),
            B=dict(definition='ranking-OFF / BP-conditioned: 첫 BP-success graph',graphs_per_enc_seed=1000,max_enc_seed_attempts=5,purpose='탐색·primary 비교 상태'),
            C=dict(definition='selection-free: 첫 complete graph',purpose='진단 전용',baseline=False),
            baselines=['RSD+A','RSD+B'],source_table=table_rows(2)),
        seeds=dict(manifest='seed_manifest.csv',manifest_sha256=SEED_SHA,
            hash_rule='SHA-256(label ASCII)의 앞 4 byte를 big-endian uint32로 읽고 0이면 1',
            areas=['PILOT','TUNING','HELDOUT'],namespaces=['LOCAL','GLOBAL','SAMPLING'],
            ranges=dict(PILOT=dict(local_r=[1,3],global_r=[1,3],sampling_r=[1,64],sampling_t=[1,64]),
                        TUNING=dict(local_r=[1,64],global_r=[1,64],sampling_r=[1,64],sampling_t=[1,64]),
                        HELDOUT=dict(local_r=[1,64],global_r=[1,64],sampling_r=[1,64],sampling_t=[1,64])),
            labels=dict(local='OMEGA-{AREA}-LOCAL-{rrr}',global_seed='OMEGA-{AREA}-GLOBAL-{rrr}',
                        sampling='OMEGA-{AREA}-SAMPLING-r{rrr}-t{ttt}',bootstrap='OMEGA-BOOT-001',index_padding=3),
            generation_order='PILOT → TUNING → HELDOUT; 각 영역 LOCAL r 오름차순 → GLOBAL r 오름차순 → SAMPLING r outer/t inner 오름차순; 마지막 BOOT',
            local_master='(localbase_r + 1009*i) mod 2^32',global_seed='(globalbase_r + 1009*i) mod 2^32',prefix_index=[1,32],retry_offsets=[0,1,2,3,4],
            same_family_prefix_across_arms='같은 local seed와 gseed를 공유; 달라지는 것은 Ω와 arm 정의뿐',
            allocation_status='sampling seed → trial 실제 할당은 D1에서 결정',
            use_by_area=dict(PILOT='pilot 전용; main에 포함하지 않음',TUNING='baseline 및 후보 탐색·검증',HELDOUT='finalist 전용; 이전 사용 금지'),
            subset_rule='S,T 결정 후 오름차순 r=1..S, t=1..T; 건너뛰기 또는 교체 금지',
            reuse_rule='영역 사이 재사용 금지; TUNING에서 RSD baseline과 모든 candidate가 같은 r 공유; HELDOUT에서 finalist 네 arm이 같은 r 공유',
            collisions=dict(scope='RNG 용도별; 서로 다른 용도 간 동일 숫자는 collision 아님',
                LOCAL='32 master 중 0 또는 32×3×5 derived 중복 또는 채택 LOCAL/과거 cond2·Note04 LOCAL derived와 겹치면 무효',
                GLOBAL='32 gseed 중 0 또는 채택 GLOBAL/과거 444+1009*i와 겹치면 무효',
                SAMPLING_BOOT='채택된 sampling 값과 같은 경우 무효; BOOT는 마지막에 처리',
                regeneration='base label에 -R1, -R2, …를 붙여 유효할 때까지; 대체 내역 manifest 기록',before_any_results=True)),
        metrics=dict(unit='파일(local block) j를 (prefix, encoding seed, trial)마다 하나씩 센다',
            tau=dict(local_success=0,first_success_after_k_quad_additions='k',failure_through_H_max='∞'),
            reliability='P(H) = 전체 단위 중 τ ≤ H/s인 비율',H_domain='H ∈ {0, 1000, …, H_max}',
            K='H/s',R='R = L + s·τ (τ ≤ K일 때), R = L + H (실패일 때)',
            expected_read='E[R | H] = L + s · Σ_{k=0}^{K−1} P(τ > k)',
            H_0_90='min{ H : P(H) ≥ 0.90 }; 없으면 NOT_REACHED',R_0_90='L + H_0.90',
            primary='E[R | H_0.90]',secondary=['R(0.90)','전체 reliability–read 곡선 P(H)','checkpoint별 성공률',
                'Stage 1·2 복구','사용된 equation 수','BP success','nominal과 realized degree histogram','평균 degree',
                'd=1 support load','payload-eligible coverage','구조적 ceiling']),
        H_grid=dict(checkpoint_step=1000,default_H_max=15000,extended_H_max=20000,same_grid_across_arms=True,
            structural_ceiling=dict(applies_to='평가하는 모든 arm',definition='현재 graph·abundance realization과 현재 복호기 기준으로 w > 0인 strand를 모두 오류 없이 확보했을 때의 BP 성공 비율',report_wording='현재 realization의 ceiling'),
            extension_condition='비교 집합 안의 어느 arm이 P(15000)<0.90이고 그 arm의 ceiling≥0.90',
            extension_action='해당 비교 집합의 모든 arm을 H_max=20000으로 소급 확장; 20000 이후 확장 없음',
            comparison_sets=dict(baseline=['RSD+A','RSD+B'],candidate=['candidate+B','RSD+B'],finalist=['RSD+A','RSD+B','Ω_opt+A','Ω_opt+B']),
            D2_branches=dict(NESTED_EXTENSION_SUPPORTED='조건에 따른 소급 확장',NESTED_EXTENSION_UNSUPPORTED='모든 main 평가를 처음부터 H_max=20000으로 측정'),
            nested_stream='기존 nested read stream을 이어서; 새 sampling seed/abundance realization 생성 금지',
            stateless_replay='같은 seed로 0부터 재생; H≤15000 단위별 τ 및 checkpoint 출력이 기존 실행과 정확히 같은지 확인 후 연장; 다르면 중단',
            not_reached_rule='ceiling<0.90이거나 20000에서도 미도달이면 R(0.90) NOT_REACHED; 외삽 금지'),
        inference=dict(shared_between_arms=['source','abundance realization','sampling·read index(CRN)','채널 오류 난수','trial index',
                '같은 family 안의 global graph와 oligo','복호기와 clustering 설정'],intervention='local graph(Ω와 arm)뿐',
            structure_decision_before_main=True,
            no_shared_prefix_state='32-prefix paired cluster bootstrap; prefix resample 시 S encoding realizations×T trials 통째로 포함; 모든 arm 같은 resample index; seed family를 별도 축으로 다루지 않음',
            shared_prefix_state='공유 요인을 교차 축으로 추가; 규칙은 main 데이터 전에 문서화',
            bootstrap=dict(replicates=10000,CI_percent=95,CI_method='percentile',seed_label='OMEGA-BOOT-001',recompute_arm_H_0_90_each_replicate=True),
            delta='E[R|H_0.90]_X − E[R|H_0.90]_Y; 음수이면 X의 read가 적음',
            nonreach=dict(applies_to=['point estimate','bootstrap replicate'],
                cases=[dict(X='도달',Y='도달',delta='유한값'),dict(X='도달',Y='미도달',delta='−∞'),
                       dict(X='미도달',Y='도달',delta='+∞'),dict(X='미도달',Y='미도달',delta='INDETERMINATE')],
                lower_CI='INDETERMINATE를 −∞로 놓고 계산',upper_CI='INDETERMINATE를 +∞로 놓고 계산',
                report_indeterminate_fraction=True,drop_unreached_replicates=False,replace_with_zero_or_cap=False,
                indeterminate_point='capped 비용 차이를 primary 결과로 쓰지 않는다'),
            primary_comparison=dict(stage='finalist, held-out',contrast='Ω_opt+B − RSD+B',multiplicity_correction=False),
            secondary_comparison=dict(contrast='Ω_opt+B − RSD+A',status='기술 통계만'),
            baseline_comparison=dict(contrast='RSD+A − RSD+B',status='기술 통계이자 계획용 대비'),
            superiority_condition='primary CI 상한 < 0일 때만'),
        pilot=dict(arms=['A','B'],area='PILOT',families=3,T=3,H_max=15000,include_in_main=False,
            dependency_consistency='D1에서 공유 요인 추가 시 같은 성분의 분산항을 SE 식에 추가; pilot 결과를 본 뒤 식을 바꾸지 않음',
            planning_variable='H=15000에서 단위별 capped 첫 성공 read 비용 R; A−B의 단위별 차이',
            variance_components={'sigma_p_squared':'prefix','sigma_f_squared':'파일|prefix; source 효과이며 seed와 무관하게 공유',
                                 'sigma_g_squared':'graph|파일; encoding seed에 따라 달라짐','sigma_t_squared':'trial|graph'},
            SE_expression='SE(S, T) = √{ [ σ²_p + σ²_f/3 + σ²_g/(3S) + σ²_t/(3ST) ] / 32 }',
            cost='같은 머신에서 pilot seed당 인코딩 시간 및 trial당 복호 시간; Cost(S,T)는 arm 하나 기준',
            planning_budget_hours_per_arm=6,S_bounds=[8,64],T_bounds=[3,64],feasible_rule='Cost(S,T) ≤ planning budget',
            empty_feasible_set=dict(status='STOP_BUDGET_INSUFFICIENT',applies_only_to='pilot',automatic_sample_reduction=False),
            SE_min='실행 가능 집합에서 SE 최솟값',near_optimal_rule='SE ≤ 1.05 * SE_min',
            selection_order=['S 최대','같은 S에서 예산 안의 T 최대'],
            applies_same_S_T_to=['baseline','후보 검증','finalist'],
            later_budget_overrun='표본 축소 또는 중단 없이 완주; 실제 시간만 기록'),
        diagnostics=dict(status='NOT_EXECUTED',order='pilot 전',candidate_scope='Ω 후보 없이 RSD만',
            D1=dict(name='RNG contract',actions='seed별 abundance/read 추출/채널 오류/trial 난수 성분 코드 추적; arm CRN 공유 및 짝 상관 측정',determines=['추론 구조','sampling seed→trial 할당']),
            D2=dict(name='확장 가능성',actions='같은 seed·trial을 H_max 15000/20000 실행; checkpoint 1000–15000 sampled read identity·순서 또는 hash, equation 수, CRC-pass 수, 복구 상태·수, 첫 성공 checkpoint 비교',
                all_equal='NESTED_EXTENSION_SUPPORTED',any_mismatch='NESTED_EXTENSION_UNSUPPORTED'),
            D3=dict(name='구조적 ceiling',scope='A/B/C × σ(primary,sensitivity)',determines='0.90 도달 가능 여부 보고'),
            D4=dict(name='degree 분포',scope='nominal·realized histogram, d=1 support·coverage',determines='보고'),
            D5=dict(name='비용',scope='seed당 인코딩 시간, trial당 복호 시간',determines='Cost'),source_table=table_rows(8)),
        execution=dict(agent_role='측정만; 해석·동결 판정·protocol 수정 안 함',seed_changes_forbidden=True,
            deterministic_failure='기록 후 중단 및 보고; 새 seed 대체 금지',analysis_after_all_measurements_once=True,
            analysis_marker='analysis_started',analysis_crash_before_numeric_output='한 번만 수정 및 재실행 가능; deviation 기록',
            after_numeric_output='재분석 금지',input_output_SHA256_manifests=True,reproduction_gate_each_stage=True,
            batch=dict(unit='연속한 seed family 구간',per_family='비교 집합의 모든 arm×32 prefix×T trial을 완료; family의 arm을 batch 사이에 분할 금지',
                order='r 오름차순',fixed_across_batches=['동결 protocol','binary','config','seed manifest'],
                runner='재개 가능한 runner script; 진행은 파일 로그와 완료 manifest로만 확인; decoder 출력을 세션에 그대로 흘리지 않음',
                reporting_allowed=['완료 상태','실행 시간','산출물 hash','오류'],reporting_forbidden=['성공률','reliability','read 비용'],
                resume='완료 manifest를 읽고 미완료(family,arm,prefix,trial)부터; 완료 단위는 hash 확인 후 건너뜀',
                tooling_interruption='불완전 산출물을 INCOMPLETE 폴더로 이동; 같은 사전 고정 seed로 해당 단위를 처음부터 재실행',
                deterministic_failure='설계상 실패로 기록 후 중단; 새 seed 대체 금지',
                determinism_gate=dict(when='각 측정 단계 첫 batch 완료 후',unit=dict(r=1,arm='비교 집합 첫 arm',prefix='ACA',t=1),
                    replay_once=True,include_in_sample=False,require_equal_output_hash=True,mismatch_action='중단'),
                planning_budget='batch 분할로 S,T 변경 금지; 실제 시간은 batch별 기록만',
                extension_decision='전체 batch 완료 후 한 번; D2 supported이면 arm별 P(15000),ceiling만 계산해 판단; 필요 시 같은 규칙으로 확장 batch 완료 후 §6 분석 한 번')),
        freeze_procedure=dict(U1_U2_confirmed=True,U3_confirmed=True,U4_U5_can_remain_undecided=True,
            records=['protocol MD','protocol JSON','seed manifest','reference_machine.json','code hash list'],
            freeze_record_hash_external=True,next_stages='별도 지시 이후 진단 → pilot → (S,T) 산출 → baseline 측정'),
        identity_records=dict(code_hash_list='code_hash_list.csv',code_hash_list_sha256=sha(O/'code_hash_list.csv'),
            code_identity_evidence='code_identity_evidence.json',code_identity_evidence_sha256=sha(O/'code_identity_evidence.json')))
    guard(hashlib.sha256(protocol['source_md_verbatim'].encode('utf-8')).hexdigest()==MD_SHA,'STOP_INPUT_HASH_MISMATCH')
    guard(len(sections)==11 and [s['number'] for s in sections]==list(range(11)),'STOP_PROTOCOL_TRANSCRIPTION_MISMATCH')
    dump('protocol_v1.json',protocol)
    dump('pre_freeze_checks.json',dict(input_exists=True,input_hashes_match=True,F1='PASS',code_identity='RESOLVED',
        source_hashes_verified=96,machine_recorded=True,verbatim_MD_roundtrip_hash_match=True,
        structured_sections=11,measurement_executed=False,encoder_executed=False,decoder_executed=False,binary_built=False,
        D1_D5_executed=False,pilot_executed=False))
    print('PRE_FREEZE_READY: F1 PASS; identity RESOLVED; machine and protocol JSON recorded; no measurement/build.')

if __name__=='__main__':
    try:main()
    except Exception as exc:
        dump('STOP.json',dict(reason=str(exc),measurement_executed=False))
        raise
