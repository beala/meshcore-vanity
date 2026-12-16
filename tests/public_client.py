"""Exercise Remote verifier locally. Public offsets are evaluated with Python."""
import subprocess
import tempfile
from pathlib import Path
import stat
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'fpga'))
from points import STEP,add,encode,affine

def case(fault):
    with tempfile.TemporaryDirectory(dir='/dev/shm') as tmp:
        key=Path(tmp)/'test.key'
        with subprocess.Popen(['build/client','a',str(key)],stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as proc:
            print(64,file=proc.stdin,flush=True)
            start=bytes.fromhex(proc.stdout.readline().strip())
            check=int.from_bytes(start[:6],'little')
            point=affine(int.from_bytes(start,'little'))
            first=2048
            matches=0
            for i in range(2048):
                pub=encode(point).to_bytes(32,'little').hex()
                if pub.startswith('a'):
                    if not matches:
                        first=i
                        expected=pub
                    matches+=1
                else:
                    wrong=i
                point=add(point,STEP)
            assert matches
            if fault=='checkpoint': check^=1
            if fault=='false-hit': first,matches=wrong,1
            if fault=='count': matches=2049
            out,err=proc.communicate(f'{first} {matches} {check} 1000\n',timeout=5)
            if fault:
                assert proc.returncode==1 and not key.exists(),(err,fault)
            else:
                assert proc.returncode==0 and out.split()[0]==expected,err
                with key.open('rb') as stream:
                    subprocess.run(['build/reimport',expected],stdin=stream,check=True)
                assert key.stat().st_size==64 and stat.S_IMODE(key.stat().st_mode)==0o600

for fault in ('checkpoint','false-hit','count',None):
    case(fault)
print('Public client checkpoint, false hit, count and exclusive export checks passed')
