"""Isolated native-source observer. Never builds or replaces production binaries."""
from scope import *
from windows_probe import run_stage,tree_module,host_env
from threading import Event
import subprocess,struct,difflib,traceback
from h20_common import common_tables

BUILD=G/'posthoc_stage2_trace_288'
SRC=BUILD/'build/qblt_fallback_global_gaussian_exact.cpp'

def write(p,t):
    with p.open('x',encoding='utf8',newline='\n') as f:f.write(t)

def build(target):
    receipt=jd(BUILD/'TRACE_BUILD_RECORD.json')
    source=info(SRC,receipt['source_sha256'] if 'source_sha256' in receipt else None)
    baseline=info(BUILD/'build/qblt_fallback_stage2_trace.exe','cdf248f4dd4e570c7f58e43bd80a6b697d3500f9cd3581d71b29917e4988cbfa')
    compiler=info(receipt['compiler'],receipt['compiler_sha256'])
    cfg=SRC.read_text(encoding='utf8')
    begin='                std::size_t depth_index = 0;'
    setup='''                const char *audit_read_dir = std::getenv("QBHLT_AUDIT_READ_DIR");
                if (!audit_read_dir || !*audit_read_dir) throw std::runtime_error("observer requires isolated output");
                auto audit_path = fs::path(audit_read_dir) / (attempt.barcode + ".reads");
                if (fs::exists(audit_path)) throw std::runtime_error("observer read output exists");
                std::ofstream audit_stream(audit_path, std::ios::out | std::ios::binary);
                if (!audit_stream) throw std::runtime_error("cannot open observer read output");
'''
    capture='''                    if (position <= 15000) {
                        const auto n = static_cast<unsigned>(read.size());
                        if (n > 65535) throw std::runtime_error("observer read length");
                        const char size_bytes[2] = {static_cast<char>(n & 255u), static_cast<char>((n >> 8) & 255u)};
                        audit_stream.write(size_bytes, 2);
                        audit_stream.write(read.data(), static_cast<std::streamsize>(n));
                        if (!audit_stream) throw std::runtime_error("observer read write failed");
                    }
'''
    middle='                    auto [entry, inserted] = exact_counts.try_emplace(read);'
    end='                        if (++depth_index == a.folder_rsns.size()) break;'
    check_final='''                        if (position == 15000) {
                            audit_stream.flush();
                            if (!audit_stream) throw std::runtime_error("observer flush failed");
                        }
'''
    stop(all(cfg.count(x)==1 for x in (begin,middle,end)),'STOP_OBSERVER_SOURCE_ANCHOR')
    observer=cfg.replace(begin,setup+begin).replace(middle,capture+middle).replace(end,check_final+end)
    out=target/'isolated_trace_observer.cpp'
    write(out,observer)
    write(OUT/'ISOLATED_READ_OBSERVER.diff',''.join(difflib.unified_diff(cfg.splitlines(keepends=True),
             observer.splitlines(keepends=True),fromfile=SRC.name,tofile=out.name)))
    exe=target/'isolation_observer.exe'
    opts=receipt['options']
    argv=['g++',*opts,pos(out),'-o',pos(exe)]
    bash=[str(CYG/'bash.exe'),'--noprofile','--norc','-c','exec '+shlex.join(argv)]
    with (target/'build.stdout').open('xb') as outlog,(target/'build.stderr').open('xb') as err:
        done=subprocess.run(bash,cwd=target,env=host_env({},bash[0]),stdout=outlog,stderr=err,timeout=180)
    stop(done.returncode==0 and exe.is_file(),'STOP_ISOLATED_OBSERVER_BUILD')
    return exe,dict(source=source,observer_source=info(out),production_exe=baseline,isolated_exe=info(exe),
                    compiler=compiler,argv=bash,notes='Writes framed read sequence after the existing IDS draw, before table insertion. No RNG consumed.')

def compare():
    pins()
    x=choose()
    target=test_root(OUT/'ob')
    exe,toolchain=build(target)
    old=OUT/'native/H15'
    roots={}
    for h in (15,20):
        label='H'+str(h)
        root=test_root(target/label)
        run_stage(tree_module(),x,'trace',root,Event(),h15=old,h=h,observer=exe)
        official=OUT/'native'/label
        for n in ('r02_t01.csv','fallback/fallback_per_trial.csv','fallback/fallback_decoding_results.csv',
                  'fallback/folder_bias_summary.csv','fallback/oligo_abundance_profile.csv'):
            stop(sha(root/n)==sha(official/n),'STOP_OBSERVER_CHANGES_SCIENTIFIC_OUTPUT '+label+' '+n)
        roots[h]=root
    def framed(folder):
        items={}
        for f in (folder/'observer_reads').glob('*.reads'):
            pieces=f.read_bytes()
            offset=n=0
            while offset<len(pieces):
                stop(offset+2<=len(pieces),'STOP_OBSERVER_FRAME_LENGTH')
                size=struct.unpack_from('<H',pieces,offset)[0]
                offset+=2+size;n+=1
            stop(offset==len(pieces) and n==15000,'STOP_OBSERVER_FRAME_COUNT')
            items[f.stem]=dict(sha256=hashlib.sha256(pieces).hexdigest(),read_count=n,bytes=len(pieces))
        return items
    old_reads=framed(roots[15]);new_reads=framed(roots[20])
    stop(old_reads==new_reads and len(old_reads)>0,'STOP_OBSERVED_STAGE2_READ_STREAM')
    record('STAGE2_READ_STREAM_OBSERVER.json',dict(status='PASS',scope='public G0 r02 trial 1, isolated diagnostic binary',
           clock_kst=kt(),build=toolchain,common_prefix_depth=15000,matched_barcodes=len(old_reads),
           framed_read_records=sum(p['read_count'] for p in old_reads.values()),
           stage2_through_15000_h15=old_reads,stage2_through_15000_h20=new_reads,
           frozen_native_output_hash_parity_each_horizon='Exact trace, checkpoint and summary/profile bytes',
           observer_binary_is_not_production=True))
if __name__=='__main__':
    try:compare()
    except Exception as exc:
        if not (OUT/'OBSERVER_STOP.json').exists():
            record('OBSERVER_STOP.json',dict(status='STOP_ISOLATED_READ_OBSERVER',reason=str(exc),traceback=traceback.format_exc()))
        raise
