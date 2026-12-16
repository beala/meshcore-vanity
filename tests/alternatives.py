"""Check arithmetic identities behind the resource models on public points."""
from random import Random
from points import D,P,STEP,add,affine

def karatsuba(a,b):
    # 8 low and 7 high limbs. Signed differences each fit 18 bits.
    def split(x):
        digits = [(x>>(17*i))&131071 for i in range(15)]
        return digits[:8],digits[8:]
    def product(x,y):
        square = a==b
        total = count = 0
        for i,u in enumerate(x):
            for j,v in enumerate(y):
                if square and i>j:
                    continue
                total += (u*v*(2 if square and i!=j else 1)) << (17*(i+j))
                count += 1
        return total,count
    def diff(l,h):
        return [u-v for u,v in zip(l,h+[0])]
    al,ah=split(a)
    bl,bh=split(b)
    lo,c1=product(al,bl)
    hi,c2=product(ah,bh)
    delta,c3=product(diff(al,ah),diff(bl,bh))
    assert c1+c2+c3 == (100 if a==b else 177)
    return lo+((lo+hi-delta)<<136)+(hi<<272)

rng = Random(42)
for a in [0,1,P-1,2**136-1,P-2**136]+[rng.randrange(P) for _ in range(256)]:
    for b in [a,rng.randrange(P)]:
        assert karatsuba(a,b)==a*b

# Center C at a half step relative to the first and last candidates.
# Q_i = (2i+1)*4B. Then C-Q_i and C+Q_i enumerate the walk symmetrically.
half=affine(4*pow(5,-1,P)%P)
for _ in range(2):
    half=add(half,half)
walk=[STEP]
for _ in range(1023):
    walk.append(add(walk[-1],STEP))
for offset in range(0,1024,32):
    x,y=add(walk[offset+15],half)
    q=half
    for i in range(16):
        u,v=q
        xx,yy,t=x*u%P,y*v%P,(D*u*v%P)*(x*y%P)%P
        assert (yy-xx)*pow(1+t,-1,P)%P==walk[offset+15-i][1]
        assert (yy+xx)*pow(1-t,-1,P)%P==walk[offset+16+i][1]
        q=add(q,STEP)
print('522 split products and 1024 symmetric y coordinates passed')
