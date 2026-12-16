"""Run a temporary public-only AVX-512 worker over SSH."""
import re
import secrets
import select
import shlex
import subprocess
from pathlib import Path

class Remote:
    def __init__(self,login):
        payload=(Path(__file__).resolve().parent/'build/public-walk.tar.gz').read_bytes()
        cmd=f'''set -eu
d=$(mktemp -d /tmp/mesh-public.XXXXXXXX)
trap 'rm -rf -- "$d"' EXIT
cd "$d"
head -c {len(payload)} > public.tar.gz
tar xzf public.tar.gz
LD_LIBRARY_PATH=. OMP_PROC_BIND=spread OMP_PLACES=cores timeout -k 5 900 ./public-walk'''
        self.proc=subprocess.Popen(['ssh','-T','-o','BatchMode=yes','-o','ConnectTimeout=8',
            '-o','ServerAliveInterval=5','-o','ServerAliveCountMax=3','--',login,
            'bash -c '+shlex.quote(cmd)],stdin=subprocess.PIPE,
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
