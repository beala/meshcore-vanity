"""Compare the deployed Gessaman module with our walk in isolated browser profiles."""
import sys, http.server, os, pathlib, shutil, signal, subprocess, tempfile, time
from urllib.request import urlopen
from hashlib import sha256

page = """<script type=module>
async function trial(kind) {
 const workers = Array.from({length:16},()=>new Worker('bench.js',{type:'module'}))
 function send(msg) {
   return Promise.all(workers.map(w=>new Promise((ok,fail)=>{
     w.onerror=e=>fail(e.message)
     w.onmessage=e=>typeof e.data==='number'?ok(e.data):fail(e.data)
     w.postMessage(msg)
   })))
 }
 try {
   await send(kind)
   const start=performance.now()
   const counts=await send('run')
   return [kind,counts.reduce((a,b)=>a+b)*1000/(performance.now()-start)]
 } finally {workers.forEach(w=>w.terminate())}
}
try {
 for(const kind of ['ours','gessaman','gessaman','ours','ours','gessaman'])
   await fetch('/rate?'+(await trial(kind)).join('='))
 await fetch('/done')
} catch(e) {await fetch('/done?'+encodeURIComponent(e))}
</script>"""
worker = """
let batch
onmessage=async ({data})=>{
 try {
  if(data==='ours'||data==='baseline') {
   const {instance:{exports:w}}=await WebAssembly.instantiateStreaming(fetch(data==='ours'?'walk.wasm':'baseline.wasm'))
   const s=crypto.getRandomValues(new Uint8Array(w.memory.buffer,w.origin(),32))
   s[0]&=248;s[31]=(s[31]&63)|64
   w.init()
   batch=()=>{for(let i=0;i<4;i++) w.scan(-1,0xefbeadde);return 8192}
  } else if(data==='gessaman') {
   const m=await import('./meshcore_keygen.js')
   await m.default()
   const p=Uint8Array.of(222,173,190,239)
   batch=()=>{
     const b=m.generate_batch(p,8,8192)
     return new DataView(b.buffer,b.byteOffset).getUint32(4,true)
   }
  }
  let start=performance.now(),n=0
  do {n+=batch()} while(performance.now()-start<(data==='run'?3000:500))
  postMessage(n)
 } catch(e){postMessage(String(e))}
}
"""
class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_GET(self):
        if self.path.startswith(('/rate','/done')):
            print(self.path,flush=True)
            if self.path.startswith('/done'): self.server.done=self.path
            self.send_response(200)
            self.end_headers()
        else: super().do_GET()

with tempfile.TemporaryDirectory() as tmp:
    root=pathlib.Path(tmp)
    if '--smoke' in sys.argv:
        shutil.copytree('docs',root,dirs_exist_ok=True)
        with (root/'main.js').open('a') as script:
            script.write("""
field.value='dead'
count.value='2'
get('form').requestSubmit()
const timer=setInterval(()=>{
    if(!link.hidden) {
        clearInterval(timer)
        const good=link.href.startsWith('blob:') && /^Public key dead[0-9a-f]{60}$/.test(output.textContent)
        fetch(good?'/done':'/done?bad-result')
    } else if(!button.disabled && !workers.length) {
        clearInterval(timer)
        fetch('/done?failed')
    }
},100)
""")
    else:
        shutil.copy('docs/walk.wasm',root)
        if '--baseline' in sys.argv:
            shutil.copyfile(sys.argv[sys.argv.index('--baseline')+1],root/'baseline.wasm')
            page=page.replace("['ours','gessaman','gessaman','ours','ours','gessaman']",
                              "['baseline','ours','gessaman','ours','gessaman','baseline','gessaman','baseline','ours']")
        for name,digest in [('meshcore_keygen.js','ae5c19adddc8d2950f45dc285c5595ff1455088fc41b0eb67d995a002796de59'),
                            ('meshcore_keygen_bg.wasm','dfb0ee3751bc4690be57ac6a8bce4645caa8736871742ae127c308fa41d64a96')]:
            data=urlopen('https://gessaman.com/mc-keygen/wasm/pkg/'+name,timeout=15).read()
            if sha256(data).hexdigest()!=digest: raise ValueError('Upstream changed '+name)
            (root/name).write_bytes(data)
        (root/'index.html').write_text(page)
        (root/'bench.js').write_text(worker)
    os.chdir(root)
    with http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
        server.timeout=1
        for browser in ['chromium','firefox']:
            print(browser,flush=True)
            server.done=False
            with tempfile.TemporaryDirectory() as profile:
                flags=['--no-remote','--profile',profile] if browser=='firefox' else ['--disable-background-networking','--user-data-dir='+profile]
                p=subprocess.Popen([browser,'--headless',*flags,'http://127.0.0.1:%d/'%server.server_port],start_new_session=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                try:
                    end=time.monotonic()+65
                    while not server.done and time.monotonic()<end and p.poll() is None: server.handle_request()
                    if server.done!='/done': raise RuntimeError(f'Browser failed {server.done}')
                finally:
                    if p.poll() is None: os.killpg(p.pid,signal.SIGTERM)
                    p.wait(timeout=10)
