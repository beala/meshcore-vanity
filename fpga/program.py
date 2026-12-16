"""Compile a static issue schedule for two 192-point symmetric Edwards walks."""
from pathlib import Path
from points import add, STEP, D, P, affine

N = 192
# Each instruction reads two operands one cycle apart. The launch-to-write
# latencies include both arithmetic and registration of RAM output.
MUL, ADD, SUB, TEST, END = range(5)
LAT = [27, 9, 9]
STRIDE = 384
def times(n,pt=STEP):
    q=(0,1)
    while n:
        if n&1: q=add(pt,q)
        pt=add(pt,pt)
        n>>=1
    return q

HALF=times(4,affine(4*pow(5,-1,P)%P))

def constants():
    x,y=times(STRIDE)
    table=[1,(y-x)%P,(y+x)%P,2*D*x*y%P,0,0,1,0]
    q=HALF
    for _ in range(N//2):
        u,v=q
        table.extend((u,v,D*u*v%P))
        q=add(q,STEP)
    return table

def build():
    table=constants()
    ops=[]
    def emit(op,a,b):
        ops.append((op,a,b))
        return len(table)+len(ops)-1
    def mul(a,b): return emit(MUL,a,b)
    def plus(a,b): return emit(ADD,a,b)
    def minus(a,b): return emit(SUB,a,b)
    x,y,z,t=4,5,6,7
    # Four independent chains avoid the serial prefix-product recurrence.
    products=[0]*4
    rows=[]
    for i in range(N//2):
        u=8+i*3
        xx,yy,tt=mul(x,u),mul(y,u+1),mul(t,u+2)
        for j,num,den in [(N//2-1-i,minus(yy,xx),plus(z,tt)),
                          (N//2+i,plus(yy,xx),minus(z,tt))]:
            k=len(rows)%4
            rows.append((j,num,den,products[k]))
            products[k]=mul(products[k],den) if products[k] else den
    ab,cd=mul(*products[:2]),mul(*products[2:])
    base=mul(ab,cd)
    def square(a,n):
        for _ in range(n): a=mul(a,a)
        return a
    b2=square(base,1)
    b9=mul(square(b2,2),base)
    b11=mul(b2,b9)
    b5=mul(square(b11,1),b9)
    b10=mul(square(b5,5),b5)
    b20=mul(square(b10,10),b10)
    b40=mul(square(b20,20),b20)
    b50=mul(square(b40,10),b10)
    b100=mul(square(b50,50),b50)
    b200=mul(square(b100,100),b100)
    b250=mul(square(b200,50),b50)
    inv=mul(square(b250,5),b11)
    iab,icd=mul(inv,cd),mul(inv,ab)
    back=[mul(iab,products[1]),mul(iab,products[0]),mul(icd,products[3]),mul(icd,products[2])]
    for i in reversed(range(N)):
        j,num,den,prev=rows[i]
        k=i%4
        zi=mul(back[k],prev) if prev else back[k]
        if prev: back[k]=mul(back[k],den)
        emit(TEST,mul(num,zi),j)
    # Advance center in extended coordinates. The final four writes replace
    # the initial center in RAM after its last use.
    a=mul(minus(y,x),1)
    b=mul(plus(y,x),2)
    c=mul(t,3)
    d=plus(z,z)
    e,f,g,h=minus(b,a),minus(d,c),plus(d,c),plus(b,a)
    outputs=[mul(e,f),mul(g,h),mul(f,g),mul(e,h)]
    return table,ops,outputs

def schedule():
    table,ops,outputs=build()
    free=list(reversed(range(len(table),1024)))
    reg={i:i for i in range(len(table))}
    ready={i:0 for i in reg}
    uses={}
    for op,a,b in ops:
        for r in ({a} if op==TEST else {a,b}):
            uses[r]=uses.get(r,0)+1
    code=[]
    norm=set()
    nextmul=0
    issue=0
    pending=list(enumerate(ops))
    # Reorder independent work to hide RAM reads, normalization and carries.
    # Keep center updates last so the in-place writes cannot clobber inputs.
    while pending:
        candidates=[]
        for k,(n,(op,a,b)) in enumerate(pending[:48]):
            if n>=len(ops)-18 and pending[0][0]<len(ops)-18:
                break
            if a not in ready or (op!=TEST and b not in ready): continue
            when=max(issue,ready[a],0 if op==TEST else ready[b])
            if op==MUL: when=max(when,nextmul)
            if op!=TEST:
                while when+LAT[op] in norm: when+=1
            candidates.append((when,k))
        earliest=min(candidates)[0]
        issue,k=min(candidates,key=lambda c:(c[0]>earliest+2,pending[c[1]][1][0]!=MUL,c[1]))
        n,(op,a,b)=pending.pop(k)
        idx=n+len(table)
        if op!=TEST:
            norm.add(issue+LAT[op])
            if op==MUL: nextmul=issue+15
            reg[idx]=4+outputs.index(idx) if idx in outputs else free.pop()
            ready[idx]=issue+LAT[op]+6
        code.append((issue,op,b if op==TEST else reg[idx],reg[a],0 if op==TEST else reg[b]))
        for r in ({a} if op==TEST else {a,b}):
            uses[r]-=1
            if not uses[r] and r>=len(table): free.append(reg[r])
        issue+=3
    code.append((max(ready.values())+10,END,0,0,0))
    assert len(code)<=2048
    return table,code

if __name__=='__main__':
    table,code=schedule()
    words=[]
    for i,(start,op,d,a,b) in enumerate(code):
        wait=0 if op==END else code[i+1][0]-start-1
        assert 0<=wait<64
        words.append((wait<<33)|(op<<30)|(d<<20)|(a<<10)|b)
    Path('program.hex').write_text(''.join(f'{n:010x}\n' for n in words+[0]*(2048-len(words))))
    Path('table.hex').write_text(''.join(f'{n:064x}\n' for n in table+[0]*(1024-len(table))))
    print(len(code),'instructions, last issue',code[-1][0])
