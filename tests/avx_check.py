"""Check all SIMD lanes, boundary cases, exact matches and temporary export."""
from pathlib import Path
import ctypes, ctypes.util, random, subprocess, tempfile, stat
p=2**255-19
rng=random.Random(1776)
edge=[0,1,18,19,2**52-1,2**208-1,p-1,p,p+1,p+18,2**255+4095*2**208-1]
pairs=[(x,y) for x in edge for y in edge]
pairs.extend((rng.randrange(p),rng.randrange(p)) for _ in range(2048))
pairs.extend([(p-1,p-1)]*(-len(pairs)%8))
cases=[]
refs=[]
for i in range(0,len(pairs),8):
    group=pairs[i:i+8]
    for op in range(4):
        digits=[((xy[j]>>(52*k))%(1<<52)) for j in range(2) for k in range(5) for xy in group]
        cases.append(' '.join(map(str,[op,*digits])))
        for a,b in group:
            refs.append([a*b,a+b,a-b,pow(a,p-2,p)][op]%p)
rows=subprocess.check_output(['build/avx-field'],input='\n'.join(cases)+'\n',text=True).splitlines()
assert len(rows)==len(refs)
for row,expect in zip(rows,refs):
    *digits,low=map(int,row.split())
    assert max(digits)<2**52 and digits[-1]<2**47+4096
    assert sum(x<<(52*k) for k,x in enumerate(digits))%p==expect
    assert low==expect%(1<<48)
print(len(rows),'vector field cases passed')

import hashlib
sodium=ctypes.CDLL(ctypes.util.find_library('sodium'))
assert sodium.sodium_init()>=0
def public(seed,i):
    buf=bytearray(hashlib.sha512(seed).digest()[:32])
    buf[0]&=248
    buf[-1]=(buf[-1]&63)|64
    s=(int.from_bytes(buf,'little')+8*i).to_bytes(32,'little')
    out=ctypes.create_string_buffer(32)
    assert sodium.crypto_scalarmult_ed25519_base_noclamp(out,s)==0
    return out.raw.hex()
keys=[public(bytes(32),i) for i in range(16416)]
for prefix in ['0','F','De','abc','04']+[keys[i][:n] for i,n in
            [(0,64),(7,63),(4095,12),(4096,11),(8191,13),(8192,64),(16383,32),(16415,64)]]:
    if prefix[:2] in ('00','ff'): continue
    count=len(keys)
    expected=[i for i,key in enumerate(keys) if key.startswith(prefix.lower()) and key[:2] not in ('00','ff')]
    data=subprocess.check_output(['build/bench-8192',str(count),'4',prefix],text=True)
    assert f'hits={len(expected)} first={expected[0] if expected else count} ' in data,data
print('Independent public walk, word boundaries and short-tail checks passed')
with tempfile.TemporaryDirectory(dir='/dev/shm') as d:
    path=Path(d)/'temp.key'
    command=['./meshvanity','--avx','--prefix','DeAd','--limit','8388608','--output',str(path)]
    report=subprocess.check_output(command,text=True)
    public_hex=report.split('Verified public key ')[1].splitlines()[0]
    assert public_hex.startswith('dead')
    with path.open('rb') as key:
        subprocess.run(['build/reimport',public_hex],stdin=key,check=True)
    assert path.stat().st_size==64 and stat.S_IMODE(path.stat().st_mode)==0o600
    assert subprocess.run(command,capture_output=True).returncode==2
    path.unlink()
    path.symlink_to(Path(d)/'missing')
    assert subprocess.run(command,capture_output=True).returncode==2 and not path.exists()
print('AVX export, exclusive creation and symlink refusal passed')
