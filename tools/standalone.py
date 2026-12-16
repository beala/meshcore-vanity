"""Bundle the checked-in browser assets using only Python's standard library."""
from base64 import b64encode
from hashlib import sha256
from pathlib import Path
import json
import re

docs = Path(__file__).resolve().parents[1] / 'docs'


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f'Expected one occurrence of {old!r}')
    return source.replace(old, new)


def encode(data):
    return b64encode(data).decode('ascii')


def read(name):
    return (docs / name).read_text(encoding='utf-8')


worker = replace_once(read('worker.js'), "import {search} from './search.mjs'", read('search.mjs'))
# The blob worker has no imports. Use a classic worker so it also runs
# under file:// where module loading can be subject to origin restrictions.
worker = replace_once(worker, 'export const hex', 'const hex')
worker = replace_once(worker, 'export function search', 'function search')
wasm = encode((docs / 'walk.wasm').read_bytes())
scalar = encode((docs / 'walk-scalar.wasm').read_bytes())
script = f"""const workerURL=URL.createObjectURL(new Blob([{json.dumps(worker)}],{{type:'text/javascript'}}))
const bytes=b=>Uint8Array.from(atob(b),c=>c.charCodeAt(0)), wasm='{wasm}', scalar='{scalar}'
""" + read('main.js')
script = replace_once(script, "WebAssembly.compileStreaming(fetch(fast?'walk.wasm':'walk-scalar.wasm'))", "WebAssembly.compile(bytes(fast?wasm:scalar))")
script = replace_once(script, "new Worker('worker.js',{type:'module'})", "new Worker(workerURL)")
if '</script' in script.lower():
    raise ValueError('Unsafe inline script delimiter')

page = read('index.html')
page = replace_once(page, '<a href="meshcore-vanity.html" download>Download standalone HTML</a> · ', '')
digest = encode(sha256(script.encode()).digest())
policy = (f"default-src 'none'; script-src 'sha256-{digest}' 'wasm-unsafe-eval'; "
          "worker-src blob:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'")
page, changes = re.subn(r'(?<=http-equiv="Content-Security-Policy" content=")[^"]+', policy, page)
if changes != 1:
    raise ValueError('Expected one content security policy')
page = replace_once(page, '<script type="module" src="main.js"></script>',
                    f'<script type="module">{script}</script>')
licenses = '\n\n'.join(read(name) for name in ('license.txt','meshcore-license.txt','ed25519-license.txt'))
if '--' in licenses:
    raise ValueError('Unsafe license comment delimiter')
page = replace_once(page, '</html>', f'<!--\n{licenses}\n-->\n</html>')
(docs / 'meshcore-vanity.html').write_bytes(page.encode('utf-8'))
