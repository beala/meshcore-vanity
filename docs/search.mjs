export const hex = bytes => Array.from(bytes, b=>b.toString(16).padStart(2,'0')).join('')
const word = digits => new DataView(Uint8Array.from(digits.padEnd(8,'0').match(/../g), x=>parseInt(x,16)).buffer).getUint32(0,true)

export function search(w,prefix,report) {
    if (!/^[0-9a-f]{1,8}$/.test(prefix) || /^(00|ff)/.test(prefix)) throw Error('Invalid MeshCore prefix')
    const mask=word('f'.repeat(prefix.length)), target=word(prefix)
    const scalar=new Uint8Array(w.memory.buffer,w.origin(),32)
    const block=2048
    // Use a fresh secret per worker and per search. Discard the entire
    // walk after a hit so two exported identities never share a walk.
    do {
        crypto.getRandomValues(scalar)
        scalar[0]&=248
        scalar[31]=(scalar[31]&63)|64
    } while (scalar[31]===127 && scalar.slice(25,31).every(x=>x===255))
    w.init()
    let last=performance.now()
    for(let base=0;base<2**48;base+=block) {
        const hit=w.scan(mask,target)
        if(hit!==block) {
            let carry=8*(base+hit)
            for(let i=0;i<32;i++) {
                carry+=scalar[i]
                scalar[i]=carry&255
                carry=Math.floor(carry/256)
            }
            const pub=hex(new Uint8Array(w.memory.buffer,w.public_key(),32))
            if(!pub.startsWith(prefix) || /^(00|ff)/.test(pub)) throw Error('Public key check failed')
            const key=new Uint8Array(64)
            key.set(scalar)
            crypto.getRandomValues(key.subarray(32))
            scalar.fill(0)
            return {pub,key,count:base+block}
        }
        if(performance.now()-last>250) {
            report({count:base+block})
            last=performance.now()
        }
    }
    throw Error('Walk exhausted')
}
