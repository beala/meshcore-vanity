"""Check alias resolution and the wrap prefix offline with a fake ssh."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import remote

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    config = tmp/'config'
    config.write_text('''[remote box]
login = user@example.invalid
wrap = env MESH_WRAPPED=yes
threads = 12

[remote bad]
login = -oProxyCommand=x

[board]
login = pi@example.invalid
''')
    os.environ['MESHVANITY_CONFIG'] = str(config)
    os.environ.pop('MESH_HOST', None)

    t = remote.Target('box')
    assert (t.alias, t.login, t.wrap, t.threads) == (True, 'user@example.invalid', ['env', 'MESH_WRAPPED=yes'], 12)
    assert t.command('echo hi')[-3:] == ['--', 'user@example.invalid', "env MESH_WRAPPED=yes bash -c 'echo hi'"]
    raw = remote.Target('root@host')
    assert (raw.alias, raw.login, raw.wrap, raw.threads) == (False, 'root@host', [], None)
    for bad in ('bad', '-oProxyCommand=x', 'a b', ''):
        try:
            remote.Target(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(bad)
    assert remote.board_login() == 'pi@example.invalid'
    os.environ['MESH_HOST'] = 'other@example.invalid'
    assert remote.board_login() == 'other@example.invalid'
    del os.environ['MESH_HOST']
    config.write_text('')
    assert remote.board_login() is None
    os.environ['MESHVANITY_CONFIG'] = str(tmp/'missing')
    assert remote.Target('root@host').login == 'root@host'
    os.environ['MESHVANITY_CONFIG'] = str(config)
    config.write_text('[remote box]\nlogin = user@example.invalid\nwrap = env MESH_WRAPPED=yes\n')

    # A fake ssh that runs the remote command string locally, like sshd would.
    bin = tmp/'bin'
    bin.mkdir()
    (bin/'ssh').write_text('#!/bin/bash\nwhile [[ $1 != -- ]]; do shift; done\nshift 2\nexec bash -c "$1"\n')
    (bin/'ssh').chmod(0o755)
    os.environ['PATH'] = f'{bin}:{os.environ["PATH"]}'
    out = subprocess.run([sys.executable, str(ROOT/'remote.py'), 'run', 'box', 'echo "$MESH_WRAPPED"; tr a-z A-Z'],
                         input=b'stdin passes\n', capture_output=True, check=True).stdout
    assert out == b'yes\nSTDIN PASSES\n', out
    print('Alias resolution, validation, board login precedence and wrapped run passed')

    if (ROOT/'build/public-walk.tar.gz').is_file():
        # Full worker path through the alias, on public inputs only.
        worker = remote.Remote('box')
        base = '58' + '66' * 31  # Ed25519 base point
        fields = worker.job(base, 'dead', 1 << 20, 2).split()
        worker.close()
        assert len(fields) == 4 and all(x.isdecimal() for x in fields), fields
        print('Public worker ran through the alias wrapper:', ' '.join(fields))
