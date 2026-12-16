"""Repeat one Gessaman Python CLI trial in temporary storage on an SSH host or alias.

Usage: python3 tests/gessaman_remote.py ALIAS|USER@HOST
Needs root on the target to run the trial as nobody. Expects build/gessaman
(a clone of agessaman/meshcore-keygen) and its dependencies in build/gess-deps.
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from remote import Target

revision = 'cb1b4ea06544d69f04552074184dc97c55e44c65'
source = subprocess.check_output(['git','-C','build/gessaman','show',revision+':meshcore_keygen.py'])
payload = subprocess.check_output(['tar','cf','-','-C','build','gess-deps'])
command = f"""set -eu
d=$(mktemp -d /tmp/vanity-compare.XXXXXXXX)
trap 'rm -rf -- "$d"' EXIT
cd "$d"
head -c {len(source)} >meshcore_keygen.py
tar xf -
chmod 755 .
mkdir scratch
chown nobody scratch
runuser -u nobody -- env HOME=$PWD/scratch PYTHONPATH=$PWD/gess-deps PYTHONDONTWRITEBYTECODE=1 timeout 90 python3 - <<'PY'
import subprocess,time,os
os.chdir('scratch')
t=time.monotonic()
p=subprocess.run(['python3','../meshcore_keygen.py','--batch-size','10K','--workers','32',
                  '--keys','24','--prefix','deadbeef'],capture_output=True,text=True,timeout=65)
sec=time.monotonic()-t
if p.returncode or 'Successfully completed target of 24,000,000 keys without finding a match.' not in p.stdout:
    raise RuntimeError('Trial did not complete the requested count')
print(round(sec,4), 's', int(24000000/sec), 'candidates/s')
PY"""
subprocess.run(Target(sys.argv[1]).command(command),input=source+payload,check=True)
