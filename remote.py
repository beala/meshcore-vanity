"""SSH targets, host aliases and the temporary public-only AVX-512 worker.

Aliases live outside the checkout, in $MESHVANITY_CONFIG or
${XDG_CONFIG_HOME:-~/.config}/meshvanity/config, for example:

    [remote fast]
    login = root@proxmox
    # Optional command prefix on the login host, e.g. to enter a container.
    wrap = pct exec 100 --
    threads = 32

    [board]
    login = dietpi@192.0.2.24

A --remote value without a matching section is used as a plain SSH login.
MESH_HOST, when set, overrides the board login.
"""
import configparser
import os
import re
import secrets
import select
import shlex
import subprocess
import sys
from pathlib import Path

SSH = ['ssh','-T','-o','BatchMode=yes','-o','ConnectTimeout=8',
       '-o','ServerAliveInterval=5','-o','ServerAliveCountMax=3']


def config_path():
    if os.environ.get('MESHVANITY_CONFIG'):
        return Path(os.environ['MESHVANITY_CONFIG'])
    base = os.environ.get('XDG_CONFIG_HOME') or Path.home()/'.config'
    return Path(base)/'meshvanity'/'config'


def load():
    config = configparser.ConfigParser(interpolation=None)
    path = config_path()
    if path.is_file():
        config.read(path, encoding='utf-8')
    return config


def check_login(login):
    if not login or login.startswith('-') or any(c.isspace() for c in login):
        raise ValueError(f'invalid SSH login {login!r}')
    return login


class Target:
    """An SSH login plus an optional command prefix run on that host."""
    def __init__(self, name):
        config = load()
        section = f'remote {name}'
        self.alias = config.has_section(section)
        if self.alias:
            self.login = check_login(config.get(section, 'login', fallback=''))
            self.wrap = shlex.split(config.get(section, 'wrap', fallback=''))
            self.threads = config.getint(section, 'threads', fallback=None)
        else:
            self.login, self.wrap, self.threads = check_login(name), [], None

    def command(self, script, ssh=SSH):
        """Argument list that runs a bash script on the target."""
        return [*ssh, '--', self.login, shlex.join([*self.wrap, 'bash', '-c', script])]


def board_login():
    login = os.environ.get('MESH_HOST') or load().get('board', 'login', fallback='')
    return check_login(login) if login else None


class Remote:
    def __init__(self, target):
        payload=(Path(__file__).resolve().parent/'build/public-walk.tar.gz').read_bytes()
        cmd=f'''set -eu
d=$(mktemp -d /tmp/mesh-public.XXXXXXXX)
trap 'rm -rf -- "$d"' EXIT
cd "$d"
head -c {len(payload)} > public.tar.gz
tar xzf public.tar.gz
LD_LIBRARY_PATH=. OMP_PROC_BIND=spread OMP_PLACES=cores timeout -k 5 900 ./public-walk'''
        if isinstance(target, str):
            target = Target(target)
        self.proc=subprocess.Popen(target.command(cmd),stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,start_new_session=True)
        try:
            self.proc.stdin.write(payload)
            self.proc.stdin.flush()
            if self.read()!='READY':
                raise RuntimeError('Remote public worker failed to start')
        except BaseException:
            self.close()
            raise

    def read(self):
        if not select.select([self.proc.stdout],[],[],30)[0]:
            raise TimeoutError('Remote worker timed out')
        return self.proc.stdout.readline(256).decode('ascii').strip()

    def job(self,public,prefix,count,threads):
        if not re.fullmatch('[0-9a-f]{64}',public):
            raise ValueError('invalid public point')
        tag=secrets.token_hex(16)
        self.proc.stdin.write(f'{tag} {public} {prefix} {count} {threads}\n'.encode())
        self.proc.stdin.flush()
        fields=self.read().split()
        if len(fields)!=5 or fields[0]!=tag or not all(x.isdecimal() for x in fields[1:]):
            raise ValueError('Remote result incomplete or stale')
        return ' '.join(fields[1:])

    def close(self):
        try:
            self.proc.stdin.close()
        except BrokenPipeError:
            pass
        try:
            if self.proc.wait(timeout=10)!=0:
                raise RuntimeError('Remote worker failed')
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
            raise


if __name__ == '__main__':
    # Shell scripts use: python3 remote.py run TARGET SCRIPT
    # stdin and stdout pass through to the script on the target.
    if len(sys.argv) != 4 or sys.argv[1] != 'run':
        sys.exit('usage: remote.py run TARGET SCRIPT')
    os.execvp('ssh', Target(sys.argv[2]).command(sys.argv[3]))
