#include "avx.hpp"
#include <immintrin.h>
#include <omp.h>
#include <cstring>
#include <vector>
extern "C" {
#include <ge.h>
}

namespace {
using namespace vanity;
using V = __m512i;
constexpr uint64_t B = 1ull<<52, MASK = B-1, TOP = (1ull<<47)-1, LOW = (1ull<<48)-1;
inline V vec(uint64_t n) { return _mm512_set1_epi64(n); }
struct Field { V v[5]; };
inline V times19(V a) { return _mm512_mullo_epi64(a,vec(19)); }


// Four 52-bit digits and a 47-bit top digit. Fold the top before
// propagating carries so only the short digit can have excess bits.
inline Field carry(Field a) {
    a.v[0]+=times19(_mm512_srli_epi64(a.v[4],47));
    a.v[4]&=vec(TOP);
    for(int i=0;i<4;i++) {
        a.v[i+1]+=_mm512_srli_epi64(a.v[i],52);
        a.v[i]&=vec(MASK);
    }
    return a;
}
inline Field sum(Field a,Field b) {
    for(int i=0;i<5;i++) a.v[i]+=b.v[i];
    return carry(a);
}
inline Field sub(Field a,Field b) {
    for(int i=0;i<5;i++) a.v[i]+=vec(2*(i==4?TOP:i?MASK:B-19))-b.v[i];
    return carry(a);
}

// Radix matches IFMA. Fold each upper digit with 2^260 = 608 mod p.
// Digit 5 can contain nine partials. Transfer its excess before scaling
// to keep every intermediate below 2^64. Digit 6 has only three low
// products, two full high products and two short high products.
inline Field fold(V (&z)[10]) {
    z[6]+=_mm512_srli_epi64(z[5],52);
    z[5]&=vec(MASK);
    Field c;
    for(int i=0;i<5;i++) c.v[i]=z[i]+(times19(z[i+5])<<5);
    return carry(c);
}

inline Field mul(const Field& a,const Field& b) {
    V z[10]{};
    #pragma GCC unroll 5
    for(int i=0;i<5;i++) {
        #pragma GCC unroll 5
        for(int j=0;j<5;j++) {
            z[i+j]=_mm512_madd52lo_epu64(z[i+j],a.v[i],b.v[j]);
            z[i+j+1]=_mm512_madd52hi_epu64(z[i+j+1],a.v[i],b.v[j]);
        }
    }
    return fold(z);
}

// Double each off-diagonal contribution and issue the five diagonal products.
Field square(Field x,int n) {
    while(n--) {
        V z[10]{};
        #pragma GCC unroll 5
        for(int i=0;i<5;i++) {
            #pragma GCC unroll 5
            for(int j=i+1;j<5;j++) {
                z[i+j]=_mm512_madd52lo_epu64(z[i+j],x.v[i],x.v[j]);
                z[i+j+1]=_mm512_madd52hi_epu64(z[i+j+1],x.v[i],x.v[j]);
            }
        }
        #pragma GCC unroll 5
        for(int i=0;i<5;i++) {
            z[2*i]=_mm512_madd52lo_epu64(z[2*i]<<1,x.v[i],x.v[i]);
            z[2*i+1]=_mm512_madd52hi_epu64(z[2*i+1]<<1,x.v[i],x.v[i]);
        }
        x=fold(z);
    }
    return x;
}
Field invert(const Field& x) {
    const Field x2=square(x,1),x9=mul(square(x2,2),x),x11=mul(x2,x9);
    const Field t5=mul(square(x11,1),x9);
    const Field t10=mul(square(t5,5),t5);
    const Field t20=mul(square(t10,10),t10);
    const Field t40=mul(square(t20,20),t20);
    const Field t50=mul(square(t40,10),t10);
    const Field t100=mul(square(t50,50),t50);
    const Field t200=mul(square(t100,100),t100);
    const Field t250=mul(square(t200,50),t50);
    return mul(square(t250,5),x11);
}

inline V low(const Field& y) {
    V upper=y.v[1]&y.v[2]&y.v[3];
    auto reduce=_mm512_cmpgt_epu64_mask(y.v[4],vec(TOP)) |
                (_mm512_cmpeq_epi64_mask(y.v[4],vec(TOP)) &
                 _mm512_cmpeq_epi64_mask(upper,vec(MASK)) &
                 _mm512_cmpge_epu64_mask(y.v[0],vec(B-19)));
    return _mm512_mask_add_epi64(y.v[0],reduce,y.v[0],vec(19))&vec(LOW);
}
using Digits = std::array<uint64_t,5>;
Digits digits(const fe x) {
    uint8_t bytes[40]{};
    fe_tobytes(bytes,x);
    Digits d;
    for(int i=0;i<5;i++) {
        uint64_t word;
        std::memcpy(&word,bytes+(52*i)/8,8);
        d[i]=(word>>((52*i)%8))&MASK;
    }
    return d;
}
Field broadcast(const fe x) {
    auto d=digits(x);
    return {{vec(d[0]),vec(d[1]),vec(d[2]),vec(d[3]),vec(d[4])}};
}
ge_cached step(uint64_t scalar) {
    Bytes<32> s{};
    std::memcpy(s.data(),&scalar,8);
    ge_p3 p;
    ge_cached c;
    ge_scalarmult_base(&p,s.data());
    ge_p3_to_cached(&c,&p);
    return c;
}
ge_p3 advance(const ge_p3& p,const ge_cached& delta) {
    ge_p1p1 tmp;
    ge_p3 result;
    ge_add(&tmp,&p,&delta);
    ge_p1p1_to_p3(&result,&tmp);
    return result;
}

#ifndef WALK_SIZE
#define WALK_SIZE 8192
#endif
constexpr int SIZE=WALK_SIZE, PAIRS=SIZE/16;
struct Offset { Field u,v,duv; };
struct Table {
    Offset rows[PAIRS];
    ge_cached half=step(4ull*(SIZE-1)), stride=step(8ull*SIZE);
    Table() {
        // d = -121665 / 121666 mod p, in MeshCore's signed radix representation.
        const fe d={-10913610,13857413,-15372611,6949391,114729,-8787816,-6275908,-3247719,-18696448,-12055116};
        ge_p3 q;
        ge_p3_0(&q);
        q=advance(q,step(4));
        const auto delta=step(8);
        for(auto& row:rows) {
            alignas(64) uint64_t packed[3][5][8];
            for(int j=0;j<8;j++) {
                fe recip,u,v,duv;
                fe_invert(recip,q.Z);
                fe_mul(u,q.X,recip);
                fe_mul(v,q.Y,recip);
                fe_mul(duv,q.T,recip);
                fe_mul(duv,duv,d);
                Digits fields[]={digits(u),digits(v),digits(duv)};
                for(int f=0;f<3;f++) for(int k=0;k<5;k++) packed[f][k][j]=fields[f][k];
                q=advance(q,delta);
            }
            static_assert(sizeof row==sizeof packed);
            std::memcpy(&row,packed,sizeof row);
        }
    }
};
struct Filter {
    V mask,target;
    bool long_prefix;
    Prefix exact;
    explicit Filter(const std::string& hex):long_prefix(hex.size()>12),exact(hex) {
        std::string h=hex.substr(0,12);
        auto unpack=[](std::string s) {
            s.resize(12,'0');
            uint64_t bits=0;
            if(sodium_hex2bin(reinterpret_cast<unsigned char*>(&bits),8,s.data(),12,
                              nullptr,nullptr,nullptr)!=0) throw std::invalid_argument("bad prefix");
            return vec(bits);
        };
        mask=unpack(std::string(h.size(),'f'));
        target=unpack(h);
    }
    inline unsigned test(V y) const {
        V first=y&vec(255);
        return _mm512_cmpeq_epi64_mask(y&mask,target) &
               _mm512_cmpneq_epi64_mask(first,vec(0)) &
               _mm512_cmpneq_epi64_mask(first,vec(255));
    }
};
struct Row { Field num,den,product; };

WalkResult block(const Table& table,const ge_p3& center,const Filter& filter,
                 unsigned valid,const ge_p3& start,unsigned base) {
    const auto x=broadcast(center.X),y=broadcast(center.Y),z=broadcast(center.Z),t=broadcast(center.T);
    Row rows[2*PAIRS];
    Field product{};
    product.v[0]=vec(1);
    for(int i=0;i<PAIRS;i++) {
        const auto& q=table.rows[i];
        auto xx=mul(x,q.u),yy=mul(y,q.v),tt=mul(t,q.duv);
        rows[2*i]={sub(yy,xx),sum(z,tt),product};
        product=mul(product,rows[2*i].den);
        rows[2*i+1]={sum(yy,xx),sub(z,tt),product};
        product=mul(product,rows[2*i+1].den);
    }
    Field inverse=invert(product);
    WalkResult result{valid,0,0};
    for(int i=2*PAIRS-1;i>=0;i--) {
        auto& row=rows[i];
        const auto zi=mul(inverse,row.product);
        inverse=mul(inverse,row.den);
        const auto ys=low(mul(row.num,zi));
        if(i==2*PAIRS-2) result.checkpoint=ys[7];
        unsigned hits=filter.test(ys);
        if(!hits) continue;
        if(valid==SIZE && !filter.long_prefix) {
            result.matches+=__builtin_popcount(hits);
            unsigned offset=(i/2)*8;
            unsigned pos=(i&1)?SIZE/2+offset+__builtin_ctz(hits):
                               SIZE/2-1-offset-(31-__builtin_clz(hits));
            result.first=std::min(result.first,pos);
            continue;
        }
        for(;hits;hits&=hits-1) {
            unsigned j=(i/2)*8+__builtin_ctz(hits);
            unsigned pos=(i&1)?SIZE/2+j:SIZE/2-1-j;
            if(pos>=valid) continue;
            if(filter.long_prefix) {
                auto point=advance(start,step(8ull*(base+pos)));
                Bytes<32> pub;
                ge_p3_tobytes(pub.data(),&point);
                if(!filter.exact.matches(pub)) continue;
            }
            result.first=std::min(result.first,pos);
            result.matches++;
        }
    }
    return result;
}
} // namespace

WalkResult search_avx(const vanity::Bytes<32>& start,const std::string& hex,
                      unsigned count,int threads) {
    static const Table table;
    const Filter filter(hex);
    ge_p3 origin;
    if(ge_frombytes_negate_vartime(&origin,start.data())!=0)
        throw std::runtime_error("invalid public start");
    fe_neg(origin.X,origin.X);
    fe_neg(origin.T,origin.T);
    if (!count || count>(1u<<28) || count%32 || threads<=0)
        throw std::invalid_argument("invalid AVX work request");
    const int blocks=(count+SIZE-1)/SIZE;
    std::vector<ge_p3> centers(blocks);
    centers[0]=advance(origin,table.half);
    for(int i=1;i<blocks;i++) centers[i]=advance(centers[i-1],table.stride);
    unsigned first=count,matches=0;
    uint64_t checkpoint=0;
    #pragma omp parallel for schedule(static) num_threads(threads) reduction(min:first) reduction(+:matches)
    for(int i=0;i<blocks;i++) {
        const unsigned base=i*SIZE;
        auto r=block(table,centers[i],filter,std::min<unsigned>(SIZE,count-base),origin,base);
        if(r.matches) first=std::min(first,r.first+base);
        matches+=r.matches;
        if(i==blocks-1) checkpoint=r.checkpoint;
    }
    return {first,matches,checkpoint};
}
