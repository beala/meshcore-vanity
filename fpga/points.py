"""Public point conversion and JTAG register protocol."""
P = 2**255 - 19
D = -121665 * pow(121666, -1, P) % P

def affine(encoded):
    y = encoded % 2**255
    xx = (y*y-1)*pow(D*y*y+1,-1,P) % P
    x = pow(xx,(P+3)//8,P)
    if x*x % P != xx:
        x = x*pow(2,(P-1)//4,P) % P
    if x*x % P != xx or y >= P:
        raise ValueError('invalid point')
    if x % 2 != encoded >> 255:
        x = P-x
    return x,y

def add(a,b):
    x,y = a
    u,v = b
    t = D*x*y*u*v
    return ((x*v+u*y)*pow(1+t,-1,P)%P, (y*v+x*u)*pow(1-t,-1,P)%P)

STEP = affine(4*pow(5,-1,P)%P)
for _ in range(3):
    STEP = add(STEP,STEP)

def encode(point):
    x,y = point
    return y | ((x&1)<<255)

def commands(public, prefix, batches, tag):
    x,y = STEP
    values = [1,(y-x)%P,(y+x)%P,2*D*x*y%P,*affine(public)]
    for i,value in enumerate(values):
        yield from upload(value)
        yield 1,i
    for addr,hexstr in [(2,prefix),(3,'f'*len(prefix))]:
        yield from upload(int.from_bytes(bytes.fromhex(hexstr.ljust(64,'0')),'little'))
        yield addr,0
    yield 4,tag
    yield 5,batches

def upload(n):
    for shift in reversed(range(0,256,32)):
        yield 0,(n>>shift)&0xffffffff

def paired_commands(public,prefix,batches,tag):
    from program import HALF, N, times
    start = affine(public)
    center = add(start,add(times(N//2-1),HALF))
    for lane in range(2):
        x,y=center
        for i,value in enumerate((x,y,1,x*y%P)):
            yield from upload(value)
            yield 1,1024*lane+4+i
        center=add(center,times(N))
    for addr,hexstr in [(2,prefix),(3,'f'*len(prefix))]:
        yield from upload(int.from_bytes(bytes.fromhex(hexstr.ljust(64,'0')),'little'))
        yield addr,0
    yield 4,tag
    yield 5,batches
