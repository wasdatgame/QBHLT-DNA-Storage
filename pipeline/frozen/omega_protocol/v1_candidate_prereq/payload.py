from gates import *
def payload(path):
    stream=path.read_bytes().splitlines(keepends=True)[1296:]
    require(len(stream)==204 and all(len(x)==417 and x[-1:]==b'\n' and set(x[:-1])<=set(b'01') for x in stream),'global droplet format')
    # Rows in native order; exclude 8 barcode, 32 seed and trailing 16 CRC bits.
    return digest(b''.join(x[40:400]+b'\n' for x in stream))
def results():
    for r,g in sorted(available):
        src=Q/'runs/NATIVE_RSD_GATE'/f'r{r:02}'/g/'droplets.txt';p=payload(src)
        can=Q/'runs/CANARY_GATE'/f'r{r:02}'/g/'droplets.txt'
        if can.exists():require(p==payload(can),'STOP_CANDIDATE_GLOBAL_DRIFT')
        yield dict(r=r,prefix=g,global_payload_360bit_rows_sha256=p,source='NATIVE_REPLAY',canary_equal='YES' if can.exists() else 'N/A')
if __name__=='__main__':table(Q/'C3_GLOBAL_PAYLOAD.csv',results())

