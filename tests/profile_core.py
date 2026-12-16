"""Trace public jobs and derive instruction and arithmetic bounds for the 80 MHz core."""
import csv
from collections import Counter
from itertools import groupby
import subprocess
from points import commands, encode, STEP
from program import program

loop, rom = program()
batch = rom[loop:]
clock = 80_000_000

def decode(ins):
    return ins >> 24, (ins >> 16)&255, (ins >> 8)&255, ins&255

def classify(state, phase, done, op):
    if state < 3:
        return ('ROM', 'RAM', 'operand register')[state]
    if state == 3:
        return ('launch','launch','launch','compare','branch','copy')[op]
    assert state == 4 and op < 3
    if done:
        return 'writeback'
    if 1 <= phase <= 15:
        return 'issue'
    if phase <= 17:
        return 'product drain'
    if phase <= 21:
        return 'carry fold'
    return 'canonicalize'

def trace():
    job = ''.join(f'{a} {b}\n' for a,b in commands(encode(STEP),'deadbeef',4,1234))
    raw = subprocess.check_output(['obj_profile/Vcore'], input=job, text=True)
    rows = [tuple(map(int,line.split())) for line in raw.splitlines()]
    assert len(rows)==88149
    counts = Counter()
    instructions = []
    with open('cycles.csv','w',newline='') as f:
        out = csv.writer(f)
        out.writerow(['cycle','pc','opcode','state','phase','done','activity','useful_products'])
        cycle = 0
        for pc,group in groupby(rows, key=lambda r:r[0]):
            instructions.append(pc)
            ticks = list(group)
            op = rom[pc] >> 24
            assert [t[1] for t in ticks[:4]] == [0,1,2,3]
            assert all(t[4]==rom[pc] for t in ticks[3:])
            expected = list(range(1 if op==0 else 18,25))+[0] if op<3 else []
            assert [t[2] for t in ticks[4:]]==expected
            for _,state,phase,done,_ in ticks:
                kind = classify(state,phase,done,op)
                out.writerow([cycle,pc,op,state,phase,done,kind,15 if kind=='issue' else 0])
                if pc>=loop:
                    counts[kind]+=1
                cycle+=1
    assert instructions==list(range(loop))+list(range(loop,len(rom)))*4
    assert all(n%4==0 for n in counts.values())
    return {k:v//4 for k,v in counts.items()}

def schedule(walks):
    # Hypothetical independent add/copy pipe, perfect operand forwarding,
    # 1 issue port, no write conflicts. Strict in-order per walk, round robin.
    ready = [[0]*256 for _ in range(walks)]
    pcs = [0]*walks
    t = next_mul = turn = 0
    stalls = Counter()
    while min(pcs)<len(batch):
        blocked = set()
        for j in range(walks):
            w = (turn+j)%walks
            if pcs[w]==len(batch):
                continue
            op,d,a,b = decode(batch[pcs[w]])
            if op==0 and t<next_mul:
                blocked.add('multiplier')
                continue
            if op!=4 and max(ready[w][a],ready[w][b])>t:
                blocked.add('dependency')
                continue
            if op==0:
                next_mul = t+15
            if op in (0,1,2,5):
                ready[w][d] = t+[25,8,8,1,1,1][op]
            pcs[w]+=1
            turn=(w+1)%walks
            break
        else:
            stalls['+'.join(sorted(blocked))]+=1
        t+=1
    assert t==len(batch)*walks+sum(stalls.values())
    print('modeled walks',walks,'cycles/batch',t/walks,'candidates/s',round(clock*32*walks/t),dict(stalls))

counts = trace()
total = sum(counts.values())
assert total==22029
for k,v in counts.items():
    print(f'{k:18s} {v:5d} {100*v/total:6.2f}%')
ops = Counter(x>>24 for x in batch)
squares = sum(op==0 and a==b for op,d,a,b in map(decode,batch))
print('opcode counts',dict(ops),'squares',squares)
assert counts['issue']==15*ops[0]
print('allocated DSP utilization',counts['issue']/total,'device',15*counts['issue']/(28*total))
for n in (1,2,3,4):
    schedule(n)
for name,m,s in [('schoolbook',225,225),('special squares',225,120),
                 ('Karatsuba',177,177),('Karatsuba + squares',177,100)]:
    cost = (ops[0]-squares)*m + squares*s
    print(name,cost,'products/batch',*(round(clock*32*dsp/cost) for dsp in (15,28)))
