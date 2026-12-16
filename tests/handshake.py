"""Verilator-to-verifier round trips with public seeds and real wire formats."""
import io
import tempfile
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'fpga'))
from device import Board

def simulate(data):
    commands = [tuple(line.split()) for line in data.decode().splitlines() if line.startswith('W ')]
    lines=''.join(f'{a} {int(b,16)}\n' for _,a,b in commands)
    lines+=''.join(f'11 {i}\n' for i in range(32))
    return list(map(int,subprocess.check_output(['./rtl'],input=lines,text=True).splitlines()))

def run(prefix,batches,output="-"):
    with subprocess.Popen(['./worker',prefix,output],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as p:
        print(batches,file=p.stdin,flush=True)
        pub=p.stdout.readline().strip()
        board=Board.__new__(Board)
        board.proc=Mock(stdin=io.BytesIO())
        board.receive=lambda *_:simulate(board.proc.stdin.getvalue())
        n,hits,cycles,last=board.job(int.from_bytes(bytes.fromhex(pub),'little'),prefix,batches)
        checks=' '.join(y.to_bytes(32,'little').hex() for y in last)
        result=p.communicate(f'{n} {hits:096x} {checks}\n')[0].strip()
        assert p.returncode==0 and (result=='none' or result.startswith(prefix))
        return pub,result

pub,result=run('deadbeef',300)
assert result=='none'
assert run(pub,1)[1]==pub
opposite=bytearray.fromhex(pub)
opposite[31]^=128
assert run(opposite.hex(),12)[1]=='none'
assert run('f',13)[1]!='none'
print('Public RTL/host checkpoints, masks, sign filtering, short tail and 25-window walk passed')

# Only public coordinates enter the simulator. Require an actual nonzero
# offset, so this cannot pass by checking the original seed-derived key.
with tempfile.TemporaryDirectory(dir='/dev/shm') as d:
    for attempt in range(8):
        path=Path(d)/f'walk-{attempt}.key'
        start,winner=run('a',12,path)
        if winner not in ('none',start):
            with path.open('rb') as key:
                subprocess.run(['./reimport',winner],stdin=key,check=True)
            break
    else:
        raise AssertionError('no nonzero walk offset tested')
