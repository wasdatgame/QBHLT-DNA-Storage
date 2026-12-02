from common import *
import difflib,shutil

def main():
 parent=C/'qblt_fallback_global_gaussian_exact.cpp';gate(parent)
 original=parent.read_text(encoding='utf-8');s=original
 s=s.replace('    int fallback_success{};','    int fallback_success{};\n    std::string diagnostic_recovered_state;')
 anchor='    out.inconsistent_equations = inconsistent;'
 observe='''    std::ostringstream diagnostic_state;
    diagnostic_state << std::hex << std::setfill('0');
    for (const auto &symbol : recovered) {
        diagnostic_state << (symbol ? "1:" : "0:");
        if (symbol) for (auto byte : *symbol) diagnostic_state << std::setw(2) << static_cast<unsigned>(byte);
        diagnostic_state << ';';
    }
    out.diagnostic_recovered_state = diagnostic_state.str();
'''
 guard(s.count(anchor)==1,'instrumentation anchor missing');s=s.replace(anchor,observe+anchor)
 anchor='                std::size_t depth_index = 0;'
 s=s.replace(anchor,'''                const std::string diagnostic_tag = attempt.barcode + "_" + std::to_string(attempt.trial);
                std::ofstream diagnostic_indices(a.output_dir / (diagnostic_tag + ".indices"));
                std::ofstream diagnostic_states(a.output_dir / (diagnostic_tag + ".states"));
                std::ofstream diagnostic_recovered(a.output_dir / (diagnostic_tag + ".recovered"));
                diagnostic_states << 0 << '\\t' << trial_seed << '\\t' << sampling_rng << '\\t' << error_rng << '\\n';
'''+anchor)
 old='''                    std::string read = inject_ids(
                        pool[pick(sampling_rng)], error_rng, a);'''
 new='''                    const auto diagnostic_index = pick(sampling_rng);
                    diagnostic_indices << diagnostic_index << '\\n';
                    std::string read = inject_ids(
                        pool[diagnostic_index], error_rng, a);'''
 guard(s.count(old)==1,'instrumentation sampling anchor');s=s.replace(old,new)
 anchor='                        if (++depth_index == a.folder_rsns.size()) break;'
 s=s.replace(anchor,'''                        diagnostic_states << position << '\\t' << trial_seed << '\\t' << sampling_rng << '\\t' << error_rng << '\\n';
                        diagnostic_recovered << position << '\\t' << fallback_rows[ai * a.folder_rsns.size() + depth_index].diagnostic_recovered_state << '\\n';
'''+anchor)
 (D/'instrumentation/fallback_parent.cpp').write_bytes(parent.read_bytes())
 (D/'instrumentation/fallback_observe.cpp').write_text(s,encoding='utf-8')
 (D/'instrumentation/fallback_observe.diff').write_text(''.join(difflib.unified_diff(original.splitlines(True),s.splitlines(True),fromfile=str(parent),tofile='fallback_observe.cpp')),encoding='utf-8')
 pyparent=C/'sampling_total_gaussian_file.py';gate(pyparent);pys=pyparent.read_text(encoding='utf-8')
 (D/'instrumentation/sampling_parent.py').write_bytes(pyparent.read_bytes())
 pys=pys.replace('    paths = {','    diagnostic_indices = hashlib.sha256()\n    diagnostic_initial = repr((sampling_rng.getstate(), error_rng.getstate()))\n    paths = {')
 pys=pys.replace('            seen.add(index)','            diagnostic_indices.update((str(index)+"\\n").encode("ascii"))\n            seen.add(index)')
 pys=pys.replace('    return results\n\n\n_POOLS:', '''    import json
    diagnostic = dict(trial_seed=seed, indices_sha256=diagnostic_indices.hexdigest(),
        initial_state_sha256=hashlib.sha256(diagnostic_initial.encode()).hexdigest(),
        final_sampling_state_sha256=hashlib.sha256(repr(sampling_rng.getstate()).encode()).hexdigest(),
        final_error_state_sha256=hashlib.sha256(repr(error_rng.getstate()).encode()).hexdigest())
    (barcode_root / f"diagnostic_{trial:03d}.json").write_text(json.dumps(diagnostic,sort_keys=True))
    return results


_POOLS:''')
 guard('diagnostic_initial' in pys and 'diagnostic_{trial:03d}' in pys,'sampling instrumentation anchor')
 (D/'instrumentation/sampling_observe.py').write_text(pys,encoding='utf-8')
 (D/'instrumentation/sampling_observe.diff').write_text(''.join(difflib.unified_diff(pyparent.read_text(encoding='utf-8').splitlines(True),pys.splitlines(True),fromfile=str(pyparent),tofile='sampling_observe.py')),encoding='utf-8')
 run('build_observer',['/usr/bin/g++','-O3','-DNDEBUG','-std=c++17','-fopenmp',pos(D/'instrumentation/fallback_observe.cpp'),'-o',pos(D/'instrumentation/fallback_observe.exe')],parents=[parent])
 outputs={str(p):sha(p) for p in (D/'instrumentation').iterdir() if p.is_file()}
 dump('instrumentation/identity.json',dict(parents={str(parent):sha(parent),str(pyparent):sha(pyparent)},outputs=outputs,changes='Only RNG/state/index/recovered-state observations; no altered decisions.'))
 for arm in 'ABC':
  rows=read(N/f'decoder/{arm}/file_decode/decode_results_all.csv')
  for prefix in PREFIXES:write(f'inputs/{arm}_{prefix}.csv',[r for r in rows if r['prefix']==prefix and 1<=int(r['trial'])<=3])
 dump('D0_gate.json',dict(status='PASS',at=now(),code_files_checked=len(FROZEN),frozen_hashes={n:sha(F/n) for n in ['input/Omega_Baseline_Evaluation_Protocol_v1.md','seed_manifest.csv','freeze_record.json']},measurement_started_after_interpretation_note=True))
 print('Preparation COMPLETE; parent identity PASS; observation copies built under diagnostics only.')
if __name__=='__main__':main()
