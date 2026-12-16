"""Test the single file on disk and as the only asset under a URL prefix."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import ctypes
import ctypes.util
import shutil
from playwright.sync_api import sync_playwright

sodium = ctypes.CDLL(ctypes.util.find_library('sodium'))
assert sodium.sodium_init() >= 0
with TemporaryDirectory() as tmp, sync_playwright() as api:
    directory = Path(tmp) / 'tools/meshcore'
    directory.mkdir(parents=True)
    path = directory / 'index.html'
    shutil.copyfile('docs/meshcore-vanity.html', path)
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(SimpleHTTPRequestHandler, directory=tmp))
    Thread(target=server.serve_forever, daemon=True).start()
    browser = api.chromium.launch(executable_path=shutil.which('chromium'), chromium_sandbox=True)
    for url in [path.as_uri(), f'http://127.0.0.1:{server.server_port}/tools/meshcore/']:
        context = browser.new_context(offline=url.startswith('file:'))
        requests = []
        context.on('request', lambda req: requests.append(req.url))
        page = context.new_page()
        page.on('pageerror', lambda error: print(error))
        page.goto(url)
        page.fill('#threads', '2')
        page.fill('#prefix', 'dead')
        page.click('button')
        link = page.locator('a[download="meshcore.key"]')
        link.wait_for(state='visible', timeout=10000)
        public = page.locator('output').inner_text().removeprefix('Public key ')
        assert public.startswith('dead')
        with page.expect_download() as download:
            link.click()
        key = download.value.path().read_bytes()
        download.value.delete()
        derived = ctypes.create_string_buffer(32)
        assert len(key) == 64 and sodium.crypto_scalarmult_ed25519_base_noclamp(derived, key[:32]) == 0
        assert derived.raw.hex() == public
        page.click('summary')
        assert page.locator('details code').inner_text() == key.hex()
        assert all(u == url or u.startswith('blob:') for u in requests), requests
        context.close()
        print(url.split(':')[0], 'passed search and export without external requests')
    browser.close()
    server.shutdown()
    server.server_close()
