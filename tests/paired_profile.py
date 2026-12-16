from pathlib import Path
import subprocess
from points import STEP, paired_commands, encode
from program import schedule, MUL

_,program = schedule()
job=''.join(f'{a} {b}\n' for a,b in paired_commands(encode(STEP),'deadbeef',36,123))
trace=subprocess.check_output(['obj_paired/Vcore'],input=job,text=True)
Path('paired-cycles.csv').write_text('pc,issue,opcode,useful_dsps\n'+trace)
cycles=[tuple(map(int,row.split(','))) for row in trace.splitlines()]
assert len(cycles)==24765*3
assert [(i,pc,op) for i,(pc,issue,op,_) in enumerate(cycles) if issue] == [
    (24765*n+t+2,pc,op) for n in range(3) for pc,(t,op,*_) in enumerate(program)]
products=sum(row[3] for row in cycles)
multiplies=sum(op==MUL for _,op,*_ in program)
assert products==3*multiplies*15*28
print(f'{multiplies} multiplies per lane per 384, {products/(28*len(cycles)):.2%} DSP utilization')
