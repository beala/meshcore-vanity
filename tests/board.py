from device import Board
from points import add,STEP,encode

points = [STEP]
for i in range(1151):
    points.append(add(points[-1],STEP))
keys = [encode(p).to_bytes(32,'little').hex() for p in points]
board = Board()
try:
    for prefix,batches in [('deadbeef',36),(keys[73],12),(keys[12][:3],4),('0',1),('f',12),
                           (keys[383],24),(keys[521],24),(keys[769],25),(keys[950],25)]:
        n,hits,cycles,last = board.job(encode(STEP),prefix,batches)
        expected = [i for i,k in enumerate(keys[:batches*32]) if k.startswith(prefix) and k[:2] not in ('00','ff')]
        print(prefix[:8],n,hits.bit_count(),cycles,flush=True)
        assert n == (min(batches,(expected[0]//384+1)*12) if expected else batches)
        offset = ((n-1)//12)*384
        assert last == tuple(encode(points[offset+j])%(1<<255) for j in (0,192))
        assert hits == sum(1<<(i-offset) for i in expected if offset<=i<n*32)
finally:
    board.close()
