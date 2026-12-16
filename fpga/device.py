"""Only public points and search parameters cross this SSH connection."""
import os, subprocess, time, secrets, re, sys, select, signal
from pathlib import Path
from points import paired_commands

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from remote import board_login

ROOT = Path(__file__).resolve().parents[1]

class Board:
    def __init__(self):
        ssh = ['ssh','-o','ConnectTimeout=8','-o','ServerAliveInterval=5','-o','ServerAliveCountMax=3']
        socket = os.environ.get('MESH_SOCKET')
        if socket:
            ssh += ['-S',socket]
        login = board_login()
        if not login:
            raise RuntimeError('set MESH_HOST or a [board] login in the meshvanity config')
        ssh.extend(['--',login])
        path = '/tmp/meshvanity.'+secrets.token_hex(12)
        files = subprocess.check_output(['tar','cf','-','-C',str(ROOT/'fpga'),'on-pi.sh','probe.tcl',
                                         '-C',str(ROOT/'build'),'top.svf'])
        subprocess.run(ssh+[f'umask 077; mkdir {path} && cd {path} && tar xf -'],input=files,check=True,timeout=45)
        cmd = f"""cd {path} || exit 1
trap 'rm -rf {path}' EXIT
sudo -n bash ./on-pi.sh"""
        self.proc = subprocess.Popen(ssh+[cmd],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT,start_new_session=True,bufsize=0)
        self.buffer = b''
        self.restored = False
        try:
            self.receive('READY',90)
            self.started = time.monotonic()
        except BaseException:
            self.close()
            raise

    def receive(self,marker,timeout):
        end = time.monotonic()+timeout
        words = []
        while True:
            if b'\n' not in self.buffer:
                if not select.select([self.proc.stdout],[],[],max(0,end-time.monotonic()))[0]:
                    raise TimeoutError('Pi response timed out')
                chunk = os.read(self.proc.stdout.fileno(),8192)
                if not chunk:
                    if marker is None:
                        return
                    raise RuntimeError('Pi session ended early')
                self.buffer += chunk
                continue
            line,self.buffer = self.buffer.split(b'\n',1)
            line = line.decode(errors='replace').strip()
            if line == marker:
                return words
            if line.startswith('WORD '):
                _,addr,value = line.split()
                if int(addr)!=len(words) or not re.fullmatch('[0-7][a-f0-9]{15}',value):
                    raise ValueError('invalid result frame')
                words.append(int(value,16))
            elif line.startswith('RESTORED gui='):
                self.restored = True
                print('Factory restored and checked, '+line.split()[1],file=sys.stderr)
            elif any(x in line.lower() for x in ('error','fail','busy','fan at','already in use')):
                print(line,file=sys.stderr)

    def job(self,public,prefix,batches):
        if not 1<=batches<=24576:
            raise ValueError('invalid batch count')
        tag = secrets.randbits(32)
        lines = ''.join(f'W {a} {v:08x}\n' for a,v in paired_commands(public,prefix,batches,tag))
        self.proc.stdin.write((lines+'RUN\n').encode())
        out = self.receive('DONE',25)
        if len(out)!=32 or out[0]!=tag or not 1<=out[1]<=batches or any(v>=2**32 for v in out[4:]):
            raise ValueError('stale or incomplete result')
        n=out[1]
        valid=(n-1)%12+1
        hits=sum(x<<(32*i) for i,x in enumerate(out[4:16])) & ((1<<(32*valid))-1)
        if n!=batches and (not hits or valid!=12):
            raise ValueError('premature completion')
        if out[3]!=24765*((n+11)//12):
            raise ValueError('unexpected cycle count')
        checkpoints=tuple(sum(x<<(32*i) for i,x in enumerate(out[j:j+8])) for j in (16,24))
        return n,hits,out[3],checkpoints

    def close(self):
        old = signal.signal(signal.SIGINT,signal.SIG_IGN)
        try:
            self.proc.stdin.close()
            self.receive(None,150)
            if self.proc.wait(timeout=5)!=0 or not self.restored:
                raise RuntimeError('Pi command failed or restoration unconfirmed')
        finally:
            signal.signal(signal.SIGINT,old)

class Connection:
    """Reuse one interactive SSH authentication for all watchdog windows."""
    def __enter__(self):
        import tempfile
        self.temp = None
        if not os.environ.get('MESH_SOCKET'):
            self.temp = tempfile.TemporaryDirectory(prefix='meshvanity-')
            socket = self.temp.name+'/pi'
            self.host = board_login()
            subprocess.run(['ssh','-o','ConnectTimeout=8','-o','ControlPersist=60',
                            '-S',socket,'-M','-fN','--',self.host],check=True)
            os.environ['MESH_SOCKET'] = socket
        return self

    def __exit__(self,*exc):
        if self.temp:
            socket = os.environ.pop('MESH_SOCKET')
            subprocess.run(['ssh','-S',socket,'-O','exit','--',self.host],
                           stderr=subprocess.DEVNULL,timeout=10)
            self.temp.cleanup()
