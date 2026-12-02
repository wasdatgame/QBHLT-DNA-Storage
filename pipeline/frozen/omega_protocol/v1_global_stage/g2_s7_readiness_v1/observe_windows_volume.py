import os,sys,time,ctypes,csv
from datetime import datetime,timedelta,timezone
from pathlib import Path
OUT=Path(__file__).resolve().parent
KST=timezone(timedelta(hours=9))
def volume_sample():
    totals=[ctypes.c_ulonglong() for _ in range(3)]
    fn=ctypes.WinDLL('kernel32',use_last_error=True).GetDiskFreeSpaceExW
    fn.argtypes=[ctypes.c_wchar_p]+[ctypes.POINTER(ctypes.c_ulonglong)]*3
    fn.restype=ctypes.c_int
    if not fn(str(OUT.anchor),*(ctypes.byref(x) for x in totals)):
        raise ctypes.WinError(ctypes.get_last_error())
    return [datetime.now(KST).isoformat(timespec='milliseconds'),*(v.value for v in totals)]
with (OUT/'WINDOWS_VOLUME_OBSERVATIONS.csv').open('x',newline='',encoding='utf8') as f:
    writer=csv.writer(f)
    writer.writerow(['at_kst','free_to_caller_bytes','volume_capacity_bytes','volume_free_bytes'])
    for x in range(20):
        writer.writerow(volume_sample())
        f.flush()
        if (OUT/'FAILED_PAIR_WINDOWS_CRN_AUDIT.json').exists() or (OUT/'FAILED_PAIR_STOP.json').exists():
            break
        time.sleep(2)

