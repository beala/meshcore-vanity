"""Bounded physical search with an ephemeral test output in local RAM."""
from pathlib import Path
import subprocess, tempfile, stat

with tempfile.TemporaryDirectory(dir='/dev/shm') as d:
    path = Path(d)/'test.key'
    cmd = ['./meshvanity','--prefix','DeA','--fpga','--limit','131072','--output',str(path)]
    subprocess.run(cmd,check=True)
    assert path.stat().st_size==64 and stat.S_IMODE(path.stat().st_mode)==0o600
    assert subprocess.run(cmd).returncode==2
    path.unlink()
    path.symlink_to(Path(d)/'absent')
    assert subprocess.run(cmd).returncode==2 and not path.exists()
