import subprocess, signal, time

p = subprocess.Popen(['./meshvanity','--fpga','--prefix','deadbeef','--benchmark','8388608'],
                     stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
log = []
for line in p.stdout:
    print(line,end='',flush=True)
    log.append(line)
    if 'raw ' in line and 'recent' in line:
        time.sleep(0.2)
        p.send_signal(signal.SIGINT)
        break
rest = p.communicate(timeout=160)[0]
print(rest)
assert p.returncode==130 and 'Factory restored and checked' in rest
