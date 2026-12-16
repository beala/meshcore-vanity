// Single-thread public benchmark. Same scalar sequence and 32-point batches as hardware.
#include "reference.hpp"
#include <chrono>
#include <iostream>
#include <charconv>
#include <string_view>
extern "C" {
#include <ge.h>
}
using namespace vanity;

int main(int argc,char** argv) try {
    if (argc!=3 || sodium_init()<0) throw std::invalid_argument("usage: walk PREFIX COUNT");
    Prefix prefix(argv[1]);
    std::string_view arg(argv[2]);
    uint64_t count = 0;
    auto parsed=std::from_chars(arg.begin(),arg.end(),count);
    if (parsed.ec!=std::errc{} || parsed.ptr!=arg.end() || !count || count%32 || count>(1ull<<60))
        throw std::invalid_argument("count must be a positive multiple of 32 up to 2^60");
    Bytes<64> key;
    expand({},key);
    ge_p3 current,step;
    ge_scalarmult_base(&current,key.data());
    Bytes<32> eight{8};
    ge_scalarmult_base(&step,eight.data());
    ge_cached delta;
    ge_p3_to_cached(&delta,&step);
    uint64_t matches=0;
    Bytes<32> pub;
    auto start=std::chrono::steady_clock::now();
    for(uint64_t base=0;base<count;base+=32) {
        ge_p3 points[32];
        fe products[33],inverse;
        fe_1(products[0]);
        for(int i=0;i<32;i++) {
            points[i]=current;
            fe_mul(products[i+1],products[i],current.Z);
            ge_p1p1 next;
            ge_add(&next,&current,&delta);
            ge_p1p1_to_p3(&current,&next);
        }
        fe_invert(inverse,products[32]);
        for(int i=31;i>=0;i--) {
            fe z,x,y;
            fe_mul(z,products[i],inverse);
            fe_mul(inverse,inverse,points[i].Z);
            fe_mul(x,z,points[i].X);
            fe_mul(y,z,points[i].Y);
            fe_tobytes(pub.data(),y);
            pub[31]|=fe_isnegative(x)<<7;
            matches+=prefix.matches(pub);
        }
    }
    std::chrono::duration<double> elapsed=std::chrono::steady_clock::now()-start;
    Bytes<32> offset{},expected{};
    for(int j=0;j<8;j++) offset[j]=((count-32)*8)>>(8*j);
    sodium_add(key.data(),offset.data(),32);
    if (!derive(key,expected) || expected!=pub) throw std::runtime_error("checkpoint mismatch");
    std::cout << "CPU public walk raw=" << count << " matches=" << matches
              << " seconds=" << elapsed.count() << " raw/s=" << count/elapsed.count() << '\n';
    return 0;
} catch(const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
