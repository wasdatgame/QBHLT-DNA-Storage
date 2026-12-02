import difflib
import os
import shlex
import subprocess
from pathlib import Path

from stage2_inputs import OUT, CPP, CYG, pos, need, sha, read_json, write_json


def insert_once(content, marker, replacement):
    need(content.count(marker) == 1, 'STOP_TRACE_BUILD_MISMATCH', marker)
    return content.replace(marker, replacement, 1)


def main():
    plan = read_json(OUT/'INVOCATION_PLAN.json')['build']
    need(read_json(OUT/'S0_STATUS.json')['status'] == 'PASS', 'STOP_INPUT_MISSING', 'S0')
    build = OUT/'build'
    build.mkdir()
    cpp = build/CPP.name
    exe = build/'qblt_fallback_stage2_trace.exe'
    original = CPP.read_bytes().decode('utf-8')
    # The original file's newline convention is restored before writing the copy.
    eol = '\r\n' if '\r\n' in original else '\n'
    a = original.replace('\r\n','\n')
    b = insert_once(a, '#include <unordered_map>\n', '#include <tuple>\n#include <unordered_map>\n')
    b = insert_once(b,'    int fallback_success{};\n', '''    int fallback_success{};
    std::vector<int> trace_file_rows;
    std::vector<int> trace_folder_rows;
    std::vector<int> trace_equation_order;
''')
    b = insert_once(b,'const Context &ctx, int pool_size) {',
                    'const Context &ctx, int pool_size, bool trace_enabled) {')
    b = insert_once(b,'        equations.push_back({h->second, dna_payload(origin_seq.second)});\n',
                    '''        equations.push_back({h->second, dna_payload(origin_seq.second)});
        if (trace_enabled) {
            out.trace_equation_order.push_back(row);
            auto &origin_rows = origin_seq.first == 0 ? out.trace_file_rows : out.trace_folder_rows;
            origin_rows.push_back(row);
        }
''')
    b = insert_once(b, '    out.equations_used = static_cast<int>(equations.size());\n',
                    '''    out.equations_used = static_cast<int>(equations.size());
    if (trace_enabled) {
        std::sort(out.trace_file_rows.begin(), out.trace_file_rows.end());
        std::sort(out.trace_folder_rows.begin(), out.trace_folder_rows.end());
    }
''')
    b = insert_once(b,'static Args parse_args(int argc, char **argv) {', '''static void write_stage2_trace(const std::vector<Result> &rows, const fs::path &path) {
    if (fs::exists(path)) throw std::runtime_error("trace output already exists: " + path.string());
    std::vector<const Result *> order;
    order.reserve(rows.size());
    for (const auto &row : rows) order.push_back(&row);
    std::sort(order.begin(), order.end(), [](const auto *left, const auto *right) {
        return std::tie(left->barcode, left->trial, left->folder_rsn)
             < std::tie(right->barcode, right->trial, right->folder_rsn);
    });
    std::ofstream out(path);
    if (!out) throw std::runtime_error("cannot open trace output: " + path.string());
    out << "barcode,trial,folder_rsn,file_rows,folder_rows,equation_order,equations_used,"
           "recovered_all_symbols,recovered_target_symbols,target_value_mismatches,"
           "inconsistent_equations,fallback_success\\n";
    auto list = [&](const std::vector<int> &ids) {
        bool first = true;
        for (int id : ids) { if (!first) out << ' '; out << id; first = false; }
    };
    for (const auto *row : order) {
        const auto n = static_cast<std::size_t>(row->equations_used);
        if (row->trace_equation_order.size() != n ||
            row->trace_file_rows.size() + row->trace_folder_rows.size() != n)
            throw std::runtime_error("stage2 trace equation coverage mismatch");
        out << row->barcode << ',' << row->trial << ',' << row->folder_rsn << ',';
        list(row->trace_file_rows); out << ',';
        list(row->trace_folder_rows); out << ',';
        list(row->trace_equation_order);
        out << ',' << row->equations_used << ',' << row->recovered_all_symbols
            << ',' << row->recovered_target_symbols << ',' << row->target_value_mismatches
            << ',' << row->inconsistent_equations << ',' << row->fallback_success << '\\n';
    }
    out.close();
    if (!out) throw std::runtime_error("cannot write stage2 trace output: " + path.string());
}

static Args parse_args(int argc, char **argv) {''')
    b = insert_once(b,'        Args a = parse_args(argc, argv);\n',
                    '''        Args a = parse_args(argc, argv);
        const char *trace_path = std::getenv("OMEGA_STAGE2_TRACE_PATH");
        const bool trace_enabled = trace_path && *trace_path;
''')
    b = insert_once(b,'ctx, static_cast<int>(pool.size()));',
                    'ctx, static_cast<int>(pool.size()), trace_enabled);')
    b = insert_once(b,'        write_per_trial_results(fallback_rows, a.output_dir / "fallback_per_trial.csv");\n',
                    '''        write_per_trial_results(fallback_rows, a.output_dir / "fallback_per_trial.csv");
        if (trace_enabled) write_stage2_trace(fallback_rows, fs::path(trace_path));
''')
    cpp.write_bytes(b.replace('\n',eol).encode('utf-8'))
    diff = ''.join(difflib.unified_diff(a.splitlines(keepends=True), b.splitlines(keepends=True),
                                       fromfile=f'original/{CPP.name}', tofile=f'instrumented/{CPP.name}'))
    (build/'STAGE2_TRACE.diff').write_text(diff,encoding='utf-8',newline='\n')
    env=os.environ.copy()
    env.update(PATH=str(CYG)+os.pathsep+env.get('PATH',''), LC_ALL='C.UTF-8', LANG='C.UTF-8',
               TEMP=str(build), TMP=str(build), TMPDIR=pos(build))
    driver = [str(CYG/'bash.exe'),'--noprofile','--norc','-c']
    version = subprocess.check_output(driver+['g++ --version'],cwd=build,env=env,encoding='utf-8').splitlines()[0]
    need(version.split()[-1] == plan['reference_version'].split()[-1],
         'STOP_BUILD_RECORD_MISSING', version + ' vs ' + plan['reference_version'])
    argv=['g++',*plan['options'],pos(cpp),'-o',pos(exe)]
    with (build/'stdout.log').open('xb') as so, (build/'stderr.log').open('xb') as se:
        status=subprocess.run(driver+['exec '+shlex.join(argv)],cwd=build,env=env,stdout=so,stderr=se).returncode
    record={**plan,'instrumented_command':argv,'compiler_version':version,'compiler_sha256':sha(CYG/'g++.exe'),
            'source':str(cpp),'source_sha256':sha(cpp),'frozen_source_sha256':sha(CPP),
            'binary':str(exe),'binary_sha256':sha(exe) if exe.is_file() else None,
            'diff':str(build/'STAGE2_TRACE.diff'),'diff_sha256':sha(build/'STAGE2_TRACE.diff'),
            'diff_lines':len(diff.splitlines()),'exit_code':status}
    write_json(OUT/'TRACE_BUILD_RECORD.json',record)
    need(status == 0 and exe.is_file(),'STOP_TRACE_BUILD_MISMATCH','See build/stderr.log')
    print(record['binary_sha256'],record['diff_lines'])


if __name__=='__main__':
    main()
