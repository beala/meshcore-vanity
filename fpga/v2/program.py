"""Generate microcode for 32 consecutive points and one batch inversion."""
from pathlib import Path

def program():
    codes = []
    def emit(op, dst=0, a=0, b=0):
        codes.append((op << 24) | (dst << 16) | (a << 8) | b)
    def mul(dst, a, b):
        emit(5 if b==0 else 0, dst, a, b)
    # 0=1, 1..3 are y-x, y+x, 2dxy for 8B. 4,5 are initial X,Y.
    X,Y,Z,T = 4,5,6,7
    mul(Z,0,0)
    mul(T,X,Y)
    loop = len(codes)
    for i in range(32):
        base = 32 + 4*i
        # Save affine numerators, denominator and exclusive prefix product.
        mul(base,X,0)
        mul(base+1,Y,0)
        mul(base+2,Z,0)
        mul(base+3,base-1 if i else 0,base-2 if i else 0)
        # Complete mixed Edwards addition, extended coordinates.
        emit(2,8,Y,X)
        emit(1,9,Y,X)
        mul(8,8,1)
        mul(9,9,2)
        mul(10,T,3)
        emit(1,11,Z,Z)
        emit(2,12,9,8)
        emit(2,13,11,10)
        emit(1,14,11,10)
        emit(1,15,9,8)
        mul(X,12,13)
        mul(Y,14,15)
        mul(Z,13,14)
        mul(T,12,15)
    mul(16,159,158)
    # Build z^(2^k-1) for k=5,10,20,40,50,100,200,250.
    def square(dst, src, n):
        for _ in range(n):
            mul(dst,src,src)
            src = dst
    square(17,16,1)
    square(18,17,2)
    mul(18,18,16)
    mul(17,17,18)  # z^11
    square(19,17,1)
    mul(19,19,18)
    for n, factor, dst in [(5,19,20),(10,20,21),(20,21,22),(10,20,23),
                           (50,23,24),(100,24,25),(50,23,26)]:
        square(27,dst-1,n)
        mul(dst,27,factor)
    square(27,26,5)
    mul(28,27,17)  # z^(2^255-21)
    for i in reversed(range(32)):
        base = 32 + 4*i
        mul(29,28,base+3)
        mul(28,28,base+2)
        mul(30,29,base)
        mul(31,29,base+1)
        emit(3,i,30,31)
    emit(4)
    return loop,codes

if __name__ == '__main__':
    loop,codes = program()
    assert loop == 2 and len(codes) <= 2048
    Path('program.hex').write_text(''.join(f'{v:07x}\n' for v in codes+[0]*(2048-len(codes))))
