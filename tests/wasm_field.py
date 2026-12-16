"""Compare signed SIMD limbs and in-place multiplication with Python integers."""
import random
import struct
import subprocess
import sys

rng = random.Random(25519)
p = 2**255-19
bounds = [(1 << (25-i%2))*101//100 for i in range(10)]
extremes = [[sign*m for m in bounds] for sign in (-1,1)]
extremes += [[(-1)**(i+phase)*m for i,m in enumerate(bounds)] for phase in range(2)]
extremes += [[n]+[0]*9 for n in (0,1,-1,19)]
cases = [(a,b) for a in extremes for b in extremes]
cases += [([rng.randint(-m,m) for m in bounds],[rng.randint(-m,m) for m in bounds])
          for _ in range(4096)]
cases = [([u*scale for u in a],[v*(3-scale) for v in b])
         for a,b in cases for scale in (1,2)]
def value(digits):
    return sum(x << ((51*i+1)//2) for i,x in enumerate(digits)) % p

payload = bytearray()
for i in range(0,len(cases),4):
    for side in (0,1):
        for limb in range(10):
            payload.extend(struct.pack('<4i',*(a[side][limb] for a in cases[i:i+4])))
result = subprocess.check_output(['node','-e',"""
const fs=require('fs')
const w=new WebAssembly.Instance(new WebAssembly.Module(fs.readFileSync(process.argv[1]))).exports
const data=fs.readFileSync(0), mem=Buffer.from(w.memory.buffer,w.inputs(),320)
const result=Buffer.alloc(data.length/2)
for(let i=0;i<data.length;i+=320) {
    data.copy(mem,0,i,i+320)
    w.multiply()
    mem.copy(result,i/2,0,160)
}
process.stdout.write(result)
""",sys.argv[1]],input=payload)
for i,(a,b) in enumerate(cases):
    z=struct.unpack_from('<40i',result,(i//4)*160)[i%4::4]
    assert all(abs(x)<=m for x,m in zip(z,bounds)),(i,z)
    assert value(z)==value(a)*value(b)%p,i
print(sys.argv[1],len(cases),'WASM lane products and carry bounds passed')
