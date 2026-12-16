import ctypes
from ctypes.util import find_library
import random
import subprocess
from points import P,STEP,add,encode,paired_commands

rng = random.Random(42)
inputs = []
expected = []
def words(n):
    return [(n>>(32*i))&0xffffffff for i in range(8)]

edge = [0,1,18,19,2**254,P-2,P-1]
for a,b in [(a,b) for a in edge for b in edge]+[(rng.randrange(P),rng.randrange(P)) for _ in range(2000)]:
    for op,value in enumerate([a*b,a+b,a-b]):
        inputs.append([10,op,*words(a),*words(b)])
        expected.append(words(value%P))

points = [STEP]
for _ in range(768):
    points.append(add(points[-1],STEP))
sodium = ctypes.CDLL(find_library('sodium'))
assert sodium.sodium_init()>=0
prefixes = ['deadbeef','0','F','abc']
for i in range(768):
    out = ctypes.create_string_buffer(32)
    scalar = ((i+1)*8).to_bytes(32,'little')
    assert sodium.crypto_scalarmult_ed25519_base_noclamp(out,scalar)==0
    assert int.from_bytes(out.raw,'little')==encode(points[i])
    if i in [0,1,31,32,63,95,96,127]:
        prefixes.append(out.raw.hex())
keys=[encode(p).to_bytes(32,'little') for p in points]
for i in (173,191,192,193,255,364,383,384,385,529,575,600,767):
    prefixes.append(keys[i].hex())
# Four consecutive public starting points at arbitrary scalars, using libsodium
# directly to cross-check both independent center calculations and every mask bit.
for _ in range(4):
    scalar0=rng.randrange(2**251,2**252-768)*8
    pubkeys=[]
    for j in range(768):
        out=ctypes.create_string_buffer(32)
        assert sodium.crypto_scalarmult_ed25519_base_noclamp(out,(scalar0+8*j).to_bytes(32,'little'))==0
        pubkeys.append(out.raw)
    prefix='a'
    inputs.extend(paired_commands(int.from_bytes(pubkeys[0],'little'),prefix,24,5678))
    hits=sum(1<<j for j,key in enumerate(pubkeys[:384]) if key.hex().startswith(prefix))
    assert hits
    checks=[int.from_bytes(pubkeys[j],'little')%(1<<255) for j in [0,192]]
    for addr,n in enumerate([5678,12,0,24765,*words(hits),*words(hits>>256)[:4],*words(checks[0]),*words(checks[1])]):
        inputs.append([11,addr])
        expected.append([n])
for prefix in prefixes:
    inputs.extend(paired_commands(encode(STEP),prefix,24,1234))
    for i in range(2):
        hits = sum(1<<j for j,key in enumerate(keys[i*384:i*384+384])
                   if key[0] not in (0,255) and key.hex().startswith(prefix.lower()))
        if hits: break
    def y(j): return encode(points[i*384+j])%(1<<255)
    result_words = [1234,(i+1)*12,0,(i+1)*24765,*words(hits),*words(hits>>256)[:4],*words(y(0)),*words(y(192))]
    for addr,n in enumerate(result_words):
        inputs.append([11,addr])
        expected.append([n])
result = subprocess.check_output(['./rtl'],input=''.join(' '.join(map(str,row))+'\n' for row in inputs),text=True)
rows = result.splitlines()
assert len(rows)==len(expected)
for i,(row,ref) in enumerate(zip(rows,expected)):
    assert list(map(int,row.split()))==ref,(i,row,ref)
print(f'6147 field operations and {len(prefixes)+4} search jobs passed')
