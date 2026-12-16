const get=s=>document.querySelector(s)
const count=get('#threads'), field=get('#prefix'), button=get('button'), output=get('output'), link=get('a[download="meshcore.key"]')
const reveal=get('#hex'), code=get('#hex code'), copy=get('#hex button'), slow=get('#fallback')
copy.onclick=async()=>{
    try {await navigator.clipboard.writeText(code.textContent); copy.textContent='Copied'}
    catch {getSelection().selectAllChildren(code); copy.textContent='Selected, copy manually'}
}
count.value=Math.min(64,navigator.hardwareConcurrency||4)
// Smallest module using a SIMD instruction (v128.const, drop).
const simd=WebAssembly.validate(new Uint8Array([0,97,115,109,1,0,0,0,1,4,1,96,0,0,3,2,1,0,10,23,1,21,0,253,12,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,26,11]))
get('#simd').hidden=simd
slow.checked=slow.disabled=!simd
let workers=[]
function stop(msg) {
    workers.forEach(w=>w.terminate())
    workers=[]
    output.textContent=msg
    button.textContent='Start search'
    field.disabled=count.disabled=false
    slow.disabled=!simd
}
get('form').onsubmit=async e=>{
    e.preventDefault()
    if(workers.length) return stop('Stopped')
    const prefix=field.value.toLowerCase()
    if(/^(00|ff)/.test(prefix)) return stop('MeshCore excludes 00 and ff')
    if(!link.hidden) URL.revokeObjectURL(link.href)
    link.hidden=true
    reveal.hidden=true
    reveal.open=false
    code.textContent=''
    copy.textContent='Copy hex'
    const totals=Array(Number(count.value)).fill(0)
    const expected=16**prefix.length*(/^[0f]$/.test(prefix)?16/15:1)
    const fast=simd&&!slow.checked
    const start=performance.now()
    button.disabled=field.disabled=count.disabled=slow.disabled=true
    output.textContent='Loading WebAssembly…'
    try {
        const module=await WebAssembly.compileStreaming(fetch(fast?'walk.wasm':'walk-scalar.wasm'))
        button.textContent='Stop'
        totals.forEach((_,i)=>{
            const worker=new Worker('worker.js',{type:'module'})
            workers.push(worker)
            worker.onerror=e=>{if(workers[i]===worker) stop(e.message)}
            worker.onmessage=({data})=>{
                if(workers[i]!==worker) return
                if(data.error) return stop(data.error)
                if(data.key) {
                    stop('Public key '+data.pub)
                    link.href=URL.createObjectURL(new Blob([data.key]))
                    code.textContent=Array.from(data.key,b=>b.toString(16).padStart(2,'0')).join('')
                    data.key.fill(0)
                    link.hidden=reveal.hidden=false
                    return
                }
                totals[i]=data.count
                const n=totals.reduce((a,b)=>a+b), rate=1000*n/(performance.now()-start)
                output.textContent=n.toLocaleString()+' candidates · '+(rate/1e6).toFixed(2)+' M/s · mean ETA '+(expected/rate).toFixed(1)+' s'+(fast?'':' · SIMD off')
            }
            worker.postMessage({module,prefix})
        })
    } catch(error) {stop(String(error))}
    finally {button.disabled=false}
}
