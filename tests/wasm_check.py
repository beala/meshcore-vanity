"""Compare every projected prefix against libsodium and verify ephemeral exports."""
import ctypes, ctypes.util, subprocess, sys
sodium=ctypes.CDLL(ctypes.util.find_library('sodium'))
assert sodium.sodium_init()>=0
def node(js):
    return subprocess.check_output(['node','--input-type=module','-e',"""
        import {readFileSync} from 'node:fs'
        import {search} from './docs/search.mjs'
        const {instance:{exports:w}}=await WebAssembly.instantiate(readFileSync('"""+sys.argv[1]+"""'))
        """+js])
data=node("""
    const s=new Uint8Array(w.memory.buffer,w.origin(),32)
    s[31]=64
    w.init()
    for(let i=0;i<12;i++) {
        const hit=w.scan(255,222)
        const words=new Uint32Array(w.memory.buffer,w.prefixes(),2048)
        const first=words.findIndex(x=>(x&255)===222)
        if(hit!==(first<0?2048:first)) throw Error('SIMD hit mismatch')
        process.stdout.write(Buffer.from(new Uint8Array(words.buffer,words.byteOffset,8192)))
    }
""")
assert len(data)==12*8192
out=ctypes.create_string_buffer(32)
for i in range(len(data)//4):
    assert sodium.crypto_scalarmult_ed25519_base_noclamp(out,((1<<254)+8*i).to_bytes(32,'little'))==0
    assert out.raw[:4]==data[4*i:4*i+4],i
print(sys.argv[1],len(data)//4,'WASM prefixes matched libsodium')
for prefix in ['0','f','dead','cafe1']:
    result=node("""
        const r=search(w,'"""+prefix+"""',()=>{})
        process.stdout.write(r.pub)
        process.stdout.write(r.key)
    """)
    assert len(result)==128 and result.startswith(prefix.encode())
    assert sodium.crypto_scalarmult_ed25519_base_noclamp(out,result[64:96])==0
    assert out.raw.hex()==result[:64].decode()

# Exercise repeated center advances and both halves of a long walk near
# the upper clamping boundary. Check the first and last SIMD groups.
start=(1<<255)-(1<<25)
samples=node("""
    const s=new Uint8Array(w.memory.buffer,w.origin(),32)
    s.fill(255)
    s[31]=127
    s.fill(0,0,3)
    s[3]=254
    w.init()
    const words=new Uint32Array(w.memory.buffer,w.prefixes(),2048)
    const out=[]
    for(let block=0;block<1024;block++){
        w.scan(-1,0xefbeadde)
        if(block%31===0) out.push(...words.slice(0,4),...words.slice(1020,1028),...words.slice(-4))
    }
    process.stdout.write(Buffer.from(new Uint32Array(out).buffer))
""")
pos=0
for block in range(0,1024,31):
    for i in [*range(4),*range(1020,1028),*range(2044,2048)]:
        scalar=start+8*(2048*block+i)
        assert sodium.crypto_scalarmult_ed25519_base_noclamp(out,scalar.to_bytes(32,'little'))==0
        assert out.raw[:4]==samples[pos:pos+4],(block,i)
        pos+=4
assert pos==len(samples)
print(pos//4,'additional prefixes matched over 2,097,152 candidates')
