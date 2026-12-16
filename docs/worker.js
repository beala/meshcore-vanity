import {search} from './search.mjs'
onmessage=async ({data:{module,prefix}})=>{
    try {
        const result=search(new WebAssembly.Instance(module).exports,prefix,m=>postMessage(m))
        postMessage(result,[result.key.buffer])
    } catch(error) {postMessage({error:String(error)})}
}
